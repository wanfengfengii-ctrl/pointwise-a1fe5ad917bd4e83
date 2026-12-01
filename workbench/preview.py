from dataclasses import dataclass

from effects.projection import project_effects
from record.repository import RecordRepository
from rehearsal.admission import require_rehearsal
from rehearsal.repository import RehearsalRepository
from scene.palette import ColorSample
from scene.repository import SceneRepository
from workbench.forms import PresentedChoice


@dataclass(frozen=True)
class PreviewLamp:
    lamp: str
    label: str
    color: ColorSample
    action_id: int | None
    source_action_id: int | None
    allowed: tuple[ColorSample, ...] = ()
    choice: PresentedChoice | None = None


@dataclass(frozen=True)
class Preview:
    rehearsal: str
    revision_id: int
    scene_name: str
    closed: bool
    action_count: int
    lamps: tuple[PreviewLamp, ...]


def build_preview(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository, number: str,
) -> Preview:
    rehearsal = require_rehearsal(rehearsals, number)
    if rehearsal.closed:
        recap = records.load_recap(number)
        if recap is None:
            raise RuntimeError('已收场排练缺少固定记录。')
        lamps = tuple(PreviewLamp(
            lamp.lamp, lamp.label, ColorSample(lamp.color, lamp.color_label, lamp.rgb),
            lamp.action_id, lamp.source_action_id,
        ) for lamp in recap.lamps)
        return Preview(number, recap.revision_id, recap.scene_name, True, recap.action_count, lamps)

    revision = scenes.get_revision(rehearsal.revision_id)
    actions, withdrawals = records.read_history(number)
    projection = project_effects(revision, actions, withdrawals)
    effects = {effect.lamp: effect for effect in projection.lamps}
    lamps = []
    for lamp in revision.lamps:
        effect = effects[lamp.key]
        choice = None
        if effect.action_id is not None:
            choice = PresentedChoice(number, effect.action_id)
        lamps.append(PreviewLamp(
            lamp.key, lamp.label, revision.palette.find_color(effect.color),
            effect.action_id, effect.source_action_id,
            tuple(revision.palette.find_color(key) for key in lamp.allowed), choice,
        ))
    return Preview(number, revision.revision_id, revision.name, False, projection.action_count, tuple(lamps))
