"""Проверки сериализации Bot API на локальном тестовом сервере."""
import json
import unittest

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer

from gateway import Telegram, TelegramError


class GatewayTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.payloads = []

        async def handler(req):
            method = req.match_info["method"]
            if req.content_type.startswith("multipart"):
                data = await req.post()
                photo = data["photo"]
                self.assertEqual(photo.content_type, "image/jpeg")
                self.assertEqual(photo.file.read(2), b"\xff\xd8")
                self.payloads.append((method, json.loads(data["reply_markup"])))
            else:
                self.payloads.append((method, await req.json()))
            if method == "editMessageCaption":
                return web.json_response({"ok": False, "error_code": 400, "description": "message is not modified"})
            if method == "copyMessage":
                return web.json_response({"ok": False, "error_code": 429, "description":"Retry",
                                          "parameters":{"retry_after": 15}}, status=429)
            return web.json_response({"ok": True, "result": {"message_id": 12, "photo":[{"file_id":"cached"}]}})

        app = web.Application()
        app.router.add_post("/{method}", handler)
        self.server = TestServer(app)
        await self.server.start_server()
        self.session = ClientSession()
        self.tg = Telegram(self.session, "1234:test")
        self.tg.endpoint = str(self.server.make_url("/"))

    async def asyncTearDown(self):
        await self.session.close()
        await self.server.close()

    async def test_send_cache_and_edit(self):
        rows = [[{"text": "Канал", "url": "https://t.me/test"}]]
        self.assertEqual(await self.tg.card(5, None, "Вход", rows),12)
        self.assertEqual(self.payloads[0],("sendPhoto", {"inline_keyboard": rows}))
        self.assertEqual(self.tg.file_id,"cached")
        await self.tg.card(5, None, "Вход", rows)
        self.assertEqual(self.payloads[-1][1]["photo"], "cached")
        self.assertEqual(await self.tg.card(5,12,"Вход",rows),12)
        self.assertEqual(len(self.payloads),3)

    async def test_retry_after(self):
        with self.assertRaises(TelegramError) as raised:
            await self.tg.call("copyMessage", chat_id=5)
        self.assertEqual(raised.exception.retry,15)
        self.assertEqual(raised.exception.code,429)
