"""Один процесс, одно соединение WAL. Транзакции не пересекаются с await."""
import asyncio
import json
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from audience import Audience, day, filters
from config import url


class Store(Audience):
    def __init__(self, path):
        path = str(path)
        self.path = path
        self.export_lock = asyncio.Lock()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = db = sqlite3.connect(path, timeout=5)
        db.row_factory = sqlite3.Row
        cols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
        if cols and not {"id", "starts", "last_seen", "captcha", "unlocked"} <= cols:
            db.close()
            raise ValueError("Другая схема users. Проверь DB_PATH. Данные не изменены.")
        if cols and "first_seen" not in cols:
            saved = Path(path + ".before-v2")
            if not saved.exists():
                tmp = saved.with_suffix(".before-v2.tmp")
                with closing(sqlite3.connect(tmp)) as copy:
                    db.backup(copy)
                tmp.replace(saved)
        db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, starts INTEGER DEFAULT 0, last_seen INTEGER,
                captcha INTEGER DEFAULT 0, unlocked INTEGER DEFAULT 0, optout INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS broadcasts (
                id INTEGER PRIMARY KEY, source_chat INTEGER NOT NULL,
                source_message INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0,
                UNIQUE(source_chat,source_message)
            );
            CREATE TABLE IF NOT EXISTS deliveries (
                job INTEGER NOT NULL, recipient INTEGER NOT NULL, status TEXT NOT NULL,
                PRIMARY KEY(job,recipient)
            );
            CREATE INDEX IF NOT EXISTS delivery_queue ON deliveries(job,status,recipient);
            UPDATE deliveries SET status='unknown' WHERE status='sending';
            CREATE TABLE IF NOT EXISTS hearts (uid INTEGER, name TEXT, PRIMARY KEY(uid,name));
            CREATE TABLE IF NOT EXISTS buttons (name TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS daily (
                dt TEXT, name TEXT, hits INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(dt,name)
            );
        """)
        if cols and "optout" not in cols:
            db.execute("ALTER TABLE users ADD COLUMN optout INTEGER DEFAULT 0")
        db.commit()
        self.setup_profiles()

    async def download(self, group, search):
        # Для большой выгрузки открываем отдельное соединение только на чтение.
        def build():
            with closing(sqlite3.connect(Path(self.path).resolve().as_uri() + "?mode=ro", uri=True)) as reader:
                reader.row_factory = sqlite3.Row
                connection = Audience()
                connection.db = reader
                return connection.export_csv(group, search)
        if self.path == ":memory:":
            return self.export_csv(group, search)
        async with self.export_lock:
            return await asyncio.to_thread(build)

    def close(self):
        self.db.close()

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def user(self, uid):
        return self.one("SELECT * FROM users WHERE id=?", uid)

    def flag(self, uid, key, value=True):
        if key not in ("captcha", "unlocked", "optout", "blocked"):
            raise ValueError("Неизвестный параметр")
        with self.db:
            self.db.execute(f"UPDATE users SET {key}=? WHERE id=?", (int(value), uid))

    def _count(self, name):
        self.db.execute("""INSERT INTO daily VALUES (?,?,1)
                           ON CONFLICT(dt,name) DO UPDATE SET hits=hits+1""", (day(), name))

    def count(self, name):
        with self.db:
            self._count(name)

    def favorites(self, uid):
        return [r[0] for r in self.db.execute("SELECT name FROM hearts WHERE uid=? ORDER BY rowid", (uid,))]

    def heart(self, uid, key, enabled):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO hearts VALUES (?,?)" if enabled
                            else "DELETE FROM hearts WHERE uid=? AND name=?", (uid, key))
        return self.favorites(uid)

    def overrides(self):
        return {key: json.loads(body) for key, body in self.db.execute("SELECT * FROM buttons ORDER BY rowid")}

    def change(self, config, key, title="", target="", active=True, reserve=False, reset=False):
        existing = {x["key"]: x for x in config.catalog(self, True)}
        current = existing.get(key)
        if current and current.get("fixed"):
            raise ValueError("Обязательные каналы настраиваются в Variables.")
        if not current and (key or reset):
            raise ValueError("Кнопка уже удалена. Обнови список.")
        if reset:
            with self.db:
                self.db.execute("DELETE FROM buttons WHERE name=?", (key,))
                if key.startswith("new_"):
                    self.db.execute("DELETE FROM hearts WHERE name=?", (key,))
            return
        if not current and len(existing) >= 21:
            raise ValueError("Уже создано 12 дополнительных кнопок.")
        if not isinstance(title, str) or not title.isprintable() or not 1 <= len(title.strip()) <= 26:
            raise ValueError("Название должно содержать от 1 до 26 символов.")
        if not url(target):
            raise ValueError("Укажи рабочий адрес https://… или @username.")
        key = key or "new_" + secrets.token_hex(4)
        item = dict(key=key, title=title.strip(), url=url(target), reserve=bool(reserve),
                    active=bool(active), icon=(current or {}).get("icon", "link"))
        with self.db:
            self.db.execute("INSERT INTO buttons VALUES (?,?) ON CONFLICT(name) DO UPDATE SET body=excluded.body",
                            (key, json.dumps(item)))
        return key

    def enqueue(self, uid, mid, segment="all"):
        match = filters(segment, delivery=True)
        with self.db:
            cur = self.db.execute("""INSERT OR IGNORE INTO broadcasts
                  (source_chat,source_message,segment,created) VALUES (?,?,?,?)""",
                                  (uid, mid, segment, int(time.time())))
            if cur.rowcount:
                self.db.execute("INSERT INTO deliveries SELECT ?,id,'pending' FROM users WHERE "+match,
                                (cur.lastrowid,))
                return cur.lastrowid
            return self.one("SELECT id FROM broadcasts WHERE source_chat=? AND source_message=?", uid, mid)[0]

    def summary(self, job):
        return dict(self.db.execute("SELECT status, COUNT(*) FROM deliveries WHERE job=? GROUP BY status",
                                    (job,)), id=job)

    def set_delivery(self, job, uid, result):
        with self.db:
            self.db.execute("UPDATE deliveries SET status=? WHERE job=? AND recipient=?", (result, job, uid))

    def cancel_job(self, job):
        with self.db:
            self.db.execute("UPDATE broadcasts SET stopped=1 WHERE id=? AND finished=0", (job,))
            self.db.execute("UPDATE deliveries SET status='skipped' WHERE job=? AND status='pending'", (job,))
