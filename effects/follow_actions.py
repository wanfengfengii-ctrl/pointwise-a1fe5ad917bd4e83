from effects.follow import (
    ACTIVE,
    FollowCycleRejected,
    FollowObservation,
    FollowProjection,
    ObservationStale,
    PAUSED,
    changed_lamps,
    follow_signature,
    project_follow,
    would_form_cycle,
)
from effects.projection import project_effects
from record.actions import SAMPLING, ActionRecord
from record.repository import RecordRepository
from rehearsal.admission import require_open_rehearsal
from rehearsal.repository import RehearsalRepository
from scene.palette import color_is_allowed
from scene.repository import SceneRepository


class FollowTargetRejected(ValueError):
    pass


class FollowSamplingRejected(ValueError):
    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


def _reload(revision, records: RecordRepository, number: str):
    actions, withdrawals = records.read_history(number)
    links = records.read_follow_links(number)
    ordinary = project_effects(revision, actions, withdrawals)
    return project_follow(revision, links, ordinary), ordinary, links, actions, withdrawals


def set_follow(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository,
    number: str, target: str, source: str,
) -> FollowProjection:
    rehearsal = require_open_rehearsal(rehearsals, number)
    revision = scenes.get_revision(rehearsal.revision_id)
    if revision.find_lamp(target) is None:
        raise FollowTargetRejected(f'目标灯位 {target} 未找到。')
    actions, withdrawals = records.read_history(number)
    links = records.read_follow_links(number)
    before = follow_signature(revision, links, actions, withdrawals)
    if source == '':
        records.clear_follow_link(number, target)
    else:
        if revision.find_lamp(source) is None:
            raise FollowTargetRejected(f'来源灯位 {source} 未找到。')
        if source == target or would_form_cycle(links, target, source):
            raise FollowCycleRejected()
        records.set_follow_link(number, target, source)
    links_after = records.read_follow_links(number)
    after = follow_signature(revision, links_after, actions, withdrawals)
    changed = changed_lamps(before, after)
    if changed:
        records.bump_follow_state_versions(number, changed)
    return project_follow(revision, links_after, project_effects(revision, actions, withdrawals))


def can_open_sample_page(display) -> bool:
    """正在跟色（active 或 paused）且根出处为正式动作的灯可开取样页。"""
    return display.state in (ACTIVE, PAUSED) and display.root_action_id is not None


def sample_follow(
    scenes: SceneRepository, rehearsals: RehearsalRepository, records: RecordRepository,
    number: str, source_lamp: str, target: str, observation_token: str,
) -> ActionRecord:
    rehearsal = require_open_rehearsal(rehearsals, number)
    revision = scenes.get_revision(rehearsal.revision_id)
    if revision.find_lamp(source_lamp) is None:
        raise FollowSamplingRejected(f'来源灯位 {source_lamp} 未找到。', 'source_lamp')
    target_lamp = revision.find_lamp(target)
    if target_lamp is None:
        raise FollowSamplingRejected(f'目标灯位 {target} 未找到。', 'target_lamp')

    projection, ordinary, _links, _actions, _withdrawals = _reload(revision, records, number)
    display = projection.display(source_lamp)
    if not can_open_sample_page(display):
        raise FollowSamplingRejected(
            f'灯位 {source_lamp} 当前不具备跟色取样资格。', 'not_eligible',
        )

    observation = _parse_observation(observation_token)
    current_version = records.follow_state_version(number, source_lamp)
    # 所见色样、跟色状态、实际灯路和根动作须从开页一直保持到本笔取样写入前。
    # 版本号记录该灯中途是否发生过任何可观察变化，即使三项后来恢复原样也作中断处理。
    if (observation.version != current_version
            or observation.lamp != source_lamp
            or observation.color != display.color
            or observation.state != display.state
            or observation.path != display.path
            or observation.root_action_id != display.root_action_id):
        raise ObservationStale('取样页依据已变化，请按当前校样重新开页。')

    root = records.find_action(number, display.root_action_id)
    if root is None or not ordinary.is_effective(root.action_id):
        raise FollowSamplingRejected(
            f'根动作 #{display.root_action_id} 已撤销。', 'withdrawn_source',
        )
    if not color_is_allowed(revision.palette, target_lamp.allowed, root.color):
        raise FollowSamplingRejected(
            f'灯位 {target} 不允许色样 {root.color}。', 'target_color',
        )

    follow_path = ' '.join(display.path)
    action = records.append_action(
        number, SAMPLING, target, root.color, root.action_id, follow_path,
    )
    # 新动作可能改变灯的实显；只有跟色实显真正变化的灯才作废旧页。
    actions_after, withdrawals_after = records.read_history(number)
    links = records.read_follow_links(number)
    changed = changed_lamps(
        follow_signature(revision, links, _actions, _withdrawals),
        follow_signature(revision, links, actions_after, withdrawals_after),
    )
    if changed:
        records.bump_follow_state_versions(number, changed)
    return action


def _parse_observation(token: str) -> FollowObservation:
    from effects.follow import decode_observation

    return decode_observation(token.strip())
