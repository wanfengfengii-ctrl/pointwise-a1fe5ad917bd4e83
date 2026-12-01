from dataclasses import dataclass

SETTING = 'set'
SAMPLING = 'sample'


@dataclass(frozen=True)
class ActionRecord:
    action_id: int
    rehearsal: str
    sequence: int
    kind: str
    lamp: str
    color: str
    source_action_id: int | None
    follow_path: str | None = None


@dataclass(frozen=True)
class WithdrawalFact:
    rehearsal: str
    action_id: int
