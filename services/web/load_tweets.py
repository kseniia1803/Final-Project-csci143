import csv
import io
import json
import os
import sys
import time
from datetime import datetime

import psycopg2
from werkzeug.security import generate_password_hash

BATCH = 100_000


def parse_line(line):
    try:
        t = json.loads(line)
        user = t["user"]["screen_name"]
        text = (t.get("extended_tweet") or {}).get("full_text") or t["text"]
        created = datetime.strptime(t["created_at"], "%a %b %d %H:%M:%S %z %Y").isoformat()
    except (ValueError, KeyError, TypeError):
        return None
    text = text.replace("\x00", "").strip()
    if user and 1 <= len(text) <= 1000 and len(user) <= 64:
        return user, created, text
    return None


def insert_batch(conn, rows, pw):
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    buf.seek(0)
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TEMP TABLE staging (username TEXT, created_at TIMESTAMPTZ, message TEXT)
            ON COMMIT DROP
        """)
        cur.copy_expert("COPY staging FROM STDIN WITH (FORMAT csv)", buf)
        cur.execute("""
            INSERT INTO users (username, password_hash)
            SELECT DISTINCT username, %s FROM staging
            ON CONFLICT (username) DO NOTHING
        """, (pw,))
        cur.execute("""
            INSERT INTO messages (id_users, message, created_at)
            SELECT u.id_users, s.message, s.created_at
            FROM staging s JOIN users u USING (username)
        """)
    conn.commit()


def main():
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    pw = generate_password_hash("password")
    t0 = time.time()

    with conn.cursor() as cur:
        cur.execute("DROP INDEX IF EXISTS messages_tsv_rum_idx")
    conn.commit()

    rows, total = [], 0
    for line in sys.stdin:
        row = parse_line(line)
        if row is None:
            continue
        rows.append(row)
        if len(rows) == BATCH:
            insert_batch(conn, rows, pw)
            total += len(rows)
            rows = []
            print(f"  {total:,} tweets loaded ({time.time() - t0:.0f}s)", flush=True)
    if rows:
        insert_batch(conn, rows, pw)
        total += len(rows)
    print(f"  {total:,} tweets loaded ({time.time() - t0:.0f}s)", flush=True)

    print("Rebuilding RUM index ...", flush=True)
    with conn.cursor() as cur:
        cur.execute("SET maintenance_work_mem = '1GB'")
        cur.execute("CREATE INDEX messages_tsv_rum_idx ON messages USING rum (tsv rum_tsvector_ops)")
    conn.commit()

    print("Rebuilding words table ...", flush=True)
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO words (word, ndoc)
            SELECT word, ndoc
            FROM ts_stat('SELECT to_tsvector(''simple'', message) FROM messages')
            WHERE ndoc >= 3 AND length(word) < 100
            ON CONFLICT (word) DO UPDATE SET ndoc = EXCLUDED.ndoc
        """)
    conn.commit()

    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("VACUUM ANALYZE")
        cur.execute("SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM messages)")
        users, messages = cur.fetchone()
    print(f"Done in {time.time() - t0:.0f}s: {users:,} users, {messages:,} messages")


if __name__ == "__main__":
    main()
