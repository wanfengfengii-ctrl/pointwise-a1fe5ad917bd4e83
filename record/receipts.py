from dataclasses import dataclass

from effects.projection import project_effects
from record.actions import ActionRecord
from record.repository import RecordRepository
from scene.layout import SceneRevision


class ActionNotFound(LookupError):
    pass


@dataclass(frozen=True)
class ActionReceipt:
    action: ActionRecord
    withdrawn: bool


def lookup(records: RecordRepository, revision: SceneRevision, number: str, action_id: int) -> ActionReceipt:
    action = records.find_action(number, action_id)
    if action is None:
        raise ActionNotFound(f'动作 #{action_id} 在本场未找到。')
    actions, withdrawals = records.read_history(number)
    projection = project_effects(revision, actions, withdrawals)
    return ActionReceipt(action, not projection.is_effective(action_id))
