from effects.follow import project_follow
from effects.projection import project_effects
from record.recap import RehearsalRecap, build_recap
from record.repository import RecordRepository
from rehearsal.admission import require_rehearsal
from rehearsal.repository import RehearsalRepository
from scene.repository import SceneRepository


class RecapNotReady(ValueError):
    pass


def get_recap(rehearsals: RehearsalRepository, records: RecordRepository, number: str) -> RehearsalRecap:
    rehearsal = require_rehearsal(rehearsals, number)
    if not rehearsal.closed:
        raise RecapNotReady(f'排练 {number} 尚未收场。')
    recap = records.load_recap(number)
    if recap is None:
        raise RuntimeError('已收场排练缺少固定记录。')
    return recap


def close_session(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository, number: str,
) -> RehearsalRecap:
    rehearsal = require_rehearsal(rehearsals, number)
    if rehearsal.closed:
        return get_recap(rehearsals, records, number)
    revision = scenes.get_revision(rehearsal.revision_id)
    actions, withdrawals = records.read_history(number)
    projection = project_effects(revision, actions, withdrawals)
    follow = project_follow(revision, records.read_follow_links(number), projection)
    recap = build_recap(number, revision, projection, follow)
    records.save_recap(recap)
    rehearsals.mark_closed(number)
    return recap
