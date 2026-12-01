from dataclasses import dataclass
from urllib.parse import parse_qsl


@dataclass(frozen=True)
class PresentedChoice:
    rehearsal: str
    source_action_id: int


@dataclass(frozen=True)
class SampleForm:
    choice: PresentedChoice
    target: str


class FormError(ValueError):
    pass


def sample_choice_fields(choice: PresentedChoice) -> dict[str, str]:
    return {'rehearsal': choice.rehearsal, 'source_action_id': str(choice.source_action_id)}


def parse_form(data: str) -> dict[str, str]:
    try:
        pairs = parse_qsl(data, keep_blank_values=True, strict_parsing=True,
                          encoding='utf-8', errors='strict', max_num_fields=32)
    except ValueError as exc:
        raise FormError('请求字段无法解析。') from exc
    fields = dict(pairs)
    if len(fields) != len(pairs) or '' in fields:
        raise FormError('请求包含重复或空字段名。')
    return fields


def required(fields: dict[str, str], key: str) -> str:
    value = fields.get(key, '').strip()
    if not value:
        raise FormError(f'缺少字段 {key}。')
    return value


def positive_number(fields: dict[str, str], key: str) -> int:
    value = required(fields, key)
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise FormError(f'{key} 须为正整数。')
    number = int(value)
    if not 0 < number <= 2**63 - 1:
        raise FormError(f'{key} 超出允许的正整数范围。')
    return number


def parse_sample_form(fields: dict[str, str]) -> SampleForm:
    choice = PresentedChoice(required(fields, 'rehearsal'), positive_number(fields, 'source_action_id'))
    return SampleForm(choice, required(fields, 'target'))


def parse_follow_form(fields: dict[str, str]) -> tuple[str, str, str]:
    rehearsal = required(fields, 'rehearsal')
    target = required(fields, 'target')
    # source 允许为空：空值表示解除该灯的来源灯。
    return rehearsal, target, fields.get('source', '').strip()


def parse_follow_sample_form(fields: dict[str, str]) -> tuple[str, str, str, str]:
    rehearsal = required(fields, 'rehearsal')
    source = required(fields, 'source')
    target = required(fields, 'target')
    observation = required(fields, 'observation')
    return rehearsal, source, target, observation
