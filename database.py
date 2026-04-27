import sqlite3
from datetime import datetime, timedelta
import config

def get_conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_conn() as conn:
        conn.executescript("CREATE TABLE IF NOT EXISTS cards (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, front TEXT NOT NULL, back TEXT NOT NULL, created_at TEXT NOT NULL, is_done INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY AUTOINCREMENT, card_id INTEGER NOT NULL, review_number INTEGER NOT NULL DEFAULT 0, next_review TEXT NOT NULL, completed_at TEXT);")

def add_card(user_id, front, back):
    now = datetime.now()
    nr = (now + timedelta(minutes=config.INTERVALS[0])).isoformat()
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO cards (user_id, front, back, created_at) VALUES (?, ?, ?, ?)", (user_id, front, back, now.isoformat()))
        conn.execute("INSERT INTO reviews (card_id, review_number, next_review) VALUES (?, ?, ?)", (cur.lastrowid, 0, nr))
    return cur.lastrowid

def get_user_cards(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM cards WHERE user_id = ? AND is_done = 0 ORDER BY id DESC", (user_id,)).fetchall()

def delete_card(card_id, user_id):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM cards WHERE id = ? AND user_id = ?", (card_id, user_id))
        conn.execute("DELETE FROM reviews WHERE card_id = ?", (card_id,))
    return cur.rowcount > 0

def get_due_reviews(user_id):
    now = datetime.now().isoformat()
    with get_conn() as conn:
        return conn.execute("SELECT r.id as review_id, r.review_number, r.next_review, c.id as card_id, c.front, c.back, c.user_id FROM reviews r JOIN cards c ON c.id = r.card_id WHERE c.user_id = ? AND r.completed_at IS NULL AND r.next_review <= ? AND c.is_done = 0 ORDER BY r.next_review", (user_id, now)).fetchall()

def get_all_due_now():
    now = datetime.now().isoformat()
    with get_conn() as conn:
        return conn.execute("SELECT DISTINCT c.user_id FROM reviews r JOIN cards c ON c.id = r.card_id WHERE r.completed_at IS NULL AND r.next_review <= ? AND c.is_done = 0", (now,)).fetchall()

def complete_review(review_id, card_id, knew_it):
    now = datetime.now()
    with get_conn() as conn:
        row = conn.execute("SELECT review_number FROM reviews WHERE id = ?", (review_id,)).fetchone()
        if not row:
            return
        conn.execute("UPDATE reviews SET completed_at = ? WHERE id = ?", (now.isoformat(), review_id))
        next_num = row["review_number"] + 1 if knew_it else 0
        if next_num >= len(config.INTERVALS):
            conn.execute("UPDATE cards SET is_done = 1 WHERE id = ?", (card_id,))
        else:
            nd = (now + timedelta(minutes=config.INTERVALS[next_num])).isoformat()
            conn.execute("INSERT INTO reviews (card_id, review_number, next_review) VALUES (?, ?, ?)", (card_id, next_num, nd))

def get_stats(user_id):
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) as n FROM cards WHERE user_id = ?", (user_id,)).fetchone()["n"]
        done = conn.execute("SELECT COUNT(*) as n FROM cards WHERE user_id = ? AND is_done = 1", (user_id,)).fetchone()["n"]
        tr = conn.execute("SELECT COUNT(*) as n FROM reviews r JOIN cards c ON c.id = r.card_id WHERE c.user_id = ? AND r.completed_at IS NOT NULL", (user_id,)).fetchone()["n"]
    return {"total": total, "done": done, "active": total - done, "due_today": len(get_due_reviews(user_id)), "total_reviews": tr}