from effects.follow import changed_lamps, follow_signature
from record.actions import SETTING, ActionRecord
from record.repository import RecordRepository
from rehearsal.admission import require_open_rehearsal
from rehearsal.repository import RehearsalRepository
from scene.palette import color_is_allowed
from scene.repository import SceneRepository


class SettingRejected(ValueError):
    pass


def set_color(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository,
    number: str, lamp_key: str, color: str,
) -> ActionRecord:
    rehearsal = require_open_rehearsal(rehearsals, number)
    revision = scenes.get_revision(rehearsal.revision_id)
    lamp = revision.find_lamp(lamp_key)
    if lamp is None:
        raise SettingRejected(f'灯位 {lamp_key} 未找到。')
    if not color_is_allowed(revision.palette, lamp.allowed, color):
        raise SettingRejected(f'灯位 {lamp_key} 不允许色样 {color}。')
    actions, withdrawals = records.read_history(number)
    links = records.read_follow_links(number)
    before = follow_signature(revision, links, actions, withdrawals)
    record = records.append_action(number, SETTING, lamp.key, color)
    actions_after, withdrawals_after = records.read_history(number)
    changed = changed_lamps(before, follow_signature(revision, links, actions_after, withdrawals_after))
    if changed:
        records.bump_follow_state_versions(number, changed)
    return record
