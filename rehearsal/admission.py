from rehearsal.repository import Rehearsal, RehearsalRepository


class RehearsalNotFound(LookupError):
    pass


class RehearsalClosed(ValueError):
    pass


def require_rehearsal(repository: RehearsalRepository, number: str) -> Rehearsal:
    rehearsal = repository.get_rehearsal(number)
    if rehearsal is None:
        raise RehearsalNotFound(f'排练 {number} 未找到。')
    return rehearsal


def require_open_rehearsal(repository: RehearsalRepository, number: str) -> Rehearsal:
    rehearsal = require_rehearsal(repository, number)
    if rehearsal.closed:
        raise RehearsalClosed(f'排练 {number} 已收场。')
    return rehearsal
