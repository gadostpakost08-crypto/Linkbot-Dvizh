"""Небольшой клиент Bot API и проверка прав. Токен и приглашения в журнал не выводятся."""
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp

ROOT = Path(__file__).resolve().parent


class TelegramError(Exception):
    def __init__(self, code, detail="", retry=0):
        self.code, self.detail, self.retry = code, detail.lower(), retry
        super().__init__(f"Telegram {code}")


class Telegram:
    def __init__(self, session, token):
        self.session = session
        self.endpoint = "https://api.telegram.org/bot" + token + "/"
        self.banner = (ROOT / "banner.jpg").read_bytes()
        self.file_id = None

    async def call(self, method, **body):
        timeout = aiohttp.ClientTimeout(total=48 if method == "getUpdates" else 15)
        kwargs = {"json": body}
        if method == "sendPhoto" and body.get("photo") is None:
            data = aiohttp.FormData()
            for k, v in body.items():
                if k != "photo":
                    data.add_field(k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
            data.add_field("photo", self.banner, filename="banner.jpg", content_type="image/jpeg")
            kwargs = {"data": data}
        elif method == "sendDocument":
            data = aiohttp.FormData()
            data.add_field("chat_id", str(body["chat_id"]))
            data.add_field("caption", body["caption"])
            data.add_field("document", body["document"], filename="DVIZH_users.csv", content_type="text/csv")
            kwargs = {"data": data}
            timeout = aiohttp.ClientTimeout(total=45)
        try:
            async with self.session.post(self.endpoint + method, **kwargs, timeout=timeout) as response:
                r = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise TelegramError(503) from None
        if not isinstance(r, dict):
            raise TelegramError(503)
        if not r.get("ok"):
            raise TelegramError(r.get("error_code", 500), r.get("description", ""),
                                r.get("parameters", {}).get("retry_after", 0))
        return r["result"]

    async def card(self, uid, mid, content, rows):
        data = dict(chat_id=uid, caption=content, parse_mode="HTML", reply_markup={"inline_keyboard": rows})
        if mid:
            try:
                await self.call("editMessageCaption", message_id=mid, **data)
                return mid
            except TelegramError as err:
                if "not modified" in err.detail:
                    return mid
                if err.code != 400:
                    raise
        try:
            msg = await self.call("sendPhoto", photo=self.file_id, **data)
        except TelegramError as err:
            if self.file_id and err.code == 400 and "file" in err.detail:
                self.file_id = None
                msg = await self.call("sendPhoto", photo=None, **data)
            elif err.code == 400:
                fallback = await self.call("sendMessage", chat_id=uid, text=content, parse_mode="HTML",
                                           reply_markup=data["reply_markup"])
                return fallback["message_id"]
            else:
                raise
        if msg.get("photo"):
            self.file_id = msg["photo"][-1]["file_id"]
        return msg["message_id"]


def status(member):
    if member.get("status") in ("member", "administrator", "creator"):
        return "ok"
    if member.get("status") == "restricted" and member.get("is_member"):
        return "ok"
    return "missing"


def reason(error):
    if error.code == 429:
        return "Telegram просит повторить проверку позже."
    if error.code >= 500:
        return "Сбой связи с Telegram. Повтори проверку."
    if "chat not found" in error.detail:
        return "Канал не найден. Проверь ID и добавь этого бота в канал."
    if "kicked" in error.detail:
        return "Бота исключили из канала. Верни его и выдай права администратора."
    return "Нет доступа. Проверь ID и права администратора у бота."


class Access:
    def __init__(self, config, api, bot_id):
        self.channels, self.api, self.bot_id = config.channels, api, bot_id

    async def inspect(self, ch):
        info = dict(title=ch.title, id=None, issues=ch.issues())
        if ch.chat_id:
            try:
                chat = await self.api.call("getChat", chat_id=ch.chat_id)
                info.update(id=chat["id"], name=chat.get("title", ch.title)[:65])
                if chat.get("type") != "channel":
                    info["issues"].append("По этому ID найден не канал.")
                invite_path = urlsplit(ch.link).path.strip("/")
                if invite_path and not invite_path.startswith(("+", "joinchat/")):
                    aliases = [chat.get("username", ""), *chat.get("active_usernames", [])]
                    if invite_path.lower() not in {a.lower() for a in aliases}:
                        info["issues"].append("Публичная ссылка не совпадает с адресом канала.")
                own = await self.api.call("getChatMember", chat_id=chat["id"], user_id=self.bot_id)
                if own["status"] not in ("creator", "administrator"):
                    info["issues"].append("Назначь бота администратором канала.")
            except TelegramError as error:
                info["issues"].append(reason(error))
        return info

    async def diagnostics(self):
        a, b = await asyncio.gather(*(self.inspect(c) for c in self.channels))
        x, y = self.channels
        if ((a["id"] and a["id"] == b["id"]) or (x.link and x.link == y.link)
                or (x.chat_id and x.identifier.lower() == y.identifier.lower())):
            for info in (a, b):
                info["issues"].append("Нужны два разных канала и две разные ссылки.")
        return [a, b]

    async def check(self, uid):
        a, b = self.channels
        if (a.chat_id and a.identifier.lower() == b.identifier.lower()) or (a.link and a.link == b.link):
            return ["error", "error"]

        async def member(ch):
            if ch.issues():
                return "error", None
            try:
                ident = ch.chat_id
                if isinstance(ident, str):
                    ident = (await self.api.call("getChat", chat_id=ident))["id"]
                value = await self.api.call("getChatMember", chat_id=ident, user_id=uid)
                return status(value), ident
            except TelegramError:
                return "error", None

        first, second = await asyncio.gather(member(a), member(b))
        if first[1] and first[1] == second[1]:
            return ["error", "error"]
        return [first[0], second[0]]
