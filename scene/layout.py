import re
from dataclasses import dataclass

from scene.palette import Palette, color_is_allowed


@dataclass(frozen=True)
class Lamp:
    key: str
    label: str
    base: str
    allowed: tuple[str, ...]


@dataclass(frozen=True)
class SceneRevision:
    revision_id: int
    name: str
    palette: Palette
    lamps: tuple[Lamp, ...]

    def find_lamp(self, key: str) -> Lamp | None:
        return next((lamp for lamp in self.lamps if lamp.key == key), None)


def validate_layout(lamps: tuple[Lamp, ...], palette: Palette) -> None:
    if not lamps:
        raise ValueError('布景须有至少一个灯位。')
    keys = set()
    for lamp in lamps:
        if re.fullmatch(r'[A-Za-z0-9_-]{1,40}', lamp.key) is None:
            raise ValueError(f'灯位标识无效。{lamp.key}')
        if lamp.key in keys:
            raise ValueError(f'灯位重复。{lamp.key}')
        keys.add(lamp.key)
        if not color_is_allowed(palette, lamp.allowed, lamp.base):
            raise ValueError(f'灯位 {lamp.key} 的底色须为该灯的可用色。')
        if len(set(lamp.allowed)) != len(lamp.allowed):
            raise ValueError(f'灯位 {lamp.key} 的可用色有重复。')
        for color in lamp.allowed:
            if palette.find_color(color) is None:
                raise ValueError(f'灯位 {lamp.key} 的色样 {color} 未定义。')
