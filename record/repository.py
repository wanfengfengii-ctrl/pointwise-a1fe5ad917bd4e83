import json
import sqlite3
from dataclasses import asdict

from record.actions import ActionRecord, WithdrawalFact
from record.recap import RecapLamp, RehearsalRecap


class RecordRepository:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS effect_actions (
                action_id INTEGER PRIMARY KEY,
                rehearsal TEXT NOT NULL REFERENCES rehearsals(number),
                sequence INTEGER NOT NULL CHECK (sequence > 0),
                kind TEXT NOT NULL,
                lamp TEXT NOT NULL,
                color TEXT NOT NULL,
                source_action_id INTEGER,
                UNIQUE (rehearsal, sequence),
                UNIQUE (rehearsal, action_id),
                FOREIGN KEY (rehearsal, source_action_id)
                    REFERENCES effect_actions(rehearsal, action_id),
                CHECK ((kind = 'set' AND source_action_id IS NULL) OR
                       (kind = 'sample' AND source_action_id IS NOT NULL AND source_action_id < action_id))
            )
        ''')
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS effect_withdrawals (
                rehearsal TEXT NOT NULL,
                action_id INTEGER NOT NULL,
                PRIMARY KEY (rehearsal, action_id),
                FOREIGN KEY (rehearsal, action_id) REFERENCES effect_actions(rehearsal, action_id)
            )
        ''')
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS rehearsal_recaps (
                rehearsal TEXT PRIMARY KEY REFERENCES rehearsals(number),
                document TEXT NOT NULL
            )
        ''')

    def append_action(
        self, rehearsal: str, kind: str, lamp: str, color: str, source_action_id: int | None = None,
    ) -> ActionRecord:
        sequence = self.connection.execute(
            'SELECT COALESCE(MAX(sequence), 0) + 1 FROM effect_actions WHERE rehearsal = ?',
            (rehearsal,),
        ).fetchone()[0]
        cursor = self.connection.execute('''
            INSERT INTO effect_actions (rehearsal, sequence, kind, lamp, color, source_action_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (rehearsal, sequence, kind, lamp, color, source_action_id))
        return ActionRecord(cursor.lastrowid, rehearsal, sequence, kind, lamp, color, source_action_id)

    def append_withdrawal(self, fact: WithdrawalFact) -> None:
        self.connection.execute(
            'INSERT INTO effect_withdrawals (rehearsal, action_id) VALUES (?, ?)',
            (fact.rehearsal, fact.action_id),
        )

    def find_action(self, rehearsal: str, action_id: int) -> ActionRecord | None:
        row = self.connection.execute(
            'SELECT * FROM effect_actions WHERE rehearsal = ? AND action_id = ?', (rehearsal, action_id),
        ).fetchone()
        return None if row is None else ActionRecord(**dict(row))

    def read_history(self, rehearsal: str) -> tuple[tuple[ActionRecord, ...], tuple[WithdrawalFact, ...]]:
        actions = self.connection.execute(
            'SELECT * FROM effect_actions WHERE rehearsal = ? ORDER BY sequence', (rehearsal,),
        )
        withdrawals = self.connection.execute(
            'SELECT rehearsal, action_id FROM effect_withdrawals WHERE rehearsal = ? ORDER BY action_id',
            (rehearsal,),
        )
        return (tuple(ActionRecord(**dict(row)) for row in actions),
                tuple(WithdrawalFact(**dict(row)) for row in withdrawals))

    def save_recap(self, recap: RehearsalRecap) -> None:
        self.connection.execute(
            'INSERT INTO rehearsal_recaps (rehearsal, document) VALUES (?, ?)',
            (recap.rehearsal, json.dumps(asdict(recap), ensure_ascii=False)),
        )

    def load_recap(self, rehearsal: str) -> RehearsalRecap | None:
        row = self.connection.execute(
            'SELECT document FROM rehearsal_recaps WHERE rehearsal = ?', (rehearsal,),
        ).fetchone()
        if row is None:
            return None
        data = json.loads(row['document'])
        data['lamps'] = tuple(RecapLamp(**lamp) for lamp in data['lamps'])
        return RehearsalRecap(**data)
