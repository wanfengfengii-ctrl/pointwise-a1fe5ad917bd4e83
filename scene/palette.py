import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ColorSample:
    key: str
    label: str
    rgb: str


@dataclass(frozen=True)
class Palette:
    colors: tuple[ColorSample, ...]

    def find_color(self, key: str) -> ColorSample | None:
        return next((color for color in self.colors if color.key == key), None)


def validate_palette(palette: Palette) -> None:
    if not palette.colors:
        raise ValueError('布景须有至少一种具名色样。')
    keys = set()
    for color in palette.colors:
        if re.fullmatch(r'[A-Za-z0-9_-]{1,40}', color.key) is None:
            raise ValueError(f'色样标识无效。{color.key}')
        if color.key in keys:
            raise ValueError(f'色样标识重复。{color.key}')
        keys.add(color.key)
        if re.fullmatch(r'#[0-9a-fA-F]{6}', color.rgb) is None:
            raise ValueError(f'色样 {color.key} 的显示值须采用 #RRGGBB 格式。')


def color_is_allowed(palette: Palette, allowed: tuple[str, ...], key: str) -> bool:
    return key in allowed and palette.find_color(key) is not None
