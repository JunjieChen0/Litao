import json
import sqlite3
import time
from typing import Optional

from .auth import hash_password
from .config import DB_PATH, get_runtime_flags

SEED_SELLERS = [
    ("sys", "sys@njust.edu.cn", "理淘小助手", "南京校区"),
    ("u001", "u001@njust.edu.cn", "张同学", "南京校区"),
    ("u002", "u002@njust.edu.cn", "李同学", "江阴校区"),
    ("u003", "u003@njust.edu.cn", "王同学", "南京校区"),
    ("u004", "u004@njust.edu.cn", "陈同学", "南京校区"),
    ("u005", "u005@njust.edu.cn", "周同学", "江阴校区"),
    ("u006", "u006@njust.edu.cn", "赵同学", "南京校区"),
    ("u007", "u007@njust.edu.cn", "孙同学", "南京校区"),
    ("u008", "u008@njust.edu.cn", "吴同学", "江阴校区"),
    ("u009", "u009@njust.edu.cn", "郑同学", "盱眙基地"),
    ("u010", "u010@njust.edu.cn", "钱同学", "南京校区"),
    ("u011", "u011@njust.edu.cn", "冯同学", "江阴校区"),
    ("u012", "u012@njust.edu.cn", "蒋同学", "南京校区"),
    ("u013", "u013@njust.edu.cn", "韩同学", "南京校区"),
]

SEED_ITEMS = [
    ("001", "高等数学 第七版 上下册 + 课后答案", 25, "教材", "九成新",
     "几乎没怎么翻过，笔记只在第一章写了几行。考研复习用完，留给下一届学弟妹，南京校区图书馆可面交。",
     ["assets/items/001-1.jpg", "assets/items/001-2.jpg"], "book", "u001", "毕业甩卖", "面交", "在售", "2026-11-11", 1762819200),
    ("002", "iPad Air 5 64G 深空灰 + 二代 pencil", 2280, "电子", "几乎全新",
     "大一买的，上课记笔记用，贴了膜一直带壳，屏幕无划痕。电池健康 97%，附原装充电头和保护壳，江阴校区当面验机。",
     ["assets/items/002-1.jpg", "assets/items/002-2.jpg", "assets/items/002-3.jpg"], "tablet", "u002", "", "可小刀", "在售", "2026-11-11", 1762819100),
    ("003", "小米台灯 1S 护眼暖光，宿舍神器", 59, "生活", "九成新",
     "断电后再没用过，暖光不刺眼，能调三档亮度。宿舍限电也能用，底座带 USB 口可以给手机充电。",
     ["assets/items/003-1.jpg", "assets/items/003-2.jpg"], "lamp", "u003", "", "面交", "在售", "2026-11-10", 1762732800),
    ("004", "宿舍收纳箱 3 个一起出，搬宿舍用不上了", 20, "家具", "八成新",
     "三个叠起来刚好塞进衣柜，盖子都在。毕业清宿舍，不单卖，南京校区六号楼自提。",
     ["assets/items/004-1.jpg", "assets/items/004-2.jpg"], "box", "u004", "打包价", "自提", "在售", "2026-11-10", 1762732700),
    ("005", "懒人沙发，可自提", 45, "家具", "八成新",
     "坐了半年，外套洗过一次没起球。体积有点大，只支持江阴校区自提，不寄快递。",
     ["assets/items/005-1.jpg"], "chair", "u005", "", "自提", "在售", "2026-11-09", 1762646400),
    ("006", "捷安特通勤单车，链条刚换，可小刀", 380, "运动", "七成新",
     "骑了两年，上月刚换链条和刹车皮，胎还好。校内代步够用，诚心要可以小刀，不接受大砍。",
     ["assets/items/006-1.jpg", "assets/items/006-2.jpg"], "bike", "u006", "", "可小刀", "在售", "2026-11-09", 1762646300),
    ("007", "线性代数 第六版", 18, "教材", "八成新",
     "课本加一本讲义，重点章节有荧光笔标注，介意的同学慎拍。期末复习够用。",
     ["assets/items/007-1.jpg"], "book", "u007", "", "面交", "在售", "2026-11-08", 1762560000),
    ("008", "索尼 WH-1000XM4 头戴降噪耳机", 890, "电子", "九成新",
     "降噪很强，图书馆自习神器。耳罩有点使用痕迹，功能一切正常，原装收纳盒和线都在。",
     ["assets/items/008-1.jpg", "assets/items/008-2.jpg"], "tablet", "u008", "", "可邮寄", "在售", "2026-11-08", 1762559900),
    ("009", "陶瓷马克杯 2 个，星巴克城市系列", 30, "生活", "九成新",
     "收藏的杯子，没泡过咖啡只摆着。搬回校本部带不走，两个一起出，盱眙基地可面交或校内邮寄。",
     ["assets/items/009-1.jpg"], "cup", "u009", "", "可邮寄", "在售", "2026-11-07", 1762473600),
    ("010", "优衣库牛仔外套 M 码，穿过两次", 75, "服饰", "几乎全新",
     "买大了，M 码偏宽松，水洗过一次没变形。适合春秋，南京校区可当面看货。",
     ["assets/items/010-1.jpg", "assets/items/010-2.jpg"], "shirt", "u010", "", "面交", "在售", "2026-11-07", 1762473500),
    ("011", "斯伯丁篮球", 55, "运动", "八成新",
     "打了半学期，气密性没问题，表皮有点磨。体育课和约球都够用，附带打气筒。",
     ["assets/items/011-1.jpg"], "ball", "u011", "", "面交", "在售", "2026-11-06", 1762387200),
    ("012", "百乐钢笔 + 一盒墨囊，考研刷题用", 28, "文具", "九成新",
     "写起来很顺，出墨稳定，附半盒墨囊。买来练字没坚持，转给需要的同学。",
     ["assets/items/012-1.jpg"], "pen", "u012", "", "可邮寄", "在售", "2026-11-06", 1762387100),
    ("013", "宿舍床帘 3 片 + 支撑杆，遮光款", 35, "家具", "九成新",
     "遮光效果不错，杆子可拆卸。搬宿舍换了新的，这套洗干净了，南京校区自提。",
     ["assets/items/013-1.jpg"], "bed", "u013", "", "自提", "在售", "2026-11-05", 1762300800),
]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, col_name: str, col_def: str) -> None:
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col_name not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                name TEXT NOT NULL,
                campus TEXT NOT NULL DEFAULT '南京校区',
                notify INTEGER NOT NULL DEFAULT 1,
                avatar_url TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                edu_email TEXT UNIQUE,
                edu_verified INTEGER NOT NULL DEFAULT 0,
                edu_verified_at INTEGER,
                is_seed INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS email_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purpose TEXT NOT NULL,
                email TEXT NOT NULL,
                user_id TEXT,
                code_hash TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                used INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_email_codes_lookup ON email_codes (email, purpose, id);

            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                price REAL NOT NULL,
                category TEXT NOT NULL,
                condition TEXT NOT NULL,
                description TEXT NOT NULL,
                images_json TEXT NOT NULL,
                ph TEXT NOT NULL,
                seller_id TEXT NOT NULL REFERENCES users(id),
                badge TEXT NOT NULL DEFAULT '',
                trade TEXT NOT NULL DEFAULT '面交',
                status TEXT NOT NULL DEFAULT '在售',
                views INTEGER NOT NULL DEFAULT 0,
                create_time TEXT NOT NULL,
                created_ts INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS favorites (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                created_at INTEGER NOT NULL,
                PRIMARY KEY (user_id, item_id)
            );

            CREATE TABLE IF NOT EXISTS threads (
                id TEXT PRIMARY KEY,
                item_id TEXT,
                buyer_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                seller_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                is_system INTEGER NOT NULL DEFAULT 0,
                last_text TEXT NOT NULL DEFAULT '',
                last_time TEXT NOT NULL DEFAULT '刚刚',
                unread_buyer INTEGER NOT NULL DEFAULT 0,
                unread_seller INTEGER NOT NULL DEFAULT 0,
                updated_ts INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS thread_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                thread_id TEXT NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
                sender_id TEXT NOT NULL,
                text TEXT NOT NULL,
                image_url TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                buyer_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                seller_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                price REAL NOT NULL,
                campus TEXT NOT NULL,
                meetup_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '待面交',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                reviewer_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                reviewee_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                comment TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                UNIQUE(order_id, reviewer_id)
            );
            CREATE INDEX IF NOT EXISTS idx_reviews_reviewee ON reviews (reviewee_id, created_at);

            CREATE TABLE IF NOT EXISTS item_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                text TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_item_comments_item ON item_comments (item_id, id);

            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                reporter_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '待处理',
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS blocks (
                blocker_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                blocked_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at INTEGER NOT NULL,
                PRIMARY KEY (blocker_id, blocked_id)
            );
            """
        )
        _ensure_column(conn, "users", "avatar_url", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "bio", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "token_version", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "users", "is_admin", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "is_banned", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "ban_reason", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "deleted_at", "INTEGER")
        _ensure_column(conn, "items", "views", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "items", "admin_takedown", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "thread_messages", "image_url", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "reports", "handled_by", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "reports", "handled_note", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "reports", "handled_at", "INTEGER")
        seed_db(conn)
        conn.commit()
    finally:
        conn.close()


def seed_db(conn: sqlite3.Connection) -> None:
    now = int(time.time())
    seed_pw = hash_password("njust-seed-disabled")
    sys_uid, sys_email, sys_name, sys_campus = SEED_SELLERS[0]
    conn.execute(
        """
        INSERT OR IGNORE INTO users
        (id, email, password_hash, name, campus, notify, edu_email, edu_verified, edu_verified_at, is_seed, created_at)
        VALUES (?, ?, ?, ?, ?, 1, ?, 1, ?, 1, ?)
        """,
        (sys_uid, sys_email, seed_pw, sys_name, sys_campus, sys_email, now, now),
    )

    if not get_runtime_flags()["seed_demo_items"]:
        return

    for uid, email, name, campus in SEED_SELLERS[1:]:
        conn.execute(
            """
            INSERT OR IGNORE INTO users
            (id, email, password_hash, name, campus, notify, edu_email, edu_verified, edu_verified_at, is_seed, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, 1, ?, 1, ?)
            """,
            (uid, email, seed_pw, name, campus, email, now, now),
        )

    for (
        iid, title, price, category, condition, description,
        images, ph, seller_id, badge, trade, status, create_time, created_ts
    ) in SEED_ITEMS:
        conn.execute(
            """
            INSERT OR IGNORE INTO items
            (id, title, price, category, condition, description, images_json, ph, seller_id, badge, trade, status, create_time, created_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (iid, title, price, category, condition, description, json.dumps(images, ensure_ascii=False),
             ph, seller_id, badge, trade, status, create_time, created_ts),
        )


def reset_seed_items(conn: sqlite3.Connection) -> None:
    seed_db(conn)
    for row in SEED_ITEMS:
        iid, status = row[0], row[11]
        conn.execute("UPDATE items SET status = ? WHERE id = ? AND status != '已删除'", (status, iid))
    conn.commit()


def create_welcome_thread(conn: sqlite3.Connection, user_id: str) -> None:
    now = int(time.time())
    tid = f"sys_{user_id}"
    existing = conn.execute("SELECT id FROM threads WHERE id = ?", (tid,)).fetchone()
    if existing:
        return
    welcome = "欢迎来到南理工理淘（Litao）！使用普通邮箱注册后，请前往「我的 → 教育邮箱认证」绑定 @njust.edu.cn 邮箱以解锁发布与交易功能。"
    conn.execute(
        """
        INSERT INTO threads (id, item_id, buyer_id, seller_id, is_system, last_text, last_time, unread_buyer, unread_seller, updated_ts)
        VALUES (?, '', ?, 'sys', 1, ?, '刚刚', 1, 0, ?)
        """,
        (tid, user_id, welcome, now),
    )
    conn.execute(
        "INSERT INTO thread_messages (thread_id, sender_id, text, created_at) VALUES (?, 'sys', ?, ?)",
        (tid, welcome, now),
    )
    conn.commit()
