import logging
import os
import subprocess
from typing import Callable

import pystray
from PIL import Image, ImageDraw

from mixer.paths import CONFIG_PATH

log = logging.getLogger(__name__)


def _create_image(error: bool = False, size: int = 64) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    margin = size // 8
    draw.ellipse((margin, margin, size - margin, size - margin),
                 fill=(40, 40, 40, 255), outline=(220, 220, 220, 255), width=size // 16)
    center = size // 2
    draw.line((center, center, center, margin + size // 10),
              fill=(255, 170, 0, 255), width=size // 10)

    if error:
        badge = size * 7 // 16
        x0 = size - badge
        draw.ellipse((x0, 0, size - 1, badge - 1),
                     fill=(220, 40, 40, 255), outline=(255, 255, 255, 255), width=max(size // 32, 1))
        cx = x0 + badge // 2
        draw.line((cx, badge // 5, cx, badge * 3 // 5), fill=(255, 255, 255, 255), width=max(size // 16, 2))
        dot = size // 32 + 1
        dy = badge * 4 // 5
        draw.ellipse((cx - dot, dy - dot, cx + dot, dy + dot), fill=(255, 255, 255, 255))
    return img


class Tray:
    def __init__(self, get_status: Callable[[], list[str]], has_error: Callable[[], bool]):
        self._get_status = get_status
        self._has_error = has_error
        self._images = {False: _create_image(False), True: _create_image(True)}
        self._error_shown = False
        self.icon = pystray.Icon("poti-mixer", self._images[False], "Poti-Mixer",
                                 menu=pystray.Menu(self._menu_items))

    def _menu_items(self):
        items = [pystray.MenuItem(line, None, enabled=False) for line in self._get_status()]
        items += [
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Open config", self._open_config),
            pystray.MenuItem("Quit", self._quit),
        ]
        return items

    def run(self) -> None:
        self.icon.run(setup=self._setup)

    def _setup(self, icon: pystray.Icon) -> None:
        icon.visible = True
        self.refresh()

    def refresh(self) -> None:
        if not self.icon.visible:
            return
        error = self._has_error()
        if error != self._error_shown:
            self._error_shown = error
            self.icon.icon = self._images[error]
            self.icon.title = "Poti-Mixer – config error" if error else "Poti-Mixer"
        self.icon.update_menu()

    def _open_config(self) -> None:
        try:
            os.startfile(CONFIG_PATH)
        except OSError:
            try:
                subprocess.Popen(["notepad.exe", str(CONFIG_PATH)])
            except OSError as e:
                log.error("Could not open config: %s", e)

    def _quit(self) -> None:
        self.icon.stop()
