"""ДВИЖ · Telegram Link Bot и Mini App в одном сервисе."""
import asyncio
import logging
import secrets
import signal
import time
from contextlib import suppress
from html import escape

from aiohttp import ClientSession, web

from config import Config
from audience import SEGMENTS, stamp
from gateway import Access, Telegram, TelegramError
from mailing import Mailing, report
from mini import make_app
from storage import Store

rng = secrets.SystemRandom()


def btn(title, action="", *, link="", app="", color=""):
    b = {"text": title}
    if app:
        b["web_app"] = {"url": app}
    elif link:
        b["url"] = link
    else:
        b["callback_data"] = action
    if color:
        b["style"] = color
    return b


def pairs(buttons):
    rows = []
    for b in buttons:
        if rows and len(rows[-1]) == 1 and len(b["text"]) <= 15 and len(rows[-1][0]["text"]) <= 15:
            rows[-1].append(b)
        else:
            rows.append([b])
    return rows


HOME = [btn("‹   В главное меню", "main")]
PANEL = [btn("‹   Управление", "a:home")]


class Bot:
    def __init__(self, cfg, db, api, me):
        self.cfg, self.db, self.api = cfg, db, api
        self.username = me["username"]
        self.access = Access(cfg, api, me["id"])
        self.mail = Mailing(api, db, cfg.admin)
        self.forms = {}
        self.people_query = ("", 0)
        self.locks = [asyncio.Lock() for _ in range(256)]

    def lock(self, uid):
        return self.locks[uid % len(self.locks)]

    async def say(self, uid, text, rows=None):
        data = {"chat_id": uid, "text": text, "parse_mode": "HTML",
                "link_preview_options": {"is_disabled": True}}
        if rows:
            data["reply_markup"] = {"inline_keyboard": rows}
        return await self.api.call("sendMessage", **data)

    async def captcha(self, uid, mid=None, retry=False):
        now = time.time()
        previous = self.forms.get(uid, {})
        if len(self.forms) > 4000:
            self.forms = {k: v for k, v in self.forms.items() if not v.get("until") or v["until"] > now}
        while True:
            x, y = rng.randint(4, 12), rng.randint(1, 4)
            plus = rng.choice([True, False])
            expr = f"{x} {'+' if plus else '−'} {y}"
            if expr != previous.get("expr"):
                break
        answer = x + y if plus else x - y
        choices = rng.sample([i for i in range(max(0, answer-4), answer+5) if i != answer], 3) + [answer]
        rng.shuffle(choices)
        nonce = secrets.token_hex(5)
        rows = [[btn(str(i), f"q:{nonce}:{i}") for i in choices]]
        prompt = "Попробуй ещё раз" if retry else "Выбери ответ"
        text = f"<b>Вход в ДВИЖ</b>     1 / 2\n\n{prompt}   ·   <b>{expr} = ?</b>\n\nДанные профиля · /privacy"
        sent = await self.api.card(uid, mid, text, rows)
        self.forms[uid] = dict(mode="q", answer=str(answer), nonce=nonce, expr=expr,
                               mid=sent, until=now + 180)

    async def solve(self, uid, answer, nonce=None, mid=None):
        form = self.forms.get(uid, {})
        if form.get("mode") != "q" or (nonce and (form["nonce"] != nonce or form["mid"] != mid)):
            return await self.say(uid, "Этот пример уже закрыт. Нажми /menu.")
        if time.time() > form["until"]:
            return await self.captcha(uid, form["mid"])
        if form["answer"] != answer:
            return await self.captcha(uid, form["mid"], True)
        self.forms.pop(uid, None)
        self.db.flag(uid, "captcha")
        await self.menu(uid, form["mid"])

    async def menu(self, uid, mid=None, action="main"):
        if not self.db.user(uid)["captcha"]:
            return await self.captcha(uid, mid)
        states = await self.access.check(uid)
        self.db.checked(uid,states)
        if states != ["ok", "ok"]:
            text = "<b>Подписки</b>     2 / 2\n\n"
            rows = []
            for ch, state in zip(self.cfg.channels, states):
                tag = {"ok": "подписка есть", "missing": "подпишись", "error": "проверка недоступна"}[state]
                text += f"{ch.title} · <b>{tag}</b>\n"
                if ch.link:
                    rows.append([btn(("✓   " if state == "ok" else "") + ch.title, link=ch.link,
                                     color="success" if state == "ok" else "")])
            if "error" in states:
                text += "\nПовтори проверку позже." if uid != self.cfg.admin else "\nПроверь настройки через /channels."
            else:
                text += "\nЕсли отправил заявку, дождись одобрения."
            rows.append([btn("Проверить подписки", "check2", color="danger")])
            return await self.api.card(uid, mid, text, rows)

        items = self.cfg.catalog(self.db)
        saved = self.db.favorites(uid)
        if action.startswith("heart:"):
            key = action[6:]
            if any(x["key"] == key for x in items):
                saved = self.db.heart(uid, key, key not in saved)
            action = "select"
        starred = [x for x in items if x["key"] in saved]

        def links(values):
            return pairs([btn(v["title"], link=v["url"]) for v in values])

        if action == "reserve":
            text = "<b>Резерв</b>\n\nЗапасные ссылки на случай, если основные не открываются."
            rows = links([x for x in items if x["reserve"]]) + [HOME]
        elif action == "saved":
            text = "<b>Избранное</b>\n\n" + ("Твои быстрые ссылки." if starred else "Сохрани здесь ссылки, которыми пользуешься чаще всего.")
            rows = links(starred) + [[btn("Изменить избранное", "select", color="danger")], HOME]
        elif action == "select":
            text = "<b>Избранное</b>\n\nОтметь нужные ссылки. Изменения сохраняются сразу."
            rows = pairs([btn(("♥  " if x in starred else "♡  ") + x["title"], "heart:" + x["key"],
                              color="danger" if x in starred else "") for x in items])
            rows.append([btn("Готово", "saved")])
        elif action == "settings":
            muted = self.db.user(uid)["optout"]
            text = "<b>Уведомления</b>\n\nРассылка " + ("выключена." if muted else "включена.") + "\nДоступ к меню сохранится в любом случае."
            rows = [[btn("Включить" if muted else "Выключить", "on" if muted else "off")], HOME]
        else:
            text = "<b>ДВИЖ</b>   /   Все ссылки\n\nОбе подписки подтверждены."
            rows = []
            if self.cfg.app:
                rows.append([btn("Открыть ДВИЖ   ↗", app=self.cfg.app + "/", color="danger")])
            rows.extend(links([x for x in items if not x["reserve"]]))
            rows += [[btn("♡  Избранное", "saved"), btn("Резерв", "reserve")],
                     [btn("Уведомления", "settings")]]
            if uid == self.cfg.admin:
                rows.append([btn("Управление", "a:home")])
        await self.api.card(uid, mid, text, rows)
        self.db.opened(uid, action not in ("select","reserve","saved","settings"))

    async def admin(self, uid, mid=None, action="home"):
        if uid != self.cfg.admin:
            return
        previous=self.forms.pop(uid, {})
        rows = [PANEL]
        if action == "users":
            return await self.people(uid,mid)
        elif action == "find":
            self.forms[uid] = {"mode":"find"}
            return await self.api.card(uid,mid,"<b>Поиск</b>\n\nПришли Telegram ID, @username или имя.",
                                       [[btn("‹   К списку","a:return")]])
        elif action.startswith("page:") or action == "return":
            query, page = self.people_query
            if action != "return":
                page = int(action.split(":")[1])
            return await self.people(uid,mid,page,query)
        elif action.startswith("user:"):
            try:
                return await self.profile(uid,mid,int(action.split(":")[1]))
            except ValueError:
                return await self.people(uid,mid)
        elif action == "export":
            query, _ = self.people_query
            n=self.db.people(search=query)["total"]
            token=secrets.token_hex(5)
            self.forms[uid]={"mode":"export","token":token,"query":query,"until":time.time()+300}
            text=(f"<b>Выгрузить {n} записей?</b>\n\nФайл содержит ID и профили пользователей. "
                  "Он придёт только в этот личный чат.")
            rows=[[btn("Получить CSV","a:csv:"+token,color="danger")],[btn("Отмена","a:return")]]
        elif action.startswith("csv:"):
            if (previous.get("mode")!="export" or previous["token"]!=action.split(":")[-1]
                    or previous["until"]<time.time()):
                return await self.say(uid,"Подтверждение устарело. Открой /export.")
            try:
                return await self.export(uid,search=previous["query"])
            except (ValueError,TelegramError):
                return await self.say(uid,"Выгрузка не удалась. Проверь выборку и повтори запрос.")
        elif action == "channels":
            text = "<b>Доступ к каналам</b>"
            for ch in await self.access.diagnostics():
                text += "\n\n<b>" + escape(ch["title"]) + "</b>"
                if ch["id"]:
                    text += "\n" + escape(ch["name"]) + "  ·  <code>" + str(ch["id"]) + "</code>"
                text += "\n" + ("\n".join(map(escape, ch["issues"])) or "✓  Бот администратор")
            text += "\n\nУзнать ID можно, переслав мне пост из канала. Приватные приглашения проверь отдельно."
            rows.insert(0, [btn("Проверить заново", "a:channels")])
        elif action == "stats":
            s = self.db.stats()
            clicks = sum(d["clicks"] for d in s["week"])
            percent=round(100*s["opened"]/max(1,s["users"]),1)
            text = (f"<b>Аудитория · {s['users']}</b>\nЗапуски за всё время   {s['starts']}"
                    f"\n\n<b>Уникальные пользователи</b>     24 ч / 7 д / 30 д"
                    f"\nАктивны   {s['active']} / {s['active7']} / {s['active30']}"
                    f"\nНовые   {s['new24']} / {s['new7']} / {s['new30']}"
                    f"\nВернулись за 7 дней   {s['returning7']}"
                    f"\n\nКапча   {s['verified']}    ·    Открыли меню   {s['opened']} ({percent}%)"
                    f"\nОбе подписки при проверке   {s['both']}"
                    f"\nОткрывали Mini App   {s['app_users']}\nНажатия за 7 дней   {clicks}"
                    f"\n\nДля рассылки   {s['audience']}    ·    Отписались   {s['muted']}"
                    f"\nЗаблокировали бота   {s['blocked']}    ·    Premium   {s['premium']}")
            rows.insert(0,[btn("Пользователи","a:users"),btn("Обновить","a:stats")])
            if s["job"]:
                text += "\n\n" + report(s["job"])
                if s["job"].get("pending"):
                    rows.insert(0, [btn("Остановить рассылку", "a:halt:" + str(s["job"]["id"]), color="danger")])
        elif action.startswith("halt:"):
            job = int(action.split(":")[1])
            text = f"<b>Остановить рассылку №{job}?</b>\n\nУже отправленные сообщения останутся у получателей."
            rows = [[btn("Остановить", f"a:stop:{job}", color="danger")], [btn("Назад", "a:stats")]]
        elif action.startswith("stop:"):
            self.db.cancel_job(int(action.split(":")[1]))
            return await self.admin(uid, mid, "stats")
        elif action == "history":
            text = "<b>Последние рассылки</b>"
            hist = self.db.history(6)
            if not hist:
                text += "\n\nПока нет отправок."
            for job in hist:
                text += (f"\n\n№{job['id']}  ·  {stamp(job['created'])}  ·  {SEGMENTS.get(job['segment'],'Все')}"
                         f"\nДоставлено {job.get('sent',0)}  ·  Ошибки {job.get('failed',0)}"
                         f"\nБез ответа {job.get('unknown',0)}  ·  Пропущено {job.get('skipped',0)}")
                if job.get("pending"):
                    rows.insert(0,[btn(f"Остановить №{job['id']}", "a:halt:"+str(job["id"]))])
        elif action == "post":
            self.forms[uid] = {"mode": "post"}
            text = "<b>Новая рассылка</b>\n\nПришли один текст, фото или видео. Сначала покажу копию для подтверждения."
        elif action == "links":
            text = "<b>Кнопки меню</b>\n\nВыбери кнопку для правки. Знаком ✓ отмечены видимые. Каналы меняются в Railway."
            rows = pairs([btn(("✓  " if x["active"] else "○  ") + x["title"], "a:edit:" + x["key"])
                          for x in self.cfg.catalog(self.db, True) if not x.get("fixed")])
            rows.extend([[btn("＋  Добавить ссылку", "a:edit:", color="danger")], PANEL])
        elif action.startswith(("edit:", "hide:", "reset:")):
            op, key = action.split(":", 1)
            item = next((i for i in self.cfg.catalog(self.db, True) if i["key"] == key), None)
            if key and (not item or item.get("fixed")):
                return await self.admin(uid, mid, "links")
            if op != "edit" and item:
                if op == "hide":
                    self.db.change(self.cfg, key, item["title"], item["url"], not item["active"], item["reserve"])
                else:
                    self.db.change(self.cfg, key, reset=True)
                return await self.admin(uid, mid, "links")
            self.forms[uid] = {"mode": "edit", "key": key}
            text = "<b>" + (escape(item["title"]) if item else "Новая кнопка") + "</b>\n\n"
            if item and item["url"]:
                text += "<code>" + escape(item["url"][:160]) + "</code>\n\n"
            text += "Пришли название в первой строке и ссылку во второй. Для резерва добавь третью строку «резерв»."
            if item:
                text += "\nМожно отправить только новую ссылку."
            rows = [[btn("‹  Все кнопки", "a:links")]]
            if item and item["url"]:
                rows.insert(0, [btn("Скрыть" if item["active"] else "Показать", "a:hide:" + key)])
            if item and (item.get("changed") or key.startswith("new_")):
                rows.insert(0, [btn("Удалить кнопку" if key.startswith("new_") else "Вернуть из Variables", "a:reset:" + key)])
        else:
            s = self.db.stats()
            text = (f"<b>Управление ДВИЖ</b>\n\nПользователи   <b>{s['users']}</b>"
                    f"\nАктивны за сутки   <b>{s['active']}</b>\nЗапуски сегодня   <b>{s['week'][-1]['starts']}</b>")
            rows = [[btn("Пользователи", "a:users"), btn("Статистика", "a:stats")],
                    [btn("Каналы", "a:channels"),btn("История", "a:history")],
                    [btn("Кнопки меню", "a:links"), btn("Рассылка", "a:post")], HOME]
            if self.cfg.app:
                rows.insert(0, [btn("Панель ДВИЖ   ↗", app=self.cfg.app + "/?tab=admin", color="danger")])
        await self.api.card(uid, mid, text, rows)

    async def export(self, uid, group="all", search=""):
        if uid != self.cfg.admin:
            return
        data, n = await self.db.download(group, search)
        if not n:
            raise ValueError("В этой выборке нет пользователей.")
        await self.api.call("sendDocument", chat_id=uid, document=data,
                            caption=f"ДВИЖ · Пользователи · {n} записей\nВремя по Алматы. Храни файл в закрытом месте.")

    async def people(self, uid, mid=None, page=0, search=""):
        if uid != self.cfg.admin:
            return
        found = self.db.people(search=search, page=page, size=6)
        self.people_query = (search, found["page"])
        text = f"<b>Пользователи · {found['total']}</b>\n\nПоиск по Telegram ID, @username или имени."
        if search:
            text += "\nЗапрос · " + escape(search[:48])
        rows = []
        for r in found["rows"]:
            who = ("@" + r["username"]) if r["username"] else (r["first_name"] or "Профиль")
            rows.append([btn(f"{who[:16]}  ·  {r['id']}", "a:user:" + str(r["id"]))])
        page = found["page"]
        arrows=[]
        if page:
            arrows.append(btn("‹  Назад", f"a:page:{page-1}"))
        if page+1<found["pages"]:
            arrows.append(btn("Дальше  ›", f"a:page:{page+1}"))
        if arrows:
            rows.append(arrows)
        rows.extend([[btn("Поиск", "a:find"), btn("Все", "a:users")],
                     [btn("Выгрузить CSV", "a:export")], PANEL])
        return await self.api.card(uid, mid, text, rows)

    async def profile(self, uid, mid, who):
        if uid != self.cfg.admin:
            return
        x=self.db.profile(who)
        title = " ".join(v for v in [x["first_name"], x["last_name"]] if v)
        username = "@" + x["username"] if x["username"] else "—"
        mailing = "бот заблокирован" if x["blocked"] else "выключена" if x["optout"] else "включена"
        check = {"ok":"да", "missing":"нет", "error":"ошибка"}
        premium = {None:"—",1:"да",0:"нет"}[x["premium"]]
        text = (f"<b>{escape(title[:90] or 'Профиль')}</b>   {escape(username)}\n"
                f"Telegram ID   <code>{who}</code>\nЯзык   {escape(x['language'] or '—')}   ·   Premium   {premium}"
                f"\n\nПервый визит   {stamp(x['first_seen'])}\nПоследний   {stamp(x['last_seen'])}"
                f"\nИсточник   {escape(x['source'] or '—')}\nАктивных дней   {x['days']}"
                f"\nЗапуски   {x['starts']}   ·   Меню   {x['menus']}"
                f"\nMini App   {x['apps']}   ·   Нажатия   {x['clicks']}"
                f"\nКапча   {'да' if x['captcha'] else 'нет'}   ·   Был в меню   {'да' if x['unlocked'] else 'нет'}"
                f"\n\nПроверка   {stamp(x['checked_at'])}"
                f"\nОсновной   {check.get(x['ch1'],'—')}   ·   Резервный   {check.get(x['ch2'],'—')}"
                f"\nРассылка   {mailing}   ·   Доставлено   {x['delivery'].get('sent',0)}")
        return await self.api.card(uid,mid,text,[[btn("‹   К списку","a:return")],PANEL])

    async def confirm(self, uid, mid, segment="all", edit_mid=None):
        if uid != self.cfg.admin or segment not in SEGMENTS:
            return
        nonce = secrets.token_hex(6)
        self.forms[uid] = dict(mode="confirm", nonce=nonce, mid=mid, until=time.time() + 1800, segment=segment)
        audience = self.db.recipients(segment)
        text = ("<b>Предпросмотр выше</b>\n\nВыбери аудиторию. Отписавшиеся и заблокировавшие бота исключены."
                f"\n\n{SEGMENTS[segment]} · <b>{audience}</b> получателей")
        options=[btn(("✓ " if k==segment else "")+label, f"seg:{nonce}:{k}") for k,label in SEGMENTS.items()]
        rows=[options[i:i+2] for i in range(0,len(options),2)]
        if audience:
            rows.append([btn(f"Отправить · {audience}", "yes:" + nonce, color="danger")])
        rows.append([btn("Отмена","no:" + nonce)])
        if edit_mid:
            return await self.api.call("editMessageText",chat_id=uid,message_id=edit_mid,
                                       text=text,parse_mode="HTML",reply_markup={"inline_keyboard":rows})
        return await self.say(uid, text, rows)

    async def message(self, uid, msg):
        text = msg.get("text", "").strip()
        cmd = text.split(maxsplit=1)[0].split("@")[0].lower() if text else ""
        admin = uid == self.cfg.admin
        form = self.forms.get(uid, {})
        if cmd in ("/start", "/menu", "/cancel"):
            self.forms.pop(uid, None)
            return await self.menu(uid)
        if cmd in ("/stop", "/resume"):
            self.db.flag(uid, "optout", cmd == "/stop")
            return await self.say(uid, "Рассылка выключена. Включить снова — /resume." if cmd == "/stop"
                                  else "Рассылка включена. Отключить — /stop.")
        if cmd == "/privacy":
            return await self.say(uid, "Бот сохраняет Telegram ID, доступные поля профиля, даты активности, "
                "метку первого перехода, счётчики действий, проверки каналов и результаты рассылок. "
                "Они доступны владельцу. Для отключения рассылки нажми /stop.")
        if admin and cmd in ("/users","/user"):
            self.forms.pop(uid,None)
            return await self.people(uid, search=text.partition(" ")[2])
        if admin and cmd == "/export":
            self.people_query=("",0)
        if admin and cmd in ("/admin", "/channels", "/stats", "/links", "/post", "/history", "/export"):
            return await self.admin(uid, action=cmd[1:])
        if cmd == "/help":
            return await self.say(uid, "/menu — все ссылки\n/stop — отключить рассылку\n/resume — включить рассылку\n/privacy — данные профиля")
        if form.get("mode") == "q" and text and not text.startswith("/"):
            return await self.solve(uid, text)
        if admin and form.get("mode") == "find" and text:
            self.forms.pop(uid,None)
            return await self.people(uid,search=text)
        if admin and form.get("mode") == "edit":
            parts = [s.strip() for s in text.splitlines()]
            key = form["key"]
            item = next((x for x in self.cfg.catalog(self.db, True) if x["key"] == key), None)
            if len(parts) == 1 and item:
                title, target, reserve = item["title"], parts[0], item["reserve"]
            elif len(parts) in (2, 3) and (len(parts) == 2 or parts[2].lower() == "резерв"):
                title, target, reserve = parts[0], parts[1], len(parts) == 3
            else:
                return await self.say(uid, "Пришли название и ссылку на разных строках или нажми /admin.")
            try:
                self.db.change(self.cfg, key, title, target, True, reserve)
            except ValueError as ex:
                return await self.say(uid, escape(str(ex)))
            return await self.admin(uid, action="links")
        if admin and form.get("mode") == "post":
            if msg.get("media_group_id") or not (text or msg.get("photo") or msg.get("video")):
                return await self.say(uid, "Нужен один текст, одно фото или видео. Альбомы не поддерживаются.")
            try:
                copy = await self.api.call("copyMessage", chat_id=uid, from_chat_id=uid, message_id=msg["message_id"])
            except TelegramError:
                return await self.say(uid, "Telegram не смог скопировать пост. Пришли другой оригинал.")
            return await self.confirm(uid, copy["message_id"])
        origin = msg.get("forward_origin", {})
        if admin and origin.get("type") == "channel":
            chat = origin["chat"]
            return await self.say(uid, f"{escape(chat.get('title', 'Канал'))}\nID   <code>{chat['id']}</code>")
        await self.say(uid, "Открой /menu, чтобы увидеть ссылки.")

    async def callback(self, uid, cb):
        data = cb.get("data", "")
        mid = cb["message"]["message_id"]
        privileged = data.startswith(("a:", "staff:", "yes:", "no:", "seg:"))
        forbidden = privileged and uid != self.cfg.admin
        with suppress(TelegramError):
            await self.api.call("answerCallbackQuery", callback_query_id=cb["id"],
                                text="Только для владельца." if forbidden else "", show_alert=forbidden)
        if forbidden:
            return
        if data.startswith("q:") and len(data.split(":")) == 3:
            _, nonce, answer = data.split(":")
            return await self.solve(uid, answer, nonce, mid)
        if data.startswith("a:"):
            return await self.admin(uid, mid, data[2:])
        if data.startswith("staff:"):
            return await self.admin(uid)
        if data.startswith("seg:"):
            form=self.forms.get(uid,{})
            parts=data.split(":")
            if (len(parts)!=3 or form.get("mode")!="confirm" or form["nonce"]!=parts[1]
                    or time.time()>form["until"] or parts[2] not in SEGMENTS):
                return await self.say(uid,"Этот черновик уже закрыт.")
            return await self.confirm(uid,form["mid"],parts[2],mid)
        if data.startswith(("yes:", "no:")):
            form = self.forms.get(uid, {})
            if form.get("mode") != "confirm" or form["nonce"] != data.split(":")[-1] or time.time() > form["until"]:
                return await self.say(uid, "Черновик закрыт. Создать новый — /post.")
            self.forms.pop(uid, None)
            response = "Рассылка отменена."
            if data.startswith("yes:"):
                job = self.mail.queue(form["mid"],form["segment"])
                response = f"Рассылка №{job} в очереди. Статус и остановка — /stats."
            return await self.api.call("editMessageText", chat_id=uid, message_id=mid, text=response)
        if data in ("on", "off"):
            self.db.flag(uid, "optout", data == "off")
            data = "settings"
        if data.startswith("dv:") or data == "check":
            mid = None
            data = "reserve" if data == "dv:reserve" else "main"
        await self.menu(uid, mid, data)

    async def process(self, update):
        if "my_chat_member" in update:
            data = update["my_chat_member"]
            if data["chat"]["type"] == "private":
                self.db.flag(data["chat"]["id"],"blocked",data["new_chat_member"]["status"] in ("left","kicked"))
            if data["chat"]["type"] == "channel":
                logging.info("Канал ID=%d, статус=%s", data["chat"]["id"], data["new_chat_member"]["status"])
            return
        cb = update.get("callback_query")
        msg = cb.get("message", {}) if cb else update.get("message", {})
        user = (cb or msg).get("from", {})
        uid = user.get("id")
        if not uid or user.get("is_bot") or msg.get("chat", {}).get("type") != "private" or uid != msg["chat"]["id"]:
            return
        async with self.lock(uid):
            tokens = (msg.get("text") or "").split(maxsplit=1)
            start = bool(not cb and tokens and tokens[0].split("@")[0].lower() == "/start")
            self.db.visit(uid, start, user, tokens[1] if start and len(tokens)==2 else "")
            if cb:
                await self.callback(uid, cb)
            else:
                await self.message(uid, msg)

    async def safe_process(self, update):
        try:
            await self.process(update)
        except TelegramError as exc:
            logging.warning("Не удалось обработать обновление Telegram, код %s", exc.code)
        except Exception as exc:
            logging.error("Ошибка обработки обновления %s", type(exc).__name__)

    async def poll(self):
        offset = 0
        while True:
            try:
                updates = await self.api.call("getUpdates", offset=offset, timeout=30, limit=40,
                                              allowed_updates=["message", "callback_query", "my_chat_member"])
                if updates:
                    await asyncio.gather(*(self.safe_process(u) for u in updates))
                    offset = updates[-1]["update_id"] + 1
            except TelegramError as exc:
                if exc.code == 409:
                    logging.error("Конфликт polling. Оставь один процесс с этим токеном.")
                elif exc.code == 401:
                    raise SystemExit("Проверь BOT_TOKEN.")
                else:
                    logging.warning("Ошибка polling %s, повторяю", exc.code)
                await asyncio.sleep(max(4, exc.retry))


async def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = Config()
    db = Store(cfg.db_path)
    async with ClientSession() as session:
        api = Telegram(session, cfg.token)
        me = await api.call("getMe")
        bot = Bot(cfg, db, api, me)
        # Как и в прежней версии, один long polling процесс на токен.
        await api.call("deleteWebhook", drop_pending_updates=False)
        commands = [dict(command=c, description=d) for c, d in (
            ("start", "Открыть ДВИЖ"), ("menu", "Все ссылки"), ("stop", "Отключить рассылку"),
            ("resume", "Включить рассылку"), ("help", "Помощь"), ("privacy", "Какие данные хранятся"))]
        with suppress(TelegramError):
            await api.call("setMyCommands", commands=commands)
            await api.call("setMyCommands", commands=[{"command": "admin", "description": "Управление"},
                {"command":"users","description":"База пользователей"},{"command":"stats","description":"Статистика"},
                {"command":"post","description":"Новая рассылка"}] + commands,
                           scope={"type": "chat", "chat_id": cfg.admin})
        runner = web.AppRunner(make_app(bot), access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
        logging.info("ДВИЖ запущен. Mini App %s", "включено" if cfg.app else "скрыто до настройки домена")
        for ch in cfg.channels:
            for issue in ch.issues():
                logging.warning(issue)
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with suppress(NotImplementedError):
                loop.add_signal_handler(sig, stop.set)
        tasks = [asyncio.create_task(t) for t in (bot.poll(), bot.mail.run(), stop.wait())]
        try:
            finished, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in finished:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await runner.cleanup()
            db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (ValueError, TelegramError) as error:
        raise SystemExit(str(error)) from None
