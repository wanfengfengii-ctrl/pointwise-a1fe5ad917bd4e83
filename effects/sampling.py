from effects.follow import changed_lamps, follow_signature
from effects.projection import project_effects
from record.actions import SAMPLING, ActionRecord
from record.repository import RecordRepository
from rehearsal.admission import require_open_rehearsal
from rehearsal.repository import RehearsalRepository
from scene.palette import color_is_allowed
from scene.repository import SceneRepository


class SamplingRejected(ValueError):
    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


def sample(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository,
    number: str, target: str, source_action_id: int,
) -> ActionRecord:
    rehearsal = require_open_rehearsal(rehearsals, number)
    revision = scenes.get_revision(rehearsal.revision_id)
    source = records.find_action(number, source_action_id)
    if source is None:
        raise SamplingRejected(f'原试色 #{source_action_id} 在本场未找到。', 'missing_source')
    actions, withdrawals = records.read_history(number)
    projection = project_effects(revision, actions, withdrawals)
    if not projection.is_effective(source.action_id):
        raise SamplingRejected(f'原试色 #{source_action_id} 已撤销。', 'withdrawn_source')
    lamp = revision.find_lamp(target)
    if lamp is None:
        raise SamplingRejected(f'灯位 {target} 未找到。', 'target_lamp')
    if not color_is_allowed(revision.palette, lamp.allowed, source.color):
        raise SamplingRejected(f'灯位 {target} 不允许色样 {source.color}。', 'target_color')
    links = records.read_follow_links(number)
    before = follow_signature(revision, links, actions, withdrawals)
    record = records.append_action(number, SAMPLING, lamp.key, source.color, source.action_id)
    actions_after, withdrawals_after = records.read_history(number)
    changed = changed_lamps(before, follow_signature(revision, links, actions_after, withdrawals_after))
    if changed:
        records.bump_follow_state_versions(number, changed)
    return record
