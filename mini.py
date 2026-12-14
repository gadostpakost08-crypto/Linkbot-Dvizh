"""HTTP-интерфейс Mini App. Файлы статики никогда не содержат настройки бота."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from aiohttp import web

from gateway import ROOT, TelegramError
from audience import SEGMENTS


def verify_init(raw, token, now=None):
    if not isinstance(raw, str) or not raw or len(raw) > 8192:
        return None
    try:
        pairs = parse_qsl(raw, strict_parsing=True, keep_blank_values=True, max_num_fields=40)
        data = dict(pairs)
        if len(data) != len(pairs):
            return None
        received = data.pop("hash")
        check = "\n".join(f"{key}={data[key]}" for key in sorted(data))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received):
            return None
        age = (time.time() if now is None else now) - int(data["auth_date"])
        if age < -30 or age > 3600:
            return None
        user = json.loads(data["user"])
        uid = user["id"]
        if type(uid) is not int or not (0 < uid < 2**53) or user.get("is_bot"):
            return None
        return user
    except (ValueError, KeyError, TypeError, UnicodeError, RecursionError):
        return None


def error(text, status):
    return web.json_response({"error": text}, status=status)


def make_app(bot):
    cfg, db = bot.cfg, bot.db
    attempts = {}

    @web.middleware
    async def headers(request, handler):
        r = await handler(request)
        r.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                          "Content-Security-Policy": "default-src 'self'; script-src 'self' https://telegram.org; "
                          "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                          "object-src 'none'; base-uri 'none'; form-action 'none'"})
        if request.path in ("/api", "/"):
            r.headers["Cache-Control"] = "private, no-store"
        return r

    app = web.Application(client_max_size=24576, middlewares=[headers])

    async def endpoint(request):
        if request.content_type != "application/json":
            return error("Нужен JSON.", 415)
        try:
            body = await request.json()
        except (ValueError, RecursionError, UnicodeError):
            return error("Неверный запрос.", 400)
        user = verify_init(body.get("init") if isinstance(body, dict) else None, cfg.token)
        if not user:
            return error("Открой приложение заново через меню бота.", 401)
        uid = user["id"]
        now = time.monotonic()
        tick, total = attempts.get(uid, (now, 0))
        attempts[uid] = (now, 1) if now - tick > 10 else (tick, total + 1)
        if len(attempts) > 3000:
            for k, item in list(attempts.items()):
                if now - item[0] > 15:
                    attempts.pop(k, None)
        if attempts[uid][1] > 30:
            return error("Слишком много действий. Подожди несколько секунд.", 429)
        action = body.get("action")
        key = body.get("key", "")
        if not isinstance(action, str) or not isinstance(key, str):
            return error("Неверный запрос.", 400)
        if action in ("admin", "diagnose", "change", "reset", "draft", "people", "profile", "export", "halt"):
            if uid != cfg.admin:
                return error("Только для владельца.", 403)
            group, search = body.get("group","all"), body.get("search","")
            try:
                if action == "people":
                    return web.json_response(db.people(group,search,body.get("page",0)))
                if action == "profile":
                    who=body.get("uid")
                    if type(who) is not int or not 0 < who < 2**53:
                        return error("Неверный ID.",400)
                    return web.json_response(db.profile(who))
                if action == "export":
                    if body.get("confirm") is not True:
                        return error("Подтверди экспорт.",400)
                    await bot.export(uid,group,search)
                    return web.json_response({"ok":True})
                if action == "halt":
                    job=body.get("job")
                    if type(job) is not int or not 0<job<2**53 or body.get("confirm") is not True:
                        return error("Подтверди остановку.",400)
                    db.cancel_job(job)
            except ValueError as exc:
                return error(str(exc),400)
            except TelegramError:
                return error("Не удалось передать файл. Проверь чат с ботом.",502)
            if action == "diagnose":
                return web.json_response({"channels": await bot.access.diagnostics()})
            if action in ("change", "reset"):
                try:
                    db.change(cfg, key, body.get("title"), body.get("url"),
                              body.get("active") is True, body.get("reserve") is True, action == "reset")
                except ValueError as exc:
                    return error(str(exc), 400)
            if action == "draft":
                segment=body.get("segment","all")
                if not isinstance(segment,str) or segment not in SEGMENTS:
                    return error("Выбери аудиторию.",400)
                text = body.get("text")
                if not isinstance(text, str) or not text.strip() or len(text.encode("utf-16-le", "replace")) > 7000:
                    return error("Пришли текст до 3500 символов.", 400)
                try:
                    async with bot.lock(uid):
                        preview = await bot.api.call("sendMessage", chat_id=uid, text=text.strip())
                        await bot.confirm(uid, preview["message_id"], segment)
                except TelegramError:
                    return error("Не удалось создать черновик. Открой /post в чате.", 502)
            return web.json_response({"stats": db.stats(), "buttons": cfg.catalog(db, True),
                "history":db.history(), "segments":[dict(key=k,title=v,count=db.recipients(k)) for k,v in SEGMENTS.items()]})
        if action not in ("open", "heart", "click", "notify"):
            return error("Неизвестное действие.", 400)
        record = db.user(uid)
        if not record or not record["captcha"]:
            return error("Сначала пройди проверку в чате через /start.", 403)
        if action == "notify":
            db.flag(uid, "optout", body.get("enabled") is not True)
            return web.json_response({"muted": bool(db.user(uid)["optout"])})
        items = cfg.catalog(db)
        if action == "open":
            states = await bot.access.check(uid)
            db.checked(uid,states)
            if states != ["ok", "ok"]:
                return web.json_response({"locked": True, "channels": [
                    {"state": s, "title": c.title, "url": c.link} for c, s in zip(cfg.channels, states)
                ]})
            db.visit(uid, user=user, event="apps")
            db.opened(uid)
            return web.json_response({"name": str(user.get("first_name") or "Гость")[:32],
                                      "admin": uid == cfg.admin, "items": items, "bot": bot.username,
                                      "favorites": db.favorites(uid), "muted": bool(record["optout"])})
        if not record["unlocked"] or not any(x["key"] == key for x in items):
            return error("Обнови меню.", 403)
        if action == "heart":
            return web.json_response({"favorites": db.heart(uid, key, body.get("enabled") is True)})
        db.visit(uid, user=user, event="click_" + key)
        return web.json_response({"ok": True})

    async def health(_):
        return web.json_response({"ok": True})

    async def public(request):
        name = request.path.lstrip("/") or "index.html"
        path = ROOT / "banner.jpg" if name == "banner.jpg" else ROOT / "web" / name
        return web.FileResponse(path)

    app.router.add_get("/health", health)
    app.router.add_post("/api", endpoint)
    for path in ("/", "/banner.jpg", "/icons.webp", "/app.js", "/style.css",
                 "/400Regular.woff", "/700Bold.woff", "/OFL.txt"):
        app.router.add_get(path, public)
    return app
