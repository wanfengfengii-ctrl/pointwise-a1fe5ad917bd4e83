from dataclasses import dataclass

from effects.follow import encode_observation, project_follow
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
    follow_state: str = 'ordinary'
    follow_path: str = ''
    follow_source: str | None = None
    observation: str = ''


@dataclass(frozen=True)
class Preview:
    rehearsal: str
    revision_id: int
    scene_name: str
    closed: bool
    action_count: int
    lamps: tuple[PreviewLamp, ...]


def _closed_lamp(lamp) -> PreviewLamp:
    return PreviewLamp(
        lamp.lamp, lamp.label, ColorSample(lamp.color, lamp.color_label, lamp.rgb),
        lamp.action_id, lamp.source_action_id,
        follow_state=lamp.follow_state, follow_path=lamp.follow_path,
    )


def build_preview(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository, number: str,
) -> Preview:
    rehearsal = require_rehearsal(rehearsals, number)
    if rehearsal.closed:
        recap = records.load_recap(number)
        if recap is None:
            raise RuntimeError('已收场排练缺少固定记录。')
        lamps = tuple(_closed_lamp(lamp) for lamp in recap.lamps)
        return Preview(number, recap.revision_id, recap.scene_name, True, recap.action_count, lamps)

    revision = scenes.get_revision(rehearsal.revision_id)
    actions, withdrawals = records.read_history(number)
    projection = project_effects(revision, actions, withdrawals)
    effects = {effect.lamp: effect for effect in projection.lamps}
    links = records.read_follow_links(number)
    follow = project_follow(revision, links, projection)
    displays = {display.lamp: display for display in follow.lamps}
    lamps = []
    for lamp in revision.lamps:
        effect = effects[lamp.key]
        choice = None
        if effect.action_id is not None:
            choice = PresentedChoice(number, effect.action_id)
        display = displays[lamp.key]
        follow_path = lamp.key if display.state == 'ordinary' else ' '.join(display.path)
        version = records.follow_state_version(number, lamp.key)
        lamps.append(PreviewLamp(
            lamp.key, lamp.label, revision.palette.find_color(display.color),
            display.root_action_id,
            effects[lamp.key].source_action_id,
            tuple(revision.palette.find_color(key) for key in lamp.allowed), choice,
            display.state, follow_path, links.get(lamp.key),
            encode_observation(display, version),
        ))
    return Preview(number, revision.revision_id, revision.name, False, projection.action_count, tuple(lamps))
