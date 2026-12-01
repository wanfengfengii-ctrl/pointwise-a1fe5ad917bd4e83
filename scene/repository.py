import json
import sqlite3
from dataclasses import asdict

from scene.layout import Lamp, SceneRevision
from scene.palette import ColorSample, Palette


class SceneRepository:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS scene_revisions (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                palette TEXT NOT NULL,
                lamps TEXT NOT NULL
            )
        ''')
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS scene_seed_imports (
                seed_key TEXT PRIMARY KEY,
                revision_id INTEGER NOT NULL REFERENCES scene_revisions(id)
            )
        ''')

    def insert_revision(self, name: str, palette: Palette, lamps: tuple[Lamp, ...]) -> SceneRevision:
        cursor = self.connection.execute(
            'INSERT INTO scene_revisions (name, palette, lamps) VALUES (?, ?, ?)',
            (name, json.dumps(asdict(palette), ensure_ascii=False),
             json.dumps([asdict(lamp) for lamp in lamps], ensure_ascii=False)),
        )
        return SceneRevision(cursor.lastrowid, name, palette, lamps)

    def get_revision(self, revision_id: int) -> SceneRevision | None:
        row = self.connection.execute(
            'SELECT id, name, palette, lamps FROM scene_revisions WHERE id = ?', (revision_id,),
        ).fetchone()
        if row is None:
            return None
        palette_data = json.loads(row['palette'])
        palette = Palette(tuple(ColorSample(**color) for color in palette_data['colors']))
        lamps = tuple(
            Lamp(lamp['key'], lamp['label'], lamp['base'], tuple(lamp['allowed']))
            for lamp in json.loads(row['lamps'])
        )
        return SceneRevision(row['id'], row['name'], palette, lamps)

    def find_seed_revision(self, seed_key: str) -> SceneRevision | None:
        row = self.connection.execute(
            'SELECT revision_id FROM scene_seed_imports WHERE seed_key = ?', (seed_key,),
        ).fetchone()
        return None if row is None else self.get_revision(row['revision_id'])

    def remember_seed_revision(self, seed_key: str, revision_id: int) -> None:
        self.connection.execute(
            'INSERT INTO scene_seed_imports (seed_key, revision_id) VALUES (?, ?)',
            (seed_key, revision_id),
        )
