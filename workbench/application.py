from pathlib import Path

from effects.follow import FollowProjection
from effects.follow_actions import sample_follow, set_follow
from effects.projection import EffectProjection
from effects.sampling import sample
from effects.setting import set_color
from effects.withdrawal import withdraw
from record.actions import ActionRecord
from record.recap import RehearsalRecap
from record.receipts import ActionReceipt, lookup
from record.repository import RecordRepository
from record.transactions import Database
from rehearsal.admission import require_rehearsal
from rehearsal.closing import close_session, get_recap
from rehearsal.opening import open_session
from rehearsal.repository import Rehearsal, RehearsalRepository
from scene.intake import SceneInput, read_scene_input
from scene.layout import SceneRevision
from scene.publication import publish
from scene.repository import SceneRepository
from workbench.preview import Preview, build_preview


class Application:
    def __init__(self, database: Database):
        self.database = database

    def initialize(self, seed_path: str | Path | None = None, *, seed_key: str = 'three-lamp') -> SceneRevision | None:
        with self.database.write() as connection:
            scenes, rehearsals, records = _repositories(connection)
            scenes.initialize()
            rehearsals.initialize()
            records.initialize()
            if seed_path is None:
                return None
            imported = scenes.find_seed_revision(seed_key)
            if imported is not None:
                return imported
            revision = publish(scenes, read_scene_input(seed_path))
            scenes.remember_seed_revision(seed_key, revision.revision_id)
            return revision

    def publish(self, data: SceneInput) -> SceneRevision:
        with self.database.write() as connection:
            return publish(SceneRepository(connection), data)

    def open_session(self, number: str, revision_id: int) -> Rehearsal:
        with self.database.write() as connection:
            return open_session(SceneRepository(connection), RehearsalRepository(connection), number, revision_id)

    def preview(self, number: str) -> Preview:
        with self.database.read() as connection:
            return build_preview(*_repositories(connection), number)

    def set_color(self, number: str, lamp: str, color: str) -> ActionRecord:
        with self.database.write() as connection:
            return set_color(*_repositories(connection), number, lamp, color)

    def sample(self, number: str, target: str, source_action_id: int) -> ActionRecord:
        with self.database.write() as connection:
            return sample(*_repositories(connection), number, target, source_action_id)

    def set_follow(self, number: str, target: str, source: str) -> FollowProjection:
        with self.database.write() as connection:
            return set_follow(*_repositories(connection), number, target, source)

    def sample_follow(
        self, number: str, source_lamp: str, target: str, observation: str,
    ) -> ActionRecord:
        with self.database.write() as connection:
            return sample_follow(*_repositories(connection), number, source_lamp, target, observation)

    def withdraw(self, number: str, action_id: int) -> EffectProjection:
        with self.database.write() as connection:
            return withdraw(*_repositories(connection), number, action_id)

    def lookup(self, number: str, action_id: int) -> ActionReceipt:
        with self.database.read() as connection:
            scenes, rehearsals, records = _repositories(connection)
            rehearsal = require_rehearsal(rehearsals, number)
            return lookup(records, scenes.get_revision(rehearsal.revision_id), number, action_id)

    def close_session(self, number: str) -> RehearsalRecap:
        with self.database.write() as connection:
            return close_session(*_repositories(connection), number)

    def recap(self, number: str) -> RehearsalRecap:
        with self.database.read() as connection:
            return get_recap(RehearsalRepository(connection), RecordRepository(connection), number)


def _repositories(connection):
    return SceneRepository(connection), RehearsalRepository(connection), RecordRepository(connection)


def build_application(path: str | Path) -> Application:
    return Application(Database(path))
