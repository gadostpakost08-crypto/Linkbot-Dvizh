"""Доставка утверждённых владельцем сообщений с учётом /stop и перезапуска."""
import asyncio
import logging
import sqlite3

from gateway import TelegramError


def report(s):
    queued = s.get("pending", 0) + s.get("sending", 0)
    return (f"Рассылка №{s['id']}\nПолучили · {s.get('sent', 0)}     В очереди · {queued}"
            f"\nОшибки · {s.get('failed', 0)}     Пропущено · {s.get('skipped', 0)}"
            f"\nБез подтверждения · {s.get('unknown', 0)}")


class Mailing:
    def __init__(self, api, db, admin):
        self.api, self.db, self.admin = api, db, admin
        self.event = asyncio.Event()

    def queue(self, mid, segment="all"):
        job = self.db.enqueue(self.admin, mid, segment)
        self.event.set()
        return job

    async def step(self):
        db = self.db
        task = db.one("SELECT * FROM broadcasts WHERE finished=0 ORDER BY id LIMIT 1")
        if not task:
            return False
        job = task["id"]
        if task["source_chat"] != self.admin:
            db.cancel_job(job)
        next_row = db.one("SELECT recipient FROM deliveries WHERE job=? AND status='pending' ORDER BY recipient LIMIT 1", job)
        if not next_row:
            with db.db:
                db.db.execute("UPDATE deliveries SET status='unknown' WHERE job=? AND status='sending'", (job,))
                db.db.execute("UPDATE broadcasts SET finished=1 WHERE id=?", (job,))
            try:
                await self.api.call("sendMessage", chat_id=self.admin, text=report(db.summary(job)))
            except TelegramError:
                logging.warning("Итог рассылки №%s доступен в /admin", job)
            return True
        uid = next_row[0]
        user = db.user(uid)
        if not user or user["optout"] or user["blocked"]:
            db.set_delivery(job, uid, "skipped")
            return True
        db.set_delivery(job, uid, "sending")
        try:
            await self.api.call("copyMessage", chat_id=uid, from_chat_id=task["source_chat"],
                                message_id=task["source_message"])
            result = "sent"
        except TelegramError as error:
            if error.code == 429:
                db.set_delivery(job, uid, "skipped" if db.one("SELECT stopped FROM broadcasts WHERE id=?",job)[0] else "pending")
                await asyncio.sleep(max(1, error.retry) + 1)
                return True
            if error.code == 403:
                db.flag(uid, "blocked")
            result = "unknown" if error.code >= 500 else "failed"
        db.set_delivery(job, uid, result)
        return True

    async def run(self):
        while True:
            self.event.clear()
            try:
                if await self.step():
                    await asyncio.sleep(0.09)
                else:
                    await self.event.wait()
            except sqlite3.Error:
                logging.warning("Очередь временно недоступна")
                await asyncio.sleep(5)
