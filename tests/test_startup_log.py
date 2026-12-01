"""The log is set up before the database opens (v0.8.16).

uvicorn imports moonlan.server before lifespan runs, and the import
opens the database and runs its migrations. While only lifespan set the
log up, the `DB migration: …` lines had no handler and were lost — every
migration so far. run.py now sets the log up first.

The test starts the service the way systemd does — `python run.py` in a
process of its own, with a config.yaml and a database of the v0.8.14
shape (no subscriptions.lang) — waits for `Application startup
complete` and stops it.

Run with:  python -m unittest discover -s tests
"""

import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

V0814_SUBSCRIPTIONS = """
    CREATE TABLE subscriptions (
        user_id INTEGER NOT NULL, channel TEXT NOT NULL,
        address TEXT NOT NULL, confirmed_at REAL NOT NULL,
        enabled INTEGER DEFAULT 1, alarm_types TEXT DEFAULT NULL,
        PRIMARY KEY (user_id, channel));
"""


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_and_stop(folder: Path) -> list[str]:
    """The service's output from the start to the stop, line by line."""
    config = folder / "config.yaml"
    config.write_text(
        f"db_path: {folder / 'moonlan.db'}\n"
        f"listen:\n  host: 127.0.0.1\n  port: {free_port()}\n",
        encoding="utf-8",
    )
    env = {**os.environ, "MOONLAN_CONFIG": str(config)}
    env.pop("MOONLAN_DEMO", None)
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "run.py")], cwd=folder, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8",
    )
    lines = []
    try:
        deadline = time.monotonic() + 60
        for line in process.stdout:
            lines.append(line.rstrip("\n"))
            if "Application startup complete" in line or time.monotonic() > deadline:
                break
        process.send_signal(signal.SIGINT)
        rest, _ = process.communicate(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()
    return lines + rest.splitlines()


class StartupLogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        old = sqlite3.connect(folder / "moonlan.db")
        old.executescript(V0814_SUBSCRIPTIONS)
        old.commit()
        old.close()
        cls.lines = start_and_stop(folder)
        cls.again = start_and_stop(folder)

    def index(self, lines, words):
        found = [n for n, line in enumerate(lines) if words in line]
        self.assertTrue(found, f"{words!r} not in:\n" + "\n".join(lines))
        return found[0]

    def test_the_migration_is_in_the_log_before_the_start(self):
        migration = self.index(self.lines, "DB migration: added subscriptions.lang column")
        started = self.index(self.lines, "Started server process")
        self.index(self.lines, "Application startup complete")
        self.assertLess(migration, started)

    def test_nothing_is_said_twice(self):
        # uvicorn's own lines and MoonLan's: the second basicConfig, in
        # lifespan, adds no handler
        stamped = [line.split(" ", 2)[-1] for line in self.lines]
        twice = [line for line, n in Counter(stamped).items() if n > 1 and line.strip()]
        self.assertEqual(twice, [])
        uvicorn = [line for line in self.lines if line.startswith("INFO:     ")]
        self.assertEqual(len(uvicorn), len(set(uvicorn)))
        self.assertTrue(any("Uvicorn running on" in line for line in uvicorn))

    def test_an_up_to_date_database_says_nothing_before_the_start(self):
        started = self.index(self.again, "Started server process")
        self.assertEqual(self.again[:started], [])

    def test_a_new_database_is_not_a_migration(self):
        with tempfile.TemporaryDirectory() as folder:
            lines = start_and_stop(Path(folder))
        started = self.index(lines, "Started server process")
        self.assertEqual(lines[:started], [])


if __name__ == "__main__":
    unittest.main()
