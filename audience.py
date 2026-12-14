"""Профили Telegram, активность по дням, выборки и экспорт только для владельца."""
import csv
import io
import re
import time
from datetime import datetime, timedelta, timezone

KZ = timezone(timedelta(hours=5))
DAY = 86400
SEGMENTS = {"all":"Все подписчики", "week":"Активны 7 дней", "new":"Новые за 7 дней",
            "opened":"Открывали меню", "waiting":"Без входа", "quiet":"Неактивны 30 дней"}


def day(offset=0):
    return (datetime.now(KZ).date() - timedelta(days=offset)).isoformat()


def stamp(t):
    return datetime.fromtimestamp(t, KZ).strftime("%d.%m.%Y %H:%M") if t else "—"


def clean(s, length=80):
    return " ".join(str(s or "").split())[:length]


def csv_safe(v):
    if not isinstance(v, str):
        return v
    v = clean(v, 180)
    return "'" + v if v.startswith(("=", "+", "-", "@", "\t", "\r")) else v


def filters(group, delivery=False):
    now = int(time.time())
    criteria = {
        "all":"1", "day":f"last_seen>={now-DAY}", "week":f"last_seen>={now-7*DAY}",
        "month":f"last_seen>={now-30*DAY}", "new":f"first_seen>={now-7*DAY}",
        "quiet":f"last_seen<{now-30*DAY}", "opened":"unlocked=1", "waiting":"unlocked=0",
        "muted":"optout=1", "blocked":"blocked=1", "premium":"premium=1", "ready":"optout=0 AND blocked=0",
        "both":"ch1='ok' AND ch2='ok'"
    }
    if not isinstance(group, str) or group not in (SEGMENTS if delivery else criteria):
        raise ValueError("Неизвестная группа.")
    return ("optout=0 AND blocked=0 AND " if delivery else "") + criteria[group]


class Audience:
    def setup_profiles(self):
        tables = {
            "users": {
                "username":"TEXT", "first_name":"TEXT", "last_name":"TEXT", "language":"TEXT",
                "premium":"INTEGER", "first_seen":"INTEGER", "source":"TEXT", "search_name":"TEXT",
                "ch1":"TEXT", "ch2":"TEXT", "checked_at":"INTEGER",
                "blocked":"INTEGER NOT NULL DEFAULT 0", "apps":"INTEGER NOT NULL DEFAULT 0",
                "clicks":"INTEGER NOT NULL DEFAULT 0", "menus":"INTEGER NOT NULL DEFAULT 0"
            },
            "broadcasts": {"segment":"TEXT DEFAULT 'all'", "created":"INTEGER", "stopped":"INTEGER DEFAULT 0"}
        }
        with self.db:
            for table, fields in tables.items():
                existing = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
                for name, kind in fields.items():
                    if name not in existing:
                        self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        self.db.executescript("""
            CREATE INDEX IF NOT EXISTS recent_users ON users(last_seen DESC,id DESC);
            CREATE INDEX IF NOT EXISTS first_contact ON users(first_seen);
            CREATE INDEX IF NOT EXISTS user_delivery ON deliveries(recipient,status);
            CREATE TABLE IF NOT EXISTS active_days(
                dt TEXT NOT NULL, uid INTEGER NOT NULL, PRIMARY KEY(dt,uid)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS by_person ON active_days(uid,dt);
            CREATE TABLE IF NOT EXISTS link_counts(
                uid INTEGER NOT NULL, key TEXT NOT NULL, hits INTEGER NOT NULL, PRIMARY KEY(uid,key)
            ) WITHOUT ROWID;
        """)

    def visit(self, uid, start=False, user=None, source="", event=""):
        now = int(time.time())
        source = source if re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", source) else ""
        with self.db:
            added = self.db.execute("INSERT OR IGNORE INTO users (id,last_seen,first_seen,source) VALUES(?,?,?,?)",
                                    (uid, now, now, source or "Без метки"))
            if added.rowcount:
                self._count("new")
            if user:
                username, first, last, language = [clean(user.get(k)) for k in (
                    "username", "first_name", "last_name", "language_code")]
                search = " ".join([first, last, username]).casefold()
                self.db.execute("""UPDATE users SET username=?,first_name=?,last_name=?,language=?,
                                   premium=?,search_name=? WHERE id=?""",
                                (username,first,last,language,int(bool(user.get("is_premium"))),search,uid))
            if start:
                self._count("starts")
            self.db.execute("UPDATE users SET starts=starts+?,last_seen=?,blocked=0 WHERE id=?", (int(start),now,uid))
            self.db.execute("INSERT OR IGNORE INTO active_days VALUES(?,?)",(day(),uid))
            if event == "apps" or event.startswith("click_"):
                self._count(event)
                if event == "apps":
                    self.db.execute("UPDATE users SET apps=apps+1 WHERE id=?", (uid,))
                else:
                    self.db.execute("UPDATE users SET clicks=clicks+1 WHERE id=?", (uid,))
                    self.db.execute("""INSERT INTO link_counts VALUES (?,?,1)
                        ON CONFLICT(uid,key) DO UPDATE SET hits=hits+1""",(uid,event[6:]))

    def checked(self, uid, states):
        with self.db:
            self.db.execute("UPDATE users SET ch1=?,ch2=?,checked_at=? WHERE id=?", (*states,int(time.time()),uid))

    def opened(self, uid, menu=False):
        with self.db:
            self.db.execute("UPDATE users SET unlocked=1,menus=menus+? WHERE id=?",(int(menu),uid))

    def _query(self, group, search):
        where = filters(group)
        if not isinstance(search,str):
            raise ValueError("Неверный поиск.")
        q = clean(search, 80).removeprefix("@").casefold()
        if not q:
            return where, ()
        if q.isascii() and q.isdigit() and len(q) < 19:
            return where + " AND id=?", (int(q),)
        return where + " AND instr(search_name,?)>0", (q,)

    def people(self, group="all", search="", page=0, size=8):
        if type(page) is not int or page < 0:
            raise ValueError("Неверный номер страницы.")
        where, values = self._query(group, search)
        total = self.one("SELECT count(*) FROM users WHERE "+where, *values)[0]
        pages = max(1,(total + size - 1)//size)
        page = min(page, pages - 1)
        rows = self.db.execute("""SELECT id,username,first_name,last_name,first_seen,last_seen,premium,
            starts,unlocked,blocked,optout FROM users WHERE """+where+
            " ORDER BY last_seen DESC,id DESC LIMIT ? OFFSET ?", (*values,size,page*size))
        return dict(total=total, page=page, pages=pages, rows=[dict(x) for x in rows])

    def profile(self, uid):
        row = self.user(uid)
        if not row:
            raise ValueError("Пользователь не найден.")
        p = dict(row)
        p.pop("search_name",None)
        p["days"] = self.one("SELECT COUNT(*) FROM active_days WHERE uid=?",uid)[0]
        p["links"] = dict(self.db.execute("SELECT key,hits FROM link_counts WHERE uid=? ORDER BY hits DESC",(uid,)))
        p["delivery"] = dict(self.db.execute("SELECT status,count(*) FROM deliveries WHERE recipient=? GROUP BY status",(uid,)))
        p["favorites"] = len(self.favorites(uid))
        return p

    def export_csv(self, group="all", search=""):
        where, values = self._query(group, search)
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(["Telegram ID","Username","Имя","Фамилия","Язык","Premium","Первый визит UTC+5",
            "Последний визит UTC+5","Источник","Запуски","Капча","Меню открыто","Показы меню",
            "Открытия Mini App","Нажатия","Основной канал","Резервный канал","Проверка UTC+5",
            "Рассылка выключена","Бот заблокирован"])
        label = {"ok":"Да","missing":"Нет","error":"Ошибка"}
        n=0
        for r in self.db.execute("SELECT * FROM users WHERE "+where+" ORDER BY last_seen DESC,id DESC",values):
            writer.writerow(map(csv_safe,[r["id"],r["username"],r["first_name"],r["last_name"],r["language"],
                r["premium"],stamp(r["first_seen"]),stamp(r["last_seen"]),r["source"],r["starts"],r["captcha"],
                r["unlocked"],r["menus"],r["apps"],r["clicks"],label.get(r["ch1"],"—"),label.get(r["ch2"],"—"),
                stamp(r["checked_at"]),r["optout"],r["blocked"]]))
            n+=1
            if stream.tell()>11000000:
                raise ValueError("Большая выборка. Сузь фильтр экспорта.")
        return stream.getvalue().encode("utf-8-sig"), n

    def recipients(self, segment):
        return self.one("SELECT COUNT(*) FROM users WHERE " + filters(segment,True))[0]

    def history(self, limit=10):
        return [{**dict(row),**self.summary(row["id"])} for row in self.db.execute(
            "SELECT id,segment,created,finished,stopped FROM broadcasts ORDER BY id DESC LIMIT ?",(limit,))]

    def stats(self):
        now = int(time.time())
        previous = now - DAY
        week = now - 7*DAY
        month = now - 30*DAY
        data = dict(self.one("""SELECT COUNT(*) users, SUM(starts) starts, SUM(captcha) verified,
            SUM(unlocked) opened, SUM(last_seen>=?1) active, SUM(last_seen>=?2) active7,
            SUM(last_seen>=?3) active30, SUM(first_seen>=?1) new24, SUM(first_seen>=?2) new7,
            SUM(first_seen>=?3) new30, SUM(last_seen>=?2 AND first_seen<?2) returning7,
            SUM(optout=0 AND blocked=0) audience,SUM(optout) muted,SUM(blocked) blocked,SUM(premium) premium,
            SUM(ch1='ok' AND ch2='ok') both, SUM(ch1='ok') channel1, SUM(ch2='ok') channel2,
            SUM(ch1='error' OR ch2='error') errors, SUM(checked_at IS NOT NULL) checked,
            SUM(first_seen IS NULL) legacy, SUM(apps) apps, SUM(clicks) clicks,
            SUM(apps>0) app_users, SUM(clicks>0) click_users FROM users""", previous,week,month))
        s={k:v or 0 for k,v in data.items()}
        for name, column in (("sources","source"),("languages","language")):
            s[name]=[dict(r) for r in self.db.execute(f"""SELECT {column} AS title,count(*) AS users,
                SUM(unlocked) AS opened FROM users WHERE {column} IS NOT NULL AND {column}<>''
                GROUP BY {column} ORDER BY users DESC,title LIMIT 10""")]
        days = {day(i): dict(day=day(i), starts=0, new=0, clicks=0, apps=0, unique=0) for i in reversed(range(30))}
        for dt, n in self.db.execute("SELECT dt,COUNT(*) FROM active_days WHERE dt>=? GROUP BY dt",(day(29),)):
            if dt in days:
                days[dt]["unique"]=n
        links, links30 = {}, {}
        for dt, name, hits in self.db.execute("SELECT * FROM daily WHERE dt>=?", (day(29),)):
            if dt not in days:
                continue
            if name.startswith("click_"):
                days[dt]["clicks"] += hits
                links30[name[6:]] = links30.get(name[6:],0)+hits
                if dt>=day(6):
                    links[name[6:]]=links.get(name[6:],0)+hits
            else:
                days[dt][name] = hits
        month_days=list(days.values())
        s.update(week=month_days[-7:], month=month_days, links=links, links30=links30)
        recent = self.one("SELECT id FROM broadcasts ORDER BY id DESC LIMIT 1")
        s["job"] = self.summary(recent[0]) if recent else None
        return s
