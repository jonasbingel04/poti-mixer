from mixer.sonos import SonosController
from mixer.windows_audio import WindowsAudio
import logging

log = logging.getLogger(__name__)

GLOBAL_TARGETS = {"master", "mic", "system"}

SONOS_SWITCH_TARGET = "spotify.exe"


class Router:
    def __init__(self, sliders: dict[int, list[str]], audio: WindowsAudio,
                 sonos: SonosController | None = None):
        self.sliders = sliders
        self.audio = audio
        self.sonos = sonos
        self._values: dict[int, float] = {}

    def handle(self, index: int, value: float) -> None:
        self._values[index] = value
        self._apply(index, value, moved=True)

    def reapply(self) -> None:
        for index, value in self._values.items():
            self._apply(index, value, moved=False)

    def _apply(self, index: int, value: float, moved: bool) -> None:
        for target in self.sliders.get(index, []):
            try:
                self._apply_target(target, value, moved)
            except Exception as e:
                log.warning("Slider %d -> %s: error (%r)", index, target, e)

    def _apply_target(self, target: str, value: float, moved: bool) -> None:
        if target in GLOBAL_TARGETS:
            if not moved:
                return
            if target == "master":
                self.audio.set_master(value)
            elif target == "mic":
                self.audio.set_mic(value)
            else:
                self.audio.set_system(value)
            return

        if target == SONOS_SWITCH_TARGET and self.sonos is not None and self.sonos.is_playing_spotify:
            if moved:
                self.sonos.set_volume(value)
            return

        self.audio.set_app(target, value)