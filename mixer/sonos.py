import threading
import time
import soco
import logging

log = logging.getLogger(__name__)

PICKUP_TOLERANCE = 1

class SonosController:
    def __init__(self, room: str | None = None, max_volume: int = 100,
                 poll_interval: float = 2.0, send_interval: float = 0.2, retry_interval: float = 10.0,):
        self.room = room
        self.max_volume = max_volume
        self.poll_interval = poll_interval
        self.send_interval = send_interval
        self.retry_interval = retry_interval

        self._speaker: soco.SoCo | None = None
        self._playing_spotify = False

        self._lock = threading.Lock()
        self._current_volume: int | None = None
        self._engaged = False
        self._last_target:int | None = None
        self._pending_volume: int | None = None

        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None


    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="sonos", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3)

    @property
    def available(self) -> bool:
        return self._speaker is not None

    @property
    def is_playing_spotify(self) -> bool:
        return self._playing_spotify

    def set_volume(self, value: float) -> None:
        target = round(min(max(value, 0.0), 1.0) * self.max_volume)
        with self._lock:
            previous = self._last_target
            self._last_target = target

            if not self._engaged:
                if self._current_volume is None or previous is None:
                    return

                current = min(self._current_volume, self.max_volume)
                if not self._crossed(previous, target, current):
                    return

                self._engaged = True

            self._pending_volume = target
        self._wake_event.set()

    @staticmethod
    def _crossed(previous: int, target: int, current: int) -> bool:
        if abs(target - current) <= PICKUP_TOLERANCE:
            return True
        return min(previous, target) <= current <= max(previous, target)

    def _find_speaker(self) -> soco.SoCo | None:
        if self.room:
            return soco.discovery.by_name(self.room)
        found = soco.discover(timeout=5)
        if not found:
            return None
        return sorted(found, key=lambda s: s.ip_address)[0]

    def _try_find(self) -> soco.SoCo | None:
        try:
            speaker = self._find_speaker()
            if speaker is None:
                log.debug("Sonos '%s' not found, retrying in %.0f s", self.room, self.retry_interval)
                return None
            log.info("Sonos: connected to '%s'", speaker.player_name)
            return speaker
        except Exception as e:
            log.warning("Sonos: search failed (%r)", e)
            return None

    def _check_spotify(self, speaker: soco.SoCo) -> bool:
        group = speaker.group
        coordinator = group.coordinator if group is not None else speaker

        state = coordinator.get_current_transport_info()["current_transport_state"]
        if state == "TRANSITIONING":
            return self._playing_spotify
        if state != "PLAYING":
            return False

        uri = coordinator.get_current_media_info().get("uri", "")
        return "spotify" in uri.lower()

    def _poll(self, speaker: soco.SoCo) -> None:
        playing = self._check_spotify(speaker)
        volume = speaker.volume

        with self._lock:
            if playing and not self._playing_spotify:
                self._engaged = False
            elif (self._engaged and self._current_volume is not None
                  and abs(volume - self._current_volume) > PICKUP_TOLERANCE):
                self._engaged = False
            self._current_volume = volume
        self._playing_spotify = playing

    def _send_pending(self, speaker: soco.SoCo) -> bool:
        with self._lock:
            volume = self._pending_volume
            self._pending_volume = None
        if volume is None:
            return False

        speaker.volume = volume
        with self._lock:
            self._current_volume = volume
        return True

    def _reset_connection(self) -> None:
        self._speaker = None
        self._playing_spotify = False
        with self._lock:
            self._engaged = False
            self._current_volume = None
            self._pending_volume = None

    def _sleep_until(self, next_poll: float, next_send: float) -> None:
        deadline = next_poll
        with self._lock:
            if self._pending_volume is not None:
                deadline = min(deadline, next_send)
        self._wake_event.wait(max(deadline - time.monotonic(), 0.0))
        self._wake_event.clear()

    def _run(self) -> None:
        next_poll = 0.0
        next_send = 0.0

        while not self._stop_event.is_set():
            if self._speaker is None:
                self._speaker = self._try_find()
                if self._speaker is None:
                    self._stop_event.wait(self.retry_interval)
                    continue
                next_poll = 0.0

            speaker = self._speaker
            try:
                now = time.monotonic()
                if now >= next_send and self._send_pending(speaker):
                    next_send = now + self.send_interval
                if now >= next_poll:
                    self._poll(speaker)
                    next_poll = now + self.poll_interval
            except Exception as e:
                log.warning("Sonos: error (%r) – searching for speaker again", e)
                self._reset_connection()
                continue

            self._sleep_until(next_poll, next_send)


if __name__ == "__main__":
    # Spotify auf "Jonas" laufen lassen. max_volume=40 hält den Test erträglich leise.
    sonos = SonosController(room="Jonas", max_volume=40)
    sonos.start()
    time.sleep(5)
    print("Gefunden:", sonos.available)
    print("Spotify läuft:", sonos.is_playing_spotify)

    print("Poti 0 % -> 100 % in 10 s: Sonos sollte erst ab seiner aktuellen Lautstärke mitgehen")
    for i in range(101):
        sonos.set_volume(i / 100)
        time.sleep(0.1)
    time.sleep(1)

    print("Zurück auf 20 %: jetzt sollte er sofort folgen")
    for i in range(100, 19, -1):
        sonos.set_volume(i / 100)
        time.sleep(0.05)
    time.sleep(3)

    sonos.stop()
    print("Beendet")