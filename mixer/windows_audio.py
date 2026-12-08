from ctypes import POINTER, cast

import psutil
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume, IAudioMeterInformation


class WindowsAudio:
    def __init__(self):
        pass

    def set_master(self, value: float) -> None:
        device = AudioUtilities.GetSpeakers()
        master = device.EndpointVolume
        master.SetMasterVolumeLevelScalar(value, None)

    def set_mic(self, value: float) -> None:
        device = AudioUtilities.GetMicrophone()
        mic = device.EndpointVolume
        mic.SetMasterVolumeLevelScalar(value, None)

    def set_app(self, process_name: str, value: float) -> bool:
        sessions = AudioUtilities.GetAllSessions()
        found = False
        for session in sessions:
            if self._get_session_name(session) != process_name.lower():
                continue
            session.SimpleAudioVolume.SetMasterVolume(value, None)
            found = True
        return found

    def set_system(self, value: float) -> None:
        sessions = AudioUtilities.GetAllSessions()
        for session in sessions:
            if session.Process is None:
                session.SimpleAudioVolume.SetMasterVolume(value, None)

    def is_app_playing(self, process_name: str) -> bool:
        sessions = AudioUtilities.GetAllSessions()
        for session in sessions:
            if self._get_session_name(session) == process_name.lower() and session._ctl.QueryInterface(IAudioMeterInformation).GetPeakValue() > 0.001:
                return True
        return False

    def _get_session_name(self, session) -> str | None:
        if session.Process is None:
            return None
        try:
            return session.Process.name().lower()
        except psutil.Error as e:
            print(f"Process '{e}' not found.")
            return None


if __name__ == "__main__":
    import time

    audio = WindowsAudio()

    print("Master auf 20 %"); audio.set_master(0.2); time.sleep(2)
    print("Master auf 50 %"); audio.set_master(0.5); time.sleep(2)

    # Spotify vorher starten und Musik laufen lassen
    print("Spotify gefunden:", audio.set_app("spotify.exe", 0.3)); time.sleep(2)
    print("Spotify spielt:", audio.is_app_playing("spotify.exe"))
    audio.set_app("spotify.exe", 1.0)

    print("Gibt's nicht:", audio.set_app("gibtsnicht.exe", 0.5))  # False, kein Absturz
    audio.set_system(0.8)