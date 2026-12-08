import ctypes
import logging
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from typing import Callable

import comtypes

from mixer.config import Config, ConfigError, load_config
from mixer.paths import CONFIG_PATH, LOG_PATH
from mixer.router import SONOS_SWITCH_TARGET, Router
from mixer.serial_reader import SerialReader
from mixer.sliders import SliderProcessor
from mixer.sonos import SonosController
from mixer.tray import Tray
from mixer.windows_audio import WindowsAudio

log = logging.getLogger("mixer")

REAPPLY_INTERVAL = 3.0
CONFIG_CHECK_INTERVAL = 2.0
STATUS_INTERVAL = 1.0


class MixerApp:
    def __init__(self):
        self.config: Config | None = None
        self.config_error: str | None = None
        self._config_mtime: float | None = None

        self.audio: WindowsAudio | None = None
        self.reader: SerialReader | None = None
        self.sonos: SonosController | None = None
        self.processor: SliderProcessor | None = None
        self.router: Router | None = None

        self.on_status_change: Callable[[], None] | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="mixer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self.reader is not None:
            self.reader.stop()
        if self._thread is not None:
            self._thread.join(timeout=3)
        if self.sonos is not None:
            self.sonos.stop()

    def status_lines(self) -> list[str]:
        lines = []
        if self.config_error:
            lines.append("⚠ Config error – see log")
        if self.config is None:
            return lines or ["No config loaded"]

        connected = self.reader is not None and self.reader.connected
        lines.append(f"Arduino ({self.config.serial.port}): {'connected' if connected else 'not connected'}")

        if self.sonos is None:
            lines.append("Sonos: disabled")
        else:
            room = self.config.sonos.room or "auto"
            lines.append(f"Sonos ({room}): {'found' if self.sonos.available else 'searching …'}")
            if any(SONOS_SWITCH_TARGET in targets for targets in self.config.sliders.values()):
                lines.append(f"Spotify slider: {'Sonos' if self.sonos.is_playing_spotify else 'PC'}")
        return lines

    def _check_config(self, force: bool = False) -> bool:
        try:
            mtime = CONFIG_PATH.stat().st_mtime
        except OSError:
            mtime = None
        if not force and mtime == self._config_mtime:
            return False
        self._config_mtime = mtime

        try:
            config = load_config(CONFIG_PATH)
        except ConfigError as e:
            self.config_error = str(e)
            log.error("Config error: %s", e)
            if self.config is not None:
                log.info("Keeping previous config")
            return True

        self.config_error = None
        if config != self.config:
            self._apply_config(config)
            log.info("Config loaded: %s", CONFIG_PATH)
        return True

    def _apply_config(self, new: Config) -> None:
        old = self.config

        if old is None or old.serial != new.serial:
            if self.reader is not None:
                self.reader.stop()
            self.reader = SerialReader(new.serial.port, new.serial.baud_rate)

        if old is None or old.sonos != new.sonos:
            if self.sonos is not None:
                self.sonos.stop()
            self.sonos = None
            if new.sonos is not None:
                self.sonos = SonosController(room=new.sonos.room, max_volume=new.sonos.max_volume)
                self.sonos.start()

        self.processor = SliderProcessor(threshold=new.noise_threshold, invert=new.invert_sliders)
        self.router = Router(new.sliders, self.audio, self.sonos)
        self.config = new

    def _notify(self) -> None:
        if self.on_status_change is not None:
            self.on_status_change()

    def _run(self) -> None:
        comtypes.CoInitialize()
        try:
            self.audio = WindowsAudio()
            self._check_config(force=True)

            was_connected = False
            last_status: list[str] | None = None
            next_reapply = next_config = next_status = 0.0

            while not self._stop_event.is_set():
                try:
                    if self.reader is None:
                        self._stop_event.wait(0.5)
                    else:
                        values = self.reader.read()
                        connected = self.reader.connected
                        if connected and not was_connected:
                            self.processor.reset()
                        was_connected = connected

                        if values is not None:
                            for index, value in self.processor.update(values):
                                self.router.handle(index, value)

                    now = time.monotonic()
                    if self.router is not None and now >= next_reapply:
                        self.router.reapply()
                        next_reapply = now + REAPPLY_INTERVAL
                    if now >= next_config:
                        self._check_config()
                        next_config = now + CONFIG_CHECK_INTERVAL
                    if now >= next_status:
                        status = self.status_lines()
                        if status != last_status:
                            last_status = status
                            self._notify()
                        next_status = now + STATUS_INTERVAL
                except Exception:
                    log.exception("Unexpected error in mixer loop")
                    self._stop_event.wait(1.0)
        finally:
            comtypes.CoUninitialize()


def _setup_logging() -> None:
    handlers: list[logging.Handler] = [
        RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=1, encoding="utf-8"),
    ]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    def thread_excepthook(args):
        log.error("Unhandled error in thread %s", args.thread.name,
                  exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = thread_excepthook


_mutex = None


def _already_running() -> bool:
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _mutex = kernel32.CreateMutexW(None, False, "poti-mixer-single-instance")
    return ctypes.get_last_error() == 183


def main() -> int:
    _setup_logging()
    if _already_running():
        log.warning("Poti-Mixer is already running – exiting this instance")
        return 0

    log.info("Poti-Mixer starting (config: %s)", CONFIG_PATH)
    app = MixerApp()
    tray = Tray(get_status=app.status_lines, has_error=lambda: app.config_error is not None)
    app.on_status_change = tray.refresh

    app.start()
    try:
        tray.run()
    finally:
        app.stop()
        log.info("Stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
