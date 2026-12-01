import base64
import json
import re
from dataclasses import dataclass

from effects.projection import EffectProjection, project_effects
from scene.layout import SceneRevision

ORDINARY = 'ordinary'
ACTIVE = 'active'
PAUSED = 'paused'


class FollowRejected(ValueError):
    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


class FollowCycleRejected(FollowRejected):
    def __init__(self, message: str = '跟色关系成环，已保留原有关系与灯效。'):
        super().__init__(message, 'cycle')


class ObservationStale(ValueError):
    pass


@dataclass(frozen=True)
class FollowDisplay:
    lamp: str
    color: str
    state: str
    path: tuple[str, ...]
    root_action_id: int | None


@dataclass(frozen=True)
class FollowProjection:
    lamps: tuple[FollowDisplay, ...]

    def display(self, lamp: str) -> FollowDisplay:
        return next(item for item in self.lamps if item.lamp == lamp)


def _allowed(revision: SceneRevision, lamp_key: str, color: str) -> bool:
    lamp = revision.find_lamp(lamp_key)
    return lamp is not None and color in lamp.allowed


def would_form_cycle(links: dict[str, str], target: str, source: str) -> bool:
    """A new target -> source edge cycles when target is reachable from source."""
    seen: set[str] = set()
    cursor = source
    while cursor not in seen:
        if cursor == target:
            return True
        seen.add(cursor)
        cursor = links.get(cursor)
        if cursor is None:
            return False
    return cursor == target


def project_follow(
    revision: SceneRevision,
    links: dict[str, str],
    ordinary: EffectProjection,
) -> FollowProjection:
    """Overlay registered follow relations on top of the ordinary lamp effects.

    The walk follows every registered relation, including ones that are paused
    for the current color. A relation is active only when the observed named
    color remains allowed on the observing lamp.
    """
    ordinary_effects = {effect.lamp: effect for effect in ordinary.lamps}
    displays: dict[str, FollowDisplay] = {}

    def resolve(lamp: str, seen: frozenset[str]) -> FollowDisplay:
        if lamp in displays:
            return displays[lamp]
        if lamp in seen:
            # Defensive guard: relations are cycle-checked on admission.
            effect = ordinary_effects[lamp]
            return FollowDisplay(lamp, effect.color, ORDINARY, (lamp,), effect.action_id)
        source = links.get(lamp)
        if source is None:
            effect = ordinary_effects[lamp]
            display = FollowDisplay(lamp, effect.color, ORDINARY, (lamp,), effect.action_id)
        else:
            upstream = resolve(source, seen | {lamp})
            if _allowed(revision, lamp, upstream.color):
                display = FollowDisplay(
                    lamp, upstream.color, ACTIVE, (lamp,) + upstream.path, upstream.root_action_id,
                )
            else:
                effect = ordinary_effects[lamp]
                display = FollowDisplay(lamp, effect.color, PAUSED, (lamp,), effect.action_id)
        displays[lamp] = display
        return display

    lamps = tuple(resolve(lamp.key, frozenset()) for lamp in revision.lamps)
    return FollowProjection(lamps)


def follow_signature(
    revision: SceneRevision,
    links: dict[str, str],
    actions,
    withdrawals,
) -> tuple:
    """Compact fingerprint of every lamp's observed follow display."""
    ordinary = project_effects(revision, actions, withdrawals)
    projection = project_follow(revision, links, ordinary)
    return tuple(
        (display.lamp, display.color, display.state, display.path, display.root_action_id)
        for display in projection.lamps
    )


def changed_lamps(before: tuple, after: tuple) -> tuple[str, ...]:
    """Lamps whose observed follow display differs between two signatures."""
    before_map = {row[0]: row for row in before}
    return tuple(row[0] for row in after if before_map.get(row[0]) != row)


@dataclass(frozen=True)
class FollowObservation:
    lamp: str
    color: str
    state: str
    path: tuple[str, ...]
    root_action_id: int | None
    version: int


def encode_observation(display: FollowDisplay, version: int) -> str:
    payload = json.dumps({
        'lamp': display.lamp,
        'color': display.color,
        'state': display.state,
        'path': list(display.path),
        'root': display.root_action_id,
        'version': version,
    }, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return base64.urlsafe_b64encode(payload).decode('ascii')


def decode_observation(token: str) -> FollowObservation:
    try:
        if not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}', token):
            raise ValueError('observation token contains outside characters')
        raw = base64.urlsafe_b64decode(token.encode('ascii'))
        payload = json.loads(raw.decode('utf-8'))
        path = payload['path']
        if not isinstance(path, list) or not path or any(not isinstance(step, str) for step in path):
            raise ValueError
        return FollowObservation(
            str(payload['lamp']),
            str(payload['color']),
            str(payload['state']),
            tuple(path),
            None if payload['root'] is None else int(payload['root']),
            int(payload['version']),
        )
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, UnicodeError) as exc:
        raise ObservationStale('取样页依据无法识别，请使用当前校样重新开页。') from exc
