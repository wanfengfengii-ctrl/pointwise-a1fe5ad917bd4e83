import json
from dataclasses import dataclass
from pathlib import Path


class SceneInputError(ValueError):
    pass


@dataclass(frozen=True)
class _ColorInput:
    key: str
    label: str
    rgb: str


@dataclass(frozen=True)
class _LampInput:
    key: str
    label: str
    base: str
    allowed: tuple[str, ...]


@dataclass(frozen=True)
class SceneInput:
    name: str
    colors: tuple[_ColorInput, ...]
    lamps: tuple[_LampInput, ...]


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 120:
        raise SceneInputError(f'{field}须为 1–120 字符的非空文本。')
    return value.strip()


def _rows(value: object, field: str) -> list:
    if not isinstance(value, list) or not value:
        raise SceneInputError(f'{field}须包含至少一行。')
    return value


def parse_scene_input(payload: object) -> SceneInput:
    if not isinstance(payload, dict):
        raise SceneInputError('布景输入须包含名称、色样行和灯位行。')
    name = _text(payload.get('name'), '布景名称')
    colors = []
    for index, row in enumerate(_rows(payload.get('colors'), '色样'), 1):
        field = f'色样第 {index} 行'
        if not isinstance(row, dict):
            raise SceneInputError(f'{field}格式有误。')
        colors.append(_ColorInput(
            _text(row.get('key'), f'{field}标识'),
            _text(row.get('label'), f'{field}名称'),
            _text(row.get('rgb'), f'{field}显示值'),
        ))
    lamps = []
    for index, row in enumerate(_rows(payload.get('lamps'), '灯位'), 1):
        field = f'灯位第 {index} 行'
        if not isinstance(row, dict):
            raise SceneInputError(f'{field}格式有误。')
        allowed = _rows(row.get('allowed'), f'{field}可用色')
        lamps.append(_LampInput(
            _text(row.get('key'), f'{field}标识'),
            _text(row.get('label'), f'{field}名称'),
            _text(row.get('base'), f'{field}底色'),
            tuple(_text(color, f'{field}可用色') for color in allowed),
        ))
    return SceneInput(name, tuple(colors), tuple(lamps))


def _paper_rows(text: str, columns: tuple[str, ...], label: str) -> list[dict]:
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        values = line.split('|')
        if len(values) != len(columns):
            raise SceneInputError(f'{label}第 {number} 行须用 | 分开 {len(columns)} 项。')
        rows.append(dict(zip(columns, values)))
    return rows


def parse_scene_form(name: str, palette: str, lamps: str) -> SceneInput:
    colors = _paper_rows(palette, ('key', 'label', 'rgb'), '色样')
    layout = _paper_rows(lamps, ('key', 'label', 'base', 'allowed'), '灯位')
    for line in layout:
        line['allowed'] = line['allowed'].split()
    return parse_scene_input({'name': name, 'colors': colors, 'lamps': layout})


def read_scene_input(path: str | Path) -> SceneInput:
    try:
        payload = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise SceneInputError(f'无法读取布景文件 {Path(path).name}。') from exc
    return parse_scene_input(payload)
