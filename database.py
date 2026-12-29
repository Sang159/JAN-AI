
import os
import sqlite3
import threading
from contextlib import contextmanager

DATABASE_URL = os.getenv("DATABASE_URL", "")
LOCK = threading.RLock()

def get_connection():
    if DATABASE_URL.startswith(("postgres://", "postgresql://")):
        import psycopg
        from psycopg.rows import dict_row

        url = DATABASE_URL.replace(
            "postgres://", "postgresql://", 1
        )
        return psycopg.connect(url, row_factory=dict_row)

    conn = sqlite3.connect(
        "jan_ai.db",
        check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    return conn

@contextmanager
def connection():
    with LOCK:
        conn = get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

def init_db():
    with connection() as conn:
        if DATABASE_URL.startswith(("postgres://", "postgresql://")):
            statements = [
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    points INTEGER DEFAULT 100,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            ]
        else:
            statements = [
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    points INTEGER DEFAULT 100,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            ]

        cur = conn.cursor()
        for sql in statements:
            cur.execute(sql)

def save_user(user):
    with connection() as conn:
        cur = conn.cursor()
        if DATABASE_URL.startswith(("postgres://", "postgresql://")):
            cur.execute(
                """
                INSERT INTO users (user_id, username, first_name)
                VALUES (%s, %s, %s)
                ON CONFLICT (user_id) DO UPDATE SET
                username=EXCLUDED.username,
                first_name=EXCLUDED.first_name
                """,
                (user["id"], user.get("username"),
                 user.get("first_name"))
            )
        else:
            cur.execute(
                """
                INSERT INTO users (user_id, username, first_name)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,
                first_name=excluded.first_name
                """,
                (user["id"], user.get("username"),
                 user.get("first_name"))
            )

def save_message(user_id, role, content):
    with connection() as conn:
        cur = conn.cursor()
        placeholder = "%s" if DATABASE_URL.startswith(
            ("postgres://", "postgresql://")
        ) else "?"

        cur.execute(
            f"""
            INSERT INTO conversations (user_id, role, content)
            VALUES ({placeholder}, {placeholder}, {placeholder})
            """,
            (user_id, role, content)
        )

def get_history(user_id, limit=16):
    with connection() as conn:
        cur = conn.cursor()
        placeholder = "%s" if DATABASE_URL.startswith(
            ("postgres://", "postgresql://")
        ) else "?"

        cur.execute(
            f"""
            SELECT role, content FROM (
                SELECT id, role, content
                FROM conversations
                WHERE user_id={placeholder}
                ORDER BY id DESC LIMIT {int(limit)}
            ) recent
            ORDER BY id ASC
            """,
            (user_id,)
        )
        return [dict(row) for row in cur.fetchall()]

def clear_history(user_id):
    with connection() as conn:
        cur = conn.cursor()
        placeholder = "%s" if DATABASE_URL.startswith(
            ("postgres://", "postgresql://")
        ) else "?"

        cur.execute(
            f"DELETE FROM conversations WHERE user_id={placeholder}",
            (user_id,)
        )

def get_user(user_id):
    with connection() as conn:
        cur = conn.cursor()
        placeholder = "%s" if DATABASE_URL.startswith(
            ("postgres://", "postgresql://")
        ) else "?"

        cur.execute(
            f"SELECT * FROM users WHERE user_id={placeholder}",
            (user_id,)
        )
        row = cur.fetchone()
        return dict(row) if row else None
