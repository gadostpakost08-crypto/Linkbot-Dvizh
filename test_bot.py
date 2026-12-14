"""Тесты на временных данных. Telegram и внешние серверы не используются."""
import hashlib
import hmac
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

from aiohttp.test_utils import TestClient, TestServer

from bot import Bot
from config import Config, url
from gateway import TelegramError, status
from mini import make_app, verify_init
from storage import Store

BASE = dict(BOT_TOKEN="101:test_value", ADMIN_ID="19", CHANNEL_1_ID="-1001",
            CHANNEL_2_ID="-1002", CHANNEL_1_URL="t.me/+aaa", CHANNEL_2_URL="t.me/+bbb",
            CHAT_URL="@testchat", EXTRA_URL="https://demo.example/private", RAILWAY_PUBLIC_DOMAIN="demo.example")


def signed(uid=25, age=0):
    data = {"user": json.dumps({"id": uid, "first_name": "<Test>"}), "query_id": "S123",
            "auth_date": str(int(time.time()) - age), "signature": "test"}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    key = hmac.digest(b"WebAppData", BASE["BOT_TOKEN"].encode(), "sha256")
    data["hash"] = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


class Fake:
    def __init__(self):
        self.calls, self.cards, self.members, self.failures = [], [], {}, {}

    async def card(self, uid, mid, content, rows):
        self.cards.append((uid, mid, content, rows))
        return mid or 42

    async def call(self, method, **kwargs):
        self.calls.append((method, kwargs))
        cid = kwargs.get("chat_id")
        if cid in self.failures:
            raise self.failures[cid]
        if method == "getChatMember":
            return {"status": "administrator" if kwargs["user_id"] == 101 else self.members.get(cid, "member")}
        if method == "getChat":
            return {"id": -1001 if isinstance(cid, str) else cid, "title": "test", "type": "channel"}
        return {"message_id": len(self.calls) + 10}


class StorageTests(unittest.TestCase):
    def test_migration(self):
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "bot.db")
            db = sqlite3.connect(path)
            db.executescript("""
              CREATE TABLE users(id INTEGER PRIMARY KEY, starts INTEGER DEFAULT 0, last_seen INTEGER,
                                 captcha INTEGER DEFAULT 0, unlocked INTEGER DEFAULT 0);
              INSERT INTO users VALUES (1,9,100,1,1);
              CREATE TABLE broadcasts(id INTEGER PRIMARY KEY,source_chat INTEGER NOT NULL,
                  source_message INTEGER NOT NULL,finished INTEGER NOT NULL DEFAULT 0,UNIQUE(source_chat,source_message));
              CREATE TABLE deliveries(job INTEGER,recipient INTEGER,status TEXT,PRIMARY KEY(job,recipient));
              INSERT INTO broadcasts VALUES(1,19,23,0);
              INSERT INTO deliveries VALUES(1,1,'sending');
            """)
            db.close()
            store = Store(path)
            self.assertEqual(store.stats()["starts"], 9)
            self.assertEqual(store.user(1)["captcha"], 1)
            self.assertEqual(store.summary(1)["unknown"], 1)
            store.heart(1, "chat", True)
            store.close()
            store = Store(path)
            self.assertEqual(store.favorites(1), ["chat"])
            self.assertTrue(Path(path + ".before-v2").exists())
            saved = sqlite3.connect(path + ".before-v2")
            self.assertEqual(saved.execute("SELECT * FROM users").fetchone(), (1, 9, 100, 1, 1))
            self.assertEqual(saved.execute("SELECT status FROM deliveries").fetchone()[0], "sending")
            saved.close()
            store.close()

    def test_cfg(self):
        self.assertEqual(url("@hello"), "https://t.me/hello")
        for bad in ("http://example.org", "javascript:alert(1)", "https://u@bad.example",
                    "https://example.test/x y", "https://x\\@test.com", "https://a.example:66666"):
            self.assertFalse(url(bad))
        self.assertFalse(Config({**BASE, "WEBAPP_URL": "off"}).app)
        self.assertEqual(Config(BASE).app, "https://demo.example")
        with self.assertRaises(ValueError):
            Config({**BASE, "ADMIN_ID": "@test"})

    def test_telegram_signature(self):
        raw = signed()
        token = BASE["BOT_TOKEN"]
        self.assertEqual(verify_init(raw, token)["id"], 25)
        for data in (raw.replace("S123", "S199"), raw + "&user=1", signed(age=4000), signed(age=-90), "", None):
            self.assertIsNone(verify_init(data, token))
        self.assertIsNone(verify_init(raw, token + "2"))

    def test_restricted(self):
        for flag, expected in ((True, "ok"), (False, "missing")):
            self.assertEqual(status({"status":"restricted", "is_member":flag}), expected)


class Integration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = Store(":memory:")
        self.cfg = Config(BASE)
        self.tg = Fake()
        self.bot = Bot(self.cfg, self.s, self.tg, dict(id=101, username="demo"))
        self.http = TestClient(TestServer(make_app(self.bot)))
        await self.http.start_server()

    async def asyncTearDown(self):
        await self.http.close()
        self.s.close()

    def verified(self, uid=25):
        self.s.visit(uid, True)
        self.s.flag(uid, "captcha")

    async def act(self, text, uid=25, cb=False, chat_type="private"):
        msg = {"text":text, "chat":{"id":uid, "type":chat_type}, "from":{"id":uid}, "message_id":42}
        if cb:
            return await self.bot.process({"callback_query":{"data": text, "message": msg, "from":msg["from"], "id":"a"}})
        return await self.bot.process({"message":msg})

    async def api(self, action, actor=25, code=200, **extra):
        r = await self.http.post("/api",json={"init": signed(actor), "action":action, **extra})
        data = await r.json()
        self.assertEqual(r.status,code,data)
        return data

    async def test_captcha_old_buttons_and_gate(self):
        self.tg.members[-1002] = "left"
        await self.act("/start")
        form = self.bot.forms[25]
        await self.act(f"q:{form['nonce']}:99", cb=True)
        changed = self.bot.forms[25]
        self.assertNotEqual(form["expr"], changed["expr"])
        await self.act(f"q:{form['nonce']}:{form['answer']}", cb=True)
        self.assertEqual(self.s.user(25)["captcha"], 0)
        await self.act(changed["answer"])
        self.assertIn("Резервный канал · <b>подпишись", self.tg.cards[-1][2])
        self.assertNotIn("private", str(self.tg.cards[-1]))
        self.tg.members.clear()
        await self.act("dv:check", cb=True)
        self.assertIn("web_app", str(self.tg.cards[-1]))
        self.assertEqual(self.s.stats()["opened"], 1)
        self.tg.members[-1001]="left"
        await self.act("dv:reserve", cb=True)
        self.assertIn("Основной канал · <b>подпишись",self.tg.cards[-1][2])

    async def test_distinct_channel_addresses(self):
        self.cfg = Config({**BASE, "CHANNEL_2_ID":"@test"})
        access = Bot(self.cfg, self.s, self.tg, dict(id=101, username="demo")).access
        self.assertEqual(await access.check(25),["error","error"])
        self.assertIn("два разных",str(await access.diagnostics()))

    async def test_channel_error_diagnostic(self):
        self.tg.failures[-1001]=TelegramError(400,"Chat not found")
        self.assertEqual(await self.bot.access.check(25), ["error","ok"])
        self.assertIn("не найден",str(await self.bot.access.diagnostics()))
        self.assertIn("не найден",(await self.api("diagnose",19))["channels"][0]["issues"][0])

    async def test_native_favorites_mask_access(self):
        self.verified()
        await self.act("heart:chat",cb=True)
        self.assertEqual(self.s.favorites(25),["chat"])
        self.assertIn("chat",(await self.api("open"))["favorites"])
        await self.api("heart",key="chat",enabled=False)
        self.assertFalse(self.s.favorites(25))
        await self.act("saved", cb=True)
        self.assertIn("Сохрани",self.tg.cards[-1][2])

    async def test_access_denied(self):
        await self.act("/start", chat_type="group")
        self.assertFalse(self.s.user(25))
        await self.act("a:home",cb=True)
        self.assertFalse(self.tg.cards)
        self.assertTrue(self.tg.calls[-1][1]["show_alert"])
        await self.api("admin", code=403)
        await self.api("change", key="chat", code=403)
        await self.api("draft", text="test", code=403)
        await self.api("open", code=403)
        r=await self.http.post("/api",json={"init":"invalid","action":"admin"})
        self.assertEqual(r.status,401)
        self.verified()
        self.tg.members[-1002]="kicked"
        locked=await self.api("open")
        self.assertTrue(locked["locked"])
        self.assertNotIn("items",locked)
        self.assertNotIn("private",str(locked))

    async def test_static_allowlist(self):
        for route in ["/", "/style.css","/app.js","/icons.webp","/banner.jpg","/400Regular.woff","/700Bold.woff","/health"]:
            r=await self.http.get(route)
            self.assertEqual(r.status,200)
            body=await r.read()
            self.assertNotIn(BASE["BOT_TOKEN"].encode(),body)
            self.assertNotIn(BASE["EXTRA_URL"].encode(),body)
        for url_ in ["/.env","/config.py","/data/bot.db","/demo/preview.js","/bot.py"]:
            r=await self.http.get(url_)
            self.assertEqual(r.status,404)

    async def test_admin_changes_flow(self):
        self.verified()
        await self.api("change",19,key="channel",title="name",url="@new",code=400)
        await self.api("change",19,key="chat",title="Изменено",url="javascript:a",code=400)
        await self.api("change",19,key="chat",title="Изменено",url="@new",active=True)
        self.assertIn("https://t.me/new",str((await self.api("open"))["items"]))
        await self.act("/menu")
        self.assertIn("Изменено",str(self.tg.cards[-1]))
        await self.api("reset",19,key="chat")
        self.assertIn("testchat",str((await self.api("open"))["items"]))
        added=await self.api("change",19,title="Новая",url="@ok",active=True,reserve=True)
        item=added["buttons"][-1]
        await self.api("heart",key=item["key"],enabled=True)
        await self.api("reset",19,key=item["key"])
        self.assertEqual(self.s.favorites(25),[])

    async def test_native_admin_edit(self):
        await self.act("a:edit:chat",19,True)
        await self.act("Обсуждения\n@talks",19)
        self.assertEqual(self.s.overrides()["chat"]["title"],"Обсуждения")
        await self.act("a:hide:chat",19,True)
        self.assertNotIn("Обсуждения",str(self.cfg.catalog(self.s)))
        await self.act("a:reset:chat",19,True)
        self.assertEqual(self.s.overrides(),{})

    async def test_stats(self):
        self.verified()
        await self.api("open")
        await self.api("click",key="chat")
        await self.api("click",key="unknown",code=403)
        s=(await self.api("admin",19))["stats"]
        self.assertEqual((s["week"][-1]["starts"],s["week"][-1]["clicks"],s["links"]["chat"]),(1,1,1))

    async def test_post_confirmation_and_stop(self):
        self.verified(19)
        self.verified()
        await self.act("/stop")
        await self.act("/post",19)
        await self.act("Сообщение",19)
        self.assertFalse(self.s.stats()["job"])
        nonce=self.bot.forms[19]["nonce"]
        await self.act("yes:"+nonce,19,True)
        await self.act("yes:"+nonce,19,True)
        self.assertEqual(self.s.stats()["job"],{"id":1,"pending":1})
        await self.bot.mail.step()
        await self.bot.mail.step()
        self.assertEqual(self.s.summary(1),{"id":1,"sent":1})
        await self.act("/resume")
        job=self.bot.mail.queue(44)
        self.assertEqual(self.s.summary(job)["pending"],2)
        self.s.cancel_job(job)
        self.assertEqual(self.s.summary(job)["skipped"],2)

    async def test_draft_only(self):
        self.verified(19)
        await self.api("draft",19,text="Preview")
        self.assertFalse(self.s.stats()["job"])
        await self.act("no:"+self.bot.forms[19]["nonce"],19,True)
        self.assertFalse(self.s.stats()["job"])

    async def test_no_retry_after_unknown(self):
        self.verified()
        self.tg.failures[25]=TelegramError(503)
        self.assertEqual(self.bot.mail.queue(87),self.bot.mail.queue(87))
        await self.bot.mail.step()
        await self.bot.mail.step()
        self.assertEqual(self.s.summary(1),{"id":1,"unknown":1})
        self.assertFalse(await self.bot.mail.step())
        self.assertEqual(len([v for k,v in self.tg.calls if k=="copyMessage"]),1)

    async def test_real_id_identity_and_source(self):
        uid=7712345678901
        sender={"id":uid,"first_name":"Айбек","last_name":"Иванов","username":"old_name","language_code":"ru","is_premium":True}
        request={"text":"/start ig_reels","from":sender,"chat":{"type":"private","id":uid}}
        await self.bot.process({"message":request})
        first=self.s.profile(uid)
        self.assertEqual((first["username"],first["source"],first["premium"]),("old_name","ig_reels",1))
        request["from"]["username"]="new_name"
        request["text"]="/start later"
        await self.bot.process({"message":request})
        current=self.s.profile(uid)
        self.assertEqual((current["first_seen"],current["source"],current["starts"]),(first["first_seen"],"ig_reels",2))
        for query in ("АЙБЕК","иванов",str(uid),"@NEW_name"):
            page=await self.api("people",19,search=query)
            self.assertEqual(page["total"],1)
            self.assertEqual(page["rows"][0]["id"],uid)
        self.assertEqual((await self.api("people",19,search="@old_name"))["total"],0)
        self.assertEqual((await self.api("profile",19,uid=uid))["username"],"new_name")
        self.assertEqual(current["days"],1)
        self.assertEqual(self.s.stats()["week"][-1]["unique"],1)

    async def test_private_export_and_owner(self):
        import csv, io
        self.s.visit(201,True,dict(first_name="=1+1",last_name="@name",username="test201"))
        self.s.visit(202,False,dict(first_name="Даня",username="test202"))
        for action in ("people","profile","halt","export"):
            await self.api(action,25,403,confirm=True,uid=201,job=1)
        await self.api("export",19,400)
        await self.api("export",19,confirm=True,search="test201")
        docs=[k for m,k in self.tg.calls if m=="sendDocument"]
        self.assertEqual(len(docs),1)
        self.assertEqual(docs[0]["chat_id"],19)
        body=docs[0]["document"].decode("utf-8-sig")
        data=list(csv.reader(io.StringIO(body),delimiter=";"))
        self.assertEqual(len(data),2)
        self.assertEqual(data[1][:4],["201","test201","'=1+1","'@name"])
        self.assertNotIn("test202",body)
        self.assertNotIn("test_value",body)

    async def test_native_user_browser(self):
        self.verified()
        await self.act("/users 25",19)
        self.assertIn("Пользователи · 1",self.tg.cards[-1][2])
        await self.act("a:user:25",19,True)
        self.assertIn("<code>25</code>",self.tg.cards[-1][2])
        await self.act("/export",19)
        nonce=self.bot.forms[19]["token"]
        for uid in (25,19,19):
            await self.act("a:csv:"+nonce,uid,True)
        self.assertEqual(sum(m=="sendDocument" for m,k in self.tg.calls),1)

    async def test_join_stats_profile(self):
        self.verified()
        await self.act("/menu")
        await self.api("open")
        await self.api("click",key="channel")
        await self.api("click",key="chat")
        card=self.s.profile(25)
        self.assertEqual((card["menus"],card["apps"],card["clicks"]),(1,1,2))
        self.assertEqual(card["links"],{"chat":1,"channel":1})
        self.assertEqual(self.s.stats()["both"],1)
        self.tg.members[-1001]="left"
        await self.act("/menu")
        self.assertEqual(self.s.stats()["both"],0)
        self.assertEqual(self.s.stats()["opened"],1)
        self.assertEqual(len(self.s.stats()["month"]),30)

    async def test_segments_and_last_minute_optout(self):
        for uid in range(1,11):
            self.s.visit(uid,True)
            if uid%2==0:
                self.s.opened(uid)
        self.s.flag(2,"optout")
        self.s.flag(4,"blocked")
        self.assertEqual(self.s.recipients("opened"),3)
        self.assertEqual(self.s.recipients("all"),8)
        await self.api("draft",19,text="Test",segment="opened")
        nonce=self.bot.forms[19]["nonce"]
        await self.act("seg:"+nonce+":waiting",19,True)
        self.assertEqual(self.bot.forms[19]["segment"],"waiting")
        await self.act("yes:"+nonce,19,True)
        self.assertIsNone(self.s.stats()["job"])
        await self.act("seg:"+self.bot.forms[19]["nonce"]+":opened",19,True)
        await self.act("yes:"+self.bot.forms[19]["nonce"],19,True)
        self.assertEqual(self.s.summary(1)["pending"],3)
        self.s.flag(6,"optout")
        for _ in range(5):
            await self.bot.mail.step()
        ids=[args["chat_id"] for m,args in self.tg.calls if m=="copyMessage"]
        self.assertEqual(ids,[8,10])
        self.assertEqual(self.s.summary(1)["skipped"],1)
        history=(await self.api("admin",19))["history"]
        self.assertEqual(history[0]["segment"],"opened")
        self.assertEqual(history[0]["finished"],1)

    async def test_block_and_halt(self):
        self.verified()
        await self.bot.process({"my_chat_member":{"chat":{"type":"private","id":25},"new_chat_member":{"status":"kicked"}}})
        self.assertEqual(self.s.stats()["blocked"],1)
        self.assertEqual(self.s.recipients("all"),0)
        await self.bot.process({"my_chat_member":{"chat":{"type":"private","id":25},"new_chat_member":{"status":"member"}}})
        self.assertEqual(self.s.recipients("all"),1)
        self.bot.mail.queue(401)
        await self.api("halt",19,400,job=1)
        await self.api("halt",19,job=1,confirm=True)
        self.assertEqual(self.s.history()[0]["skipped"],1)
        self.assertEqual(self.s.history()[0]["stopped"],1)

    async def test_pagination_bad_filters_and_date_windows(self):
        for uid in range(30):
            self.s.visit(100+uid,True,user={"first_name":"Anna"})
        self.s.db.execute("UPDATE users SET first_seen=1,last_seen=1 WHERE id=100")
        self.s.db.execute("UPDATE users SET first_seen=1 WHERE id=101")
        self.s.db.commit()
        self.assertEqual(self.s.recipients("quiet"),1)
        self.assertEqual(self.s.recipients("week"),29)
        self.assertEqual(self.s.recipients("new"),28)
        self.assertEqual(self.s.stats()["returning7"],1)
        page=await self.api("people",19,group="all",page=3)
        self.assertEqual((len(page["rows"]),page["total"],page["pages"]),(6,30,4))
        await self.api("people",19,400,group="bogus")
        await self.api("people",19,400,page=-1)
        await self.api("draft",19,400,text="test",segment="muted")
        await self.api("profile",19,400,uid=-1)

    async def test_profiles_after_restart(self):
        with tempfile.TemporaryDirectory() as td:
            p=str(Path(td)/"bot.db")
            store=Store(p)
            store.visit(7412345678,True,{"username":"persistent","first_name":"Дана"},"profile")
            store.checked(7412345678, ["ok","missing"])
            store.flag(7412345678, "captcha")
            store.close()
            store=Store(p)
            u=store.profile(7412345678)
            self.assertEqual((u["username"],u["source"],u["ch1"],u["ch2"]),("persistent","profile","ok","missing"))
            self.assertEqual(store.stats()["new7"],1)
            data,n=await store.download("all","")
            self.assertIn(b"7412345678",data)
            self.assertEqual(n,1)
            store.close()
