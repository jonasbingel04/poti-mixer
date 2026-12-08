from dataclasses import dataclass
from pathlib import Path

import yaml

class ConfigError(Exception):
    pass


@dataclass
class SerialConfig:
    port: str
    baud_rate: int = 115200

@dataclass
class SonosConfig:
    room: str | None = None
    max_volume: int = 100

@dataclass
class Config:
    serial: SerialConfig
    sliders: dict[int, list[str]]
    noise_threshold: float = 0.015
    invert_sliders: bool = False
    sonos: SonosConfig | None = None

def load_config(path: Path) -> Config:
    if not path.is_file():
        raise ConfigError(f"File not found: {path.resolve()}")
    try:
        with path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ConfigError(f"{path.name} is not a valid YAML file.\n {e}") from e

    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} is empty or has no valid format.")

    noise = data.get("noise_threshold", 0.015)
    if isinstance(noise, bool) or not isinstance(noise, (int, float)) or not 0 <= noise < 1:
        raise ConfigError("noise_threshold must be between 0 and 1.")

    invert = data.get("invert_sliders", False)
    if not isinstance(invert, bool):
        raise ConfigError("invert_sliders must be True or False.")

    return Config(
        serial=_parse_serial(data.get("serial")),
        sliders=_parse_sliders(data.get("sliders")),
        noise_threshold=float(noise),
        invert_sliders=invert,
        sonos=_parse_sonos(data.get("sonos")),
    )


def _parse_serial(raw) -> SerialConfig:
    if not isinstance(raw, dict):
        raise ConfigError("Serial part is missing or in the wrong format.")

    port = raw.get("port")
    if not isinstance(port, str) or not port.strip():
        raise ConfigError("serial.port is missing (e.g. 'port: COM5')")

    baud = raw.get("baud_rate", 115200)
    if isinstance(baud, bool) or not isinstance(baud, int) or baud <= 0:
        raise ConfigError("serial.baud_rate has to be a positive integer.")

    return SerialConfig(port=port.strip(), baud_rate=baud)


def _parse_sliders(raw) -> dict[int, list[str]]:
    if not isinstance(raw, dict) or not raw:
        raise ConfigError("Slider part is missing or in the wrong format.")

    sliders: dict[int, list[str]] = {}
    for key, value in raw.items():
        if isinstance(key, bool) or not isinstance(key, int) or key < 0:
            raise ConfigError(f"Invalid slider-number {key!r} – allowed are 0, 1, 2, ...")

        targets = [value] if isinstance(value, str) else value
        if not isinstance(targets, list) or not targets:
            raise ConfigError(f"Slider {key}: target has to be a name or list of names.")

        cleaned = []
        for target in targets:
            if not isinstance(target, str) or not target.strip():
                raise ConfigError(f"Slider {key}: invalid target {target!r}")
            cleaned.append(target.strip().lower())

        sliders[key] = cleaned
    return sliders


def _parse_sonos(raw) -> SonosConfig | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ConfigError("Sonos part is in the wrong format.")

    room = raw.get("room")
    if room is not None and (not isinstance(room, str) or not room.strip()):
        raise ConfigError("sonos.room has to be a room name or leave empty for auto")

    max_volume = raw.get("max_volume", 100)
    if isinstance(max_volume, bool) or not isinstance(max_volume, int) or not 0 <= max_volume <= 100:
        raise ConfigError("sonos.max_volume has to be an Integer between 0 and 100")

    return SonosConfig(room=room.strip() if room else None, max_volume=max_volume)


if __name__ == "__main__":
    print(load_config(Path("config.yaml")))