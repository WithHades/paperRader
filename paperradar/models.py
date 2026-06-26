"""PaperRadar database models"""
import sqlite3
import os
import json
from datetime import datetime
from typing import Optional

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "papers.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    display_name TEXT,
    is_admin INTEGER DEFAULT 0,
    is_disabled INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    config_key TEXT NOT NULL,
    config_value TEXT,
    UNIQUE(user_id, config_key),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS papers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    arxiv_id TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    authors TEXT,
    abstract TEXT,
    summary_zh TEXT,
    summary_en TEXT,
    key_contributions TEXT,
    relevance_score INTEGER DEFAULT 0,
    tags TEXT,
    source TEXT DEFAULT 'arxiv',
    published_date TEXT,
    updated_date TEXT,
    fetched_at TEXT NOT NULL,
    url TEXT,
    pdf_url TEXT,
    citation_count INTEGER DEFAULT 0,
    read_status TEXT DEFAULT 'unread',
    notes TEXT,
    deep_read_html TEXT,
    deep_read_generated_at TEXT,
    uploaded_by INTEGER,
    fetched_by INTEGER,
    FOREIGN KEY (uploaded_by) REFERENCES users(id),
    FOREIGN KEY (fetched_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS user_paper_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    arxiv_id TEXT NOT NULL,
    read_status TEXT DEFAULT 'unread',
    notes TEXT,
    UNIQUE(user_id, arxiv_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (arxiv_id) REFERENCES papers(arxiv_id)
);

CREATE TABLE IF NOT EXISTS chat_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    arxiv_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (arxiv_id) REFERENCES papers(arxiv_id)
);

CREATE INDEX IF NOT EXISTS idx_arxiv_id ON papers(arxiv_id);
CREATE INDEX IF NOT EXISTS idx_published ON papers(published_date);
CREATE INDEX IF NOT EXISTS idx_relevance ON papers(relevance_score);
CREATE INDEX IF NOT EXISTS idx_fetched ON papers(fetched_at);
CREATE INDEX IF NOT EXISTS idx_chat_arxiv ON chat_history(arxiv_id);
CREATE INDEX IF NOT EXISTS idx_user_config ON user_config(user_id, config_key);
CREATE INDEX IF NOT EXISTS idx_user_paper ON user_paper_state(user_id, arxiv_id);
"""

MIGRATIONS = [
    "ALTER TABLE papers ADD COLUMN deep_read_html TEXT",
    "ALTER TABLE papers ADD COLUMN deep_read_generated_at TEXT",
    "ALTER TABLE papers ADD COLUMN uploaded_by INTEGER",
    "ALTER TABLE papers ADD COLUMN fetched_by INTEGER",
    "ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN is_disabled INTEGER DEFAULT 0",
    "ALTER TABLE chat_history ADD COLUMN user_id INTEGER",
]


def get_db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript(SCHEMA)
    for sql in MIGRATIONS:
        try:
            conn.execute(sql)
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()


# ============ Users ============

def create_user(username: str, password_hash: str, display_name: str = "") -> int:
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash, display_name, created_at) VALUES (?,?,?,?)",
            (username, password_hash, display_name or username, datetime.now().isoformat()),
        )
        conn.commit()
        user_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        return user_id
    finally:
        conn.close()


def get_user_by_username(username: str) -> Optional[dict]:
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[dict]:
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_users() -> list[dict]:
    conn = get_db()
    rows = conn.execute("SELECT id, username, display_name, is_admin, is_disabled, created_at FROM users ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def set_user_disabled(user_id: int, disabled: bool):
    conn = get_db()
    conn.execute("UPDATE users SET is_disabled=? WHERE id=?", (1 if disabled else 0, user_id))
    conn.commit()
    conn.close()


def set_user_password(user_id: int, password_hash: str):
    conn = get_db()
    conn.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, user_id))
    conn.commit()
    conn.close()


def delete_user(user_id: int):
    conn = get_db()
    # Clean up related data first
    conn.execute("DELETE FROM chat_history WHERE user_id=?", (user_id,))
    conn.execute("DELETE FROM user_paper_state WHERE user_id=?", (user_id,))
    conn.execute("DELETE FROM user_config WHERE user_id=?", (user_id,))
    # Remove foreign key references in papers table
    conn.execute("UPDATE papers SET fetched_by=NULL WHERE fetched_by=?", (user_id,))
    conn.execute("UPDATE papers SET uploaded_by=NULL WHERE uploaded_by=?", (user_id,))
    conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    conn.close()


# ============ User Configuration ============

def get_user_config(user_id: int, key: str, default=None):
    conn = get_db()
    row = conn.execute(
        "SELECT config_value FROM user_config WHERE user_id=? AND config_key=?",
        (user_id, key),
    ).fetchone()
    conn.close()
    if row and row["config_value"] is not None:
        try:
            return json.loads(row["config_value"])
        except:
            return row["config_value"]
    return default


def set_user_config(user_id: int, key: str, value):
    conn = get_db()
    if isinstance(value, (dict, list)):
        value_str = json.dumps(value, ensure_ascii=False)
    elif value is None:
        value_str = None
    else:
        value_str = str(value)
    conn.execute(
        """INSERT INTO user_config (user_id, config_key, config_value)
           VALUES (?,?,?)
           ON CONFLICT(user_id, config_key) DO UPDATE SET config_value=excluded.config_value""",
        (user_id, key, value_str),
    )
    conn.commit()
    conn.close()


def get_all_user_config(user_id: int) -> dict:
    conn = get_db()
    rows = conn.execute(
        "SELECT config_key, config_value FROM user_config WHERE user_id=?",
        (user_id,),
    ).fetchall()
    conn.close()
    result = {}
    for row in rows:
        try:
            result[row["config_key"]] = json.loads(row["config_value"])
        except:
            result[row["config_key"]] = row["config_value"]
    return result


def set_user_configs(user_id: int, configs: dict):
    """Batch set user configuration"""
    conn = get_db()
    for key, value in configs.items():
        if isinstance(value, (dict, list)):
            value_str = json.dumps(value, ensure_ascii=False)
        elif value is None:
            value_str = None
        else:
            value_str = str(value)
        conn.execute(
            """INSERT INTO user_config (user_id, config_key, config_value)
               VALUES (?,?,?)
               ON CONFLICT(user_id, config_key) DO UPDATE SET config_value=excluded.config_value""",
            (user_id, key, value_str),
        )
    conn.commit()
    conn.close()


# ============ Papers ============

def upsert_paper(paper: dict, user_id: Optional[int] = None) -> bool:
    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT id, fetched_by FROM papers WHERE arxiv_id = ?",
            (paper["arxiv_id"],),
        ).fetchone()

        if existing:
            # Already exists: update content, set ownership if none
            updates = """UPDATE papers SET
                    title=?, authors=?, abstract=?, summary_zh=?, summary_en=?,
                    key_contributions=?, relevance_score=?, tags=?,
                    citation_count=?, updated_date=?"""
            params = [
                paper.get("title"), paper.get("authors"), paper.get("abstract"),
                paper.get("summary_zh"), paper.get("summary_en"),
                paper.get("key_contributions"), paper.get("relevance_score", 0),
                paper.get("tags"), paper.get("citation_count", 0),
                datetime.now().isoformat(),
            ]
            if existing["fetched_by"] is None and user_id is not None:
                updates += ", fetched_by=?"
                params.append(user_id)
            updates += " WHERE arxiv_id=?"
            params.append(paper["arxiv_id"])
            conn.execute(updates, params)
            conn.commit()
            return False
        else:
            conn.execute(
                """INSERT INTO papers
                    (arxiv_id, title, authors, abstract, summary_zh, summary_en,
                     key_contributions, relevance_score, tags, source,
                     published_date, updated_date, fetched_at, url, pdf_url, citation_count,
                     uploaded_by, fetched_by)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    paper["arxiv_id"], paper.get("title"), paper.get("authors"),
                    paper.get("abstract"), paper.get("summary_zh"), paper.get("summary_en"),
                    paper.get("key_contributions"), paper.get("relevance_score", 0),
                    paper.get("tags"), paper.get("source", "arxiv"),
                    paper.get("published_date"), datetime.now().isoformat(),
                    datetime.now().isoformat(), paper.get("url"), paper.get("pdf_url"),
                    paper.get("citation_count", 0), paper.get("uploaded_by"), user_id,
                ),
            )
            conn.commit()
            return True
    finally:
        conn.close()


def get_papers(
    limit: int = 50, offset: int = 0, sort_by: str = "fetched_at",
    sort_order: str = "desc", tag: Optional[str] = None,
    min_relevance: Optional[int] = None, search: Optional[str] = None,
    status: Optional[str] = None, user_id: Optional[int] = None,
) -> list[dict]:
    conn = get_db()
    conditions = []
    params = []

    # Only view own papers
    if user_id is not None:
        conditions.append("p.fetched_by = ?")
        params.append(user_id)

    if tag:
        conditions.append("p.tags LIKE ?")
        params.append(f"%{tag}%")
    if min_relevance is not None:
        conditions.append("p.relevance_score >= ?")
        params.append(min_relevance)
    if search:
        conditions.append("(p.title LIKE ? OR p.abstract LIKE ? OR p.summary_zh LIKE ?)")
        params.extend([f"%{search}%"] * 3)
    if user_id and status:
        conditions.append("COALESCE(ups.read_status, 'unread') = ?")
        params.append(status)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    allowed_sorts = {"fetched_at", "published_date", "relevance_score", "citation_count"}
    sort_col = f"p.{sort_by}" if sort_by in allowed_sorts else "p.fetched_at"
    order = "DESC" if sort_order.lower() == "desc" else "ASC"

    if user_id:
        sql = f"""SELECT p.*, COALESCE(ups.read_status, 'unread') as read_status, ups.notes
                  FROM papers p
                  LEFT JOIN user_paper_state ups ON p.arxiv_id = ups.arxiv_id AND ups.user_id = ?
                  {where} ORDER BY {sort_col} {order} LIMIT ? OFFSET ?"""
        rows = conn.execute(sql, [user_id] + params + [limit, offset]).fetchall()
    else:
        sql = f"SELECT p.*, p.read_status, p.notes FROM papers p {where} ORDER BY {sort_col} {order} LIMIT ? OFFSET ?"
        rows = conn.execute(sql, params + [limit, offset]).fetchall()

    conn.close()
    return [dict(r) for r in rows]


def get_paper_by_id(arxiv_id: str, user_id: Optional[int] = None) -> Optional[dict]:
    conn = get_db()
    if user_id is not None:
        row = conn.execute(
            "SELECT * FROM papers WHERE arxiv_id = ? AND fetched_by = ?", (arxiv_id, user_id)
        ).fetchone()
    else:
        row = conn.execute("SELECT * FROM papers WHERE arxiv_id = ?", (arxiv_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_paper_status(arxiv_id: str, status: str, user_id: int, notes: Optional[str] = None):
    conn = get_db()
    conn.execute(
        """INSERT INTO user_paper_state (user_id, arxiv_id, read_status, notes)
           VALUES (?,?,?,?)
           ON CONFLICT(user_id, arxiv_id) DO UPDATE SET read_status=?, notes=COALESCE(?, notes)""",
        (user_id, arxiv_id, status, notes, status, notes),
    )
    conn.commit()
    conn.close()


def save_deep_read(arxiv_id: str, html: str):
    conn = get_db()
    conn.execute(
        "UPDATE papers SET deep_read_html=?, deep_read_generated_at=? WHERE arxiv_id=?",
        (html, datetime.now().isoformat(), arxiv_id),
    )
    conn.commit()
    conn.close()


def get_chat_history(arxiv_id: str, user_id: Optional[int] = None, limit: int = 50) -> list[dict]:
    conn = get_db()
    if user_id:
        rows = conn.execute(
            "SELECT * FROM chat_history WHERE arxiv_id=? AND user_id=? ORDER BY created_at ASC LIMIT ?",
            (arxiv_id, user_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM chat_history WHERE arxiv_id=? ORDER BY created_at ASC LIMIT ?",
            (arxiv_id, limit),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_chat_message(arxiv_id: str, role: str, content: str, user_id: Optional[int] = None):
    conn = get_db()
    conn.execute(
        "INSERT INTO chat_history (arxiv_id, role, content, created_at, user_id) VALUES (?,?,?,?,?)",
        (arxiv_id, role, content, datetime.now().isoformat(), user_id),
    )
    conn.commit()
    conn.close()


def get_all_tags(user_id: Optional[int] = None) -> list[dict]:
    conn = get_db()
    if user_id is not None:
        rows = conn.execute(
            "SELECT DISTINCT tags FROM papers WHERE tags IS NOT NULL AND tags != '' AND fetched_by = ?",
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT DISTINCT tags FROM papers WHERE tags IS NOT NULL AND tags != ''"
        ).fetchall()
    conn.close()
    tag_counts = {}
    for row in rows:
        for tag in row["tags"].split(","):
            tag = tag.strip()
            if tag:
                tag_counts[tag] = tag_counts.get(tag, 0) + 1
    return sorted([{"name": k, "count": v} for k, v in tag_counts.items()], key=lambda x: -x["count"])


def get_stats(user_id: Optional[int] = None) -> dict:
    conn = get_db()
    if user_id is not None:
        total = conn.execute("SELECT COUNT(*) as c FROM papers WHERE fetched_by=?", (user_id,)).fetchone()["c"]
        this_week = conn.execute(
            "SELECT COUNT(*) as c FROM papers WHERE fetched_by=? AND fetched_at >= date('now', '-7 days')", (user_id,)
        ).fetchone()["c"]
        high_rel = conn.execute(
            "SELECT COUNT(*) as c FROM papers WHERE fetched_by=? AND relevance_score >= 4", (user_id,)
        ).fetchone()["c"]
        unread = conn.execute(
            """SELECT COUNT(*) as c FROM papers p
               LEFT JOIN user_paper_state ups ON p.arxiv_id = ups.arxiv_id AND ups.user_id = ?
               WHERE p.fetched_by=? AND COALESCE(ups.read_status, 'unread') = 'unread'""",
            (user_id, user_id)
        ).fetchone()["c"]
    else:
        total = conn.execute("SELECT COUNT(*) as c FROM papers").fetchone()["c"]
        this_week = conn.execute(
            "SELECT COUNT(*) as c FROM papers WHERE fetched_at >= date('now', '-7 days')"
        ).fetchone()["c"]
        high_rel = conn.execute(
            "SELECT COUNT(*) as c FROM papers WHERE relevance_score >= 4"
        ).fetchone()["c"]
        unread = conn.execute("SELECT COUNT(*) as c FROM papers WHERE read_status = 'unread'").fetchone()["c"]

    conn.close()
    return {"total": total, "this_week": this_week, "high_relevance": high_rel, "unread": unread}


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DB_PATH}")
