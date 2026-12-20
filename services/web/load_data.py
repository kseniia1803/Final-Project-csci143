import argparse
import io
import os
import random
import time
from datetime import datetime, timedelta, timezone

import psycopg2
from werkzeug.security import generate_password_hash

WORDS = """
the a to and of in is it you that for on with this was are be at have not just my
so but we they all your can get like what about from out now one up do if more time
today new day love good great people know think make going really want see back work
need life world best right year still better first last never always home night week
coffee music movie game team city school food weather morning weekend friend family
happy sad crazy amazing awesome beautiful funny weird tired excited ready free open
database postgres python flask docker index query table server code bug deploy cloud
data search fast slow learn class exam project final student teacher computer science
twitter message post follow share read write watch play run walk eat drink sleep travel
summer winter spring autumn rain snow sun beach mountain river ocean park street road
dog cat bird coffee tea pizza burger taco salad cookie chocolate breakfast lunch dinner
news politics sports football basketball baseball soccer election market money price
phone laptop internet website app update version release feature design style color
question answer problem solution idea plan goal dream story history future science
claremont california college library dorm campus professor homework lecture deadline
""".split()

WEIGHTS = [1 / (i + 1) ** 0.8 for i in range(len(WORDS))]


def copy_rows(cur, table, columns, rows_iter, batch=50_000):
    buf, n = io.StringIO(), 0
    for row in rows_iter:
        buf.write("\t".join(row) + "\n")
        n += 1
        if n % batch == 0:
            buf.seek(0)
            cur.copy_expert(f"COPY {table} ({columns}) FROM STDIN", buf)
            buf = io.StringIO()
            print(f"  {table}: {n:,} rows", flush=True)
    buf.seek(0)
    cur.copy_expert(f"COPY {table} ({columns}) FROM STDIN", buf)
    print(f"  {table}: {n:,} rows (done)", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--users", type=int, default=10_000)
    p.add_argument("--messages", type=int, default=50_000)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()
    random.seed(args.seed)

    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    conn.autocommit = False
    cur = conn.cursor()
    t0 = time.time()

    print(f"Loading {args.users:,} users ...")
    pw = generate_password_hash("password")
    cur.execute("SELECT coalesce(max(id_users), 0) FROM users")
    start = cur.fetchone()[0]

    copy_rows(cur, "users", "username, password_hash",
              ((f"user{start + i}", pw) for i in range(1, args.users + 1)))
    conn.commit()

    cur.execute("SELECT min(id_users), max(id_users) FROM users")
    lo, hi = cur.fetchone()

    print(f"Loading {args.messages:,} messages ...")
    now = datetime.now(timezone.utc)
    three_years = 3 * 365 * 24 * 3600

    def gen_messages():
        for _ in range(args.messages):
            words = random.choices(WORDS, WEIGHTS, k=random.randint(4, 25))
            ts = now - timedelta(seconds=random.randint(60, three_years))
            yield (str(random.randint(lo, hi)), " ".join(words), ts.isoformat())

    copy_rows(cur, "messages", "id_users, message, created_at", gen_messages())
    conn.commit()

    print("Rebuilding words table from messages ...")
    cur.execute("""
        INSERT INTO words (word, ndoc)
        SELECT word, ndoc
        FROM ts_stat('SELECT to_tsvector(''simple'', message) FROM messages')
        WHERE length(word) < 100
        ON CONFLICT (word) DO UPDATE SET ndoc = EXCLUDED.ndoc
    """)
    conn.commit()

    conn.autocommit = True
    cur.execute("VACUUM ANALYZE")
    print(f"Done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
