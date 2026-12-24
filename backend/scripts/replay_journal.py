"""Atomic per-case checkpoints for isolated replay."""
import json
import sqlite3


class ReplayJournal:
    def __init__(self, path, configuration, *, resume):
        if path.exists() != resume:
            raise ValueError('Use --resume for an existing journal and a new output path for a new run')
        self.connection = sqlite3.connect(path)
        self.connection.execute('CREATE TABLE IF NOT EXISTS run (configuration TEXT NOT NULL)')
        self.connection.execute('CREATE TABLE IF NOT EXISTS result (case_key TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        encoded = json.dumps(configuration, sort_keys=True)
        row = self.connection.execute('SELECT configuration FROM run').fetchone()
        if row and row[0] != encoded:
            self.connection.close()
            raise ValueError('Resume configuration differs from the saved run')
        if not row:
            if resume:
                self.connection.close()
                raise ValueError('Replay journal has no run configuration')
            with self.connection:
                self.connection.execute('INSERT INTO run VALUES (?)', (encoded,))

    def record(self, row):
        with self.connection:
            self.connection.execute('INSERT INTO result VALUES (?, ?)', (row['case'], json.dumps(row)))

    def rows(self):
        return [json.loads(row[0]) for row in self.connection.execute('SELECT payload FROM result ORDER BY rowid')]

    def close(self):
        self.connection.close()
