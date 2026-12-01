from dataclasses import dataclass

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


@dataclass(frozen=True)
class RehearsalRecap:
    rehearsal: str
    revision_id: int
    scene_name: str
    action_count: int
    lamps: tuple[RecapLamp, ...]


def build_recap(number: str, revision: SceneRevision, projection: EffectProjection) -> RehearsalRecap:
    labels = {lamp.key: lamp.label for lamp in revision.lamps}
    lamps = []
    for effect in projection.lamps:
        color = revision.palette.find_color(effect.color)
        lamps.append(RecapLamp(
            effect.lamp, labels[effect.lamp], color.key, color.label, color.rgb,
            effect.action_id, effect.source_action_id,
        ))
    return RehearsalRecap(number, revision.revision_id, revision.name, projection.action_count, tuple(lamps))
