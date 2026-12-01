import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class Rehearsal:
    number: str
    revision_id: int
    closed: bool


class RehearsalRepository:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS rehearsals (
                number TEXT PRIMARY KEY,
                revision_id INTEGER NOT NULL REFERENCES scene_revisions(id),
                closed INTEGER NOT NULL DEFAULT 0 CHECK (closed IN (0, 1))
            )
        ''')

    def insert_open(self, number: str, revision_id: int) -> Rehearsal:
        self.connection.execute(
            'INSERT INTO rehearsals (number, revision_id) VALUES (?, ?)', (number, revision_id),
        )
        return Rehearsal(number, revision_id, False)

    def get_rehearsal(self, number: str) -> Rehearsal | None:
        row = self.connection.execute(
            'SELECT number, revision_id, closed FROM rehearsals WHERE number = ?', (number,),
        ).fetchone()
        if row is None:
            return None
        return Rehearsal(row['number'], row['revision_id'], bool(row['closed']))

    def mark_closed(self, number: str) -> None:
        cursor = self.connection.execute(
            'UPDATE rehearsals SET closed = 1 WHERE number = ? AND closed = 0', (number,),
        )
        if cursor.rowcount != 1:
            raise RuntimeError('收场状态与本次事务读取不一致。')
