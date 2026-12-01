import re

from rehearsal.repository import Rehearsal, RehearsalRepository
from scene.repository import SceneRepository


class OpeningRejected(ValueError):
    def __init__(self, message: str, *, duplicate: bool = False):
        super().__init__(message)
        self.duplicate = duplicate


def open_session(
    scenes: SceneRepository, rehearsals: RehearsalRepository, number: str, revision_id: int,
) -> Rehearsal:
    if re.fullmatch(r'[A-Za-z0-9_-]{1,64}', number) is None:
        raise OpeningRejected('场号须为 1–64 个字母、数字、下划线或短横线。')
    if rehearsals.get_rehearsal(number) is not None:
        raise OpeningRejected(f'场号 {number} 已使用。', duplicate=True)
    if scenes.get_revision(revision_id) is None:
        raise OpeningRejected(f'发行版 {revision_id} 未找到。')
    return rehearsals.insert_open(number, revision_id)
