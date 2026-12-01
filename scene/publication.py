from scene.intake import SceneInput
from scene.layout import Lamp, SceneRevision, validate_layout
from scene.palette import ColorSample, Palette, validate_palette
from scene.repository import SceneRepository


class PublicationRejected(ValueError):
    pass


def publish(repository: SceneRepository, data: SceneInput) -> SceneRevision:
    palette = Palette(tuple(ColorSample(row.key, row.label, row.rgb.lower()) for row in data.colors))
    lamps = tuple(Lamp(row.key, row.label, row.base, row.allowed) for row in data.lamps)
    try:
        validate_palette(palette)
        validate_layout(lamps, palette)
    except ValueError as exc:
        raise PublicationRejected(str(exc)) from exc
    return repository.insert_revision(data.name, palette, lamps)
