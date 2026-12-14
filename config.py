"""Единая конфигурация для Telegram и Mini App."""
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit


def url(value):
    """Только обычные HTTPS-адреса. Короткие записи Telegram разворачиваются."""
    if not isinstance(value, str):
        return ""
    s = value.strip()
    if not s or len(s) > 1024 or any(ord(c) < 33 or c.isspace() or c in '\\<>"\'' for c in s):
        return ""
    if s.startswith("@"):
        if not re.fullmatch(r"@[A-Za-z0-9_]{1,32}", s):
            return ""
        s = "https://t.me/" + s[1:]
    if s.startswith(("t.me/", "telegram.me/")):
        s = "https://" + s
    try:
        p = urlsplit(s)
        host = p.hostname or ""
        if (p.scheme != "https" or "." not in host or p.username is not None
                or p.port == 0 or "%" in host or ".." in host
                or not re.fullmatch(r"[\w.-]+", host)):
            return ""
        host.encode("idna")
        s.encode("utf-8")
    except (ValueError, UnicodeError):
        return ""
    return s


@dataclass(frozen=True)
class Channel:
    n: int
    identifier: str
    invitation: str

    @property
    def title(self):
        return ("Основной канал", "Резервный канал")[self.n - 1]

    @property
    def chat_id(self):
        if re.fullmatch(r"-100\d{1,15}", self.identifier, re.ASCII):
            return int(self.identifier)
        if re.fullmatch(r"@[A-Za-z0-9_]{1,32}", self.identifier):
            return self.identifier
        return None

    @property
    def link(self):
        s = url(self.invitation)
        p = urlsplit(s)
        if p.netloc.lower() in ("t.me", "telegram.me") and re.fullmatch(
                r"/(?:\+[\w-]+|joinchat/[\w-]+|[a-zA-Z0-9_]{1,32})/?", p.path, re.ASCII):
            return s
        return ""

    def issues(self):
        errors = []
        if not self.chat_id:
            errors.append(f"CHANNEL_{self.n}_ID — нужен ID −100… или @username.")
        if not self.link:
            errors.append(f"CHANNEL_{self.n}_URL — нужна ссылка на канал.")
        return errors


# Имя переменной сохраняет совместимость с прежним сервисом Railway.
BUTTONS = [
    ("chat", "Чат", "CHAT_URL", "chat", False),
    ("operator", "Оператор", "OPERATOR_URL", "support", False),
    ("work", "Работа", "WORK_URL", "case", False),
    ("price", "Прайс", "PRICE_URL", "list", False),
    ("auto", "Бот автопродаж", "AUTOSELL_URL", "bot", False),
    ("extra", "Ещё", "EXTRA_URL", "link", False),
    ("backchat", "Резервный чат", "RESERVE_CHAT_URL", "chat", True),
]


class Config:
    def __init__(self, env=None):
        env = os.environ if env is None else env

        def get(name, default=""):
            return env.get(name, default).strip()

        self.token = get("BOT_TOKEN")
        admin = get("ADMIN_ID")
        if not re.fullmatch(r"[0-9]+:[\w-]+", self.token, re.ASCII) or not re.fullmatch(r"[1-9]\d{0,16}", admin, re.ASCII):
            raise ValueError("Проверь BOT_TOKEN и числовой ADMIN_ID в Variables.")
        self.admin = int(admin)
        self.db_path = get("DB_PATH") or "/data/bot.db"
        self.port = int(get("PORT") or "8080")
        domain = get("RAILWAY_PUBLIC_DOMAIN")
        public = get("WEBAPP_URL") or ("https://" + domain if domain else "")
        self.app = "" if public.lower() == "off" else url(public).rstrip("/")
        if self.app and urlsplit(self.app).path:
            raise ValueError("WEBAPP_URL должен быть корневым HTTPS-адресом сервиса.")
        self.channels = tuple(Channel(n, get(f"CHANNEL_{n}_ID"), get(f"CHANNEL_{n}_URL")) for n in (1, 2))
        self.buttons = {k: dict(key=k, title=t, url=url(get(field)), icon=icon, reserve=r,
                                active=bool(url(get(field))), field=field)
                        for k, t, field, icon, r in BUTTONS}

    def catalog(self, db, admin=False):
        items = [dict(key=k, title=c.title, icon="plane", url=c.link, reserve=i == 1,
                      active=bool(c.link), fixed=True) for i, (k, c) in enumerate(
                          zip(("channel", "backup"), self.channels))]
        overrides = db.overrides()
        for key, base in self.buttons.items():
            items.append({**base, **overrides.get(key, {}), "changed": key in overrides})
        items.extend(v for k, v in overrides.items() if k.startswith("new_"))
        if admin:
            return items
        return [{k: v for k, v in x.items() if k in ("key", "title", "icon", "url", "reserve")}
                for x in items if x["active"] and url(x["url"])]
