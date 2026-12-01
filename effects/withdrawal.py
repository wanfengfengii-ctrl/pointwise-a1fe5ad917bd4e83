from effects.follow import changed_lamps, follow_signature
from effects.projection import EffectProjection, project_effects
from record.actions import WithdrawalFact
from record.repository import RecordRepository
from rehearsal.admission import require_open_rehearsal
from rehearsal.repository import RehearsalRepository
from scene.repository import SceneRepository


class WithdrawalRejected(LookupError):
    pass


def withdraw(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository,
    number: str, action_id: int,
) -> EffectProjection:
    rehearsal = require_open_rehearsal(rehearsals, number)
    if records.find_action(number, action_id) is None:
        raise WithdrawalRejected(f'动作 #{action_id} 在本场未找到。')
    revision = scenes.get_revision(rehearsal.revision_id)
    actions, withdrawals = records.read_history(number)
    current = project_effects(revision, actions, withdrawals)
    if not current.is_effective(action_id):
        return current
    links = records.read_follow_links(number)
    before = follow_signature(revision, links, actions, withdrawals)
    fact = WithdrawalFact(number, action_id)
    records.append_withdrawal(fact)
    actions_after, withdrawals_after = records.read_history(number)
    changed = changed_lamps(before, follow_signature(revision, links, actions_after, withdrawals_after))
    if changed:
        records.bump_follow_state_versions(number, changed)
    return project_effects(revision, actions_after, withdrawals_after)
