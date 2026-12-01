from dataclasses import dataclass

from effects.follow import FollowProjection
from effects.projection import EffectProjection
from scene.layout import SceneRevision


@dataclass(frozen=True)
class RecapLamp:
    lamp: str
    label: str
    color: str
    color_label: str
    rgb: str
    action_id: int | None
    source_action_id: int | None
    follow_state: str = 'ordinary'
    follow_path: str = ''


@dataclass(frozen=True)
class RehearsalRecap:
    rehearsal: str
    revision_id: int
    scene_name: str
    action_count: int
    lamps: tuple[RecapLamp, ...]


def build_recap(
    number: str, revision: SceneRevision, projection: EffectProjection,
    follow: FollowProjection | None = None,
) -> RehearsalRecap:
    labels = {lamp.key: lamp.label for lamp in revision.lamps}
    follow_displays = {} if follow is None else {display.lamp: display for display in follow.lamps}
    lamps = []
    for effect in projection.lamps:
        display = follow_displays.get(effect.lamp)
        if display is None or display.state == 'ordinary':
            color_key = effect.color
            action_id = effect.action_id
            follow_state = 'ordinary'
            follow_path = effect.lamp
        else:
            # 跟色灯冻结实显：所见具名色样、根动作与实际灯路。
            color_key = display.color
            action_id = display.root_action_id
            follow_state = display.state
            follow_path = ' '.join(display.path)
        color = revision.palette.find_color(color_key)
        lamps.append(RecapLamp(
            effect.lamp, labels[effect.lamp], color.key, color.label, color.rgb,
            action_id, effect.source_action_id, follow_state, follow_path,
        ))
    return RehearsalRecap(number, revision.revision_id, revision.name, projection.action_count, tuple(lamps))
