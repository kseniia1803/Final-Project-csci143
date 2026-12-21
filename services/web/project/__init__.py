import os
import re
from datetime import datetime

import sqlalchemy
from flask import Flask, redirect, render_template, request, session, url_for
from markupsafe import Markup, escape
from sqlalchemy import text
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")

engine = sqlalchemy.create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)

PAGE_SIZE = 20
HL_START, HL_STOP = "\x02", "\x03"
HEADLINE_OPTS = f'StartSel="{HL_START}", StopSel="{HL_STOP}", HighlightAll=true'


def get_page():
    try:
        return max(int(request.args.get("page", 1)), 1)
    except ValueError:
        return 1


def logged_in():
    return "id_users" in session


@app.context_processor
def inject_user():
    return {"logged_in": logged_in(), "username": session.get("username")}


@app.template_filter("highlight")
def highlight(s):
    safe = str(escape(s))
    return Markup(safe.replace(HL_START, "<mark>").replace(HL_STOP, "</mark>"))


def parse_cursor(name):
    value = request.args.get(name, "")
    ts, _, id_messages = value.rpartition("_")
    try:
        return {"ts": datetime.fromisoformat(ts), "id": int(id_messages)}
    except ValueError:
        return None


def make_cursor(m):
    return f"{m.created_at.isoformat()}_{m.id_messages}"


@app.route("/")
def root():
    before = parse_cursor("before")
    after = None if before else parse_cursor("after")
    with engine.connect() as conn:
        if after:
            rows = conn.execute(text("""
                SELECT m.id_messages, u.username, m.message, m.created_at
                FROM messages m
                JOIN users u USING (id_users)
                WHERE (m.created_at, m.id_messages) > (:ts, :id)
                ORDER BY m.created_at, m.id_messages
                LIMIT :limit
            """), {**after, "limit": PAGE_SIZE + 1}).fetchall()
            if not rows:
                return redirect(url_for("root"))
            has_newer = len(rows) > PAGE_SIZE
            rows = list(reversed(rows[:PAGE_SIZE]))
            has_older = True
        elif before:
            rows = conn.execute(text("""
                SELECT m.id_messages, u.username, m.message, m.created_at
                FROM messages m
                JOIN users u USING (id_users)
                WHERE (m.created_at, m.id_messages) < (:ts, :id)
                ORDER BY m.created_at DESC, m.id_messages DESC
                LIMIT :limit
            """), {**before, "limit": PAGE_SIZE + 1}).fetchall()
            has_older = len(rows) > PAGE_SIZE
            rows = rows[:PAGE_SIZE]
            has_newer = True
        else:
            rows = conn.execute(text("""
                SELECT m.id_messages, u.username, m.message, m.created_at
                FROM messages m
                JOIN users u USING (id_users)
                ORDER BY m.created_at DESC, m.id_messages DESC
                LIMIT :limit
            """), {"limit": PAGE_SIZE + 1}).fetchall()
            has_older = len(rows) > PAGE_SIZE
            rows = rows[:PAGE_SIZE]
            has_newer = False

    return render_template(
        "root.html",
        messages=rows,
        newer=make_cursor(rows[0]) if has_newer and rows else None,
        older=make_cursor(rows[-1]) if has_older and rows else None,
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if logged_in():
        return redirect(url_for("root"))
    error = None
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT id_users, password_hash FROM users WHERE username = :username
            """), {"username": username}).first()
        if row is None or not check_password_hash(row.password_hash, password):
            error = "Incorrect username or password."
        else:
            session.clear()
            session["id_users"] = row.id_users
            session["username"] = username
            return redirect(url_for("root"))
    return render_template("login.html", error=error, username=username)


@app.route("/logout")
def logout():
    session.clear()
    resp = redirect(url_for("root"))
    resp.delete_cookie(app.config.get("SESSION_COOKIE_NAME", "session"))
    return resp


@app.route("/create_account", methods=["GET", "POST"])
def create_account():
    if logged_in():
        return redirect(url_for("root"))
    error = None
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        if not username or not password:
            error = "Username and password are required."
        elif len(username) > 64:
            error = "Username must be at most 64 characters."
        elif password != password2:
            error = "The two passwords do not match."
        else:
            try:
                with engine.begin() as conn:
                    row = conn.execute(text("""
                        INSERT INTO users (username, password_hash)
                        VALUES (:username, :password_hash)
                        RETURNING id_users
                    """), {"username": username,
                           "password_hash": generate_password_hash(password)}).first()
            except sqlalchemy.exc.IntegrityError:
                error = "That username already exists."
            else:
                session.clear()
                session["id_users"] = row.id_users
                session["username"] = username
                return redirect(url_for("root"))
    return render_template("create_account.html", error=error, username=username)


@app.route("/create_message", methods=["GET", "POST"])
def create_message():
    if not logged_in():
        return redirect(url_for("login"))
    error = None
    if request.method == "POST":
        message = request.form.get("message", "").strip()
        if not message:
            error = "Your message can't be empty."
        elif len(message) > 1000:
            error = "Messages are limited to 1000 characters."
        else:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO messages (id_users, message) VALUES (:id_users, :message)
                """), {"id_users": session["id_users"], "message": message})

                conn.execute(text("""
                    INSERT INTO words (word, ndoc)
                    SELECT lexeme, 1 FROM unnest(to_tsvector('simple', :message))
                    WHERE length(lexeme) < 100
                    ON CONFLICT (word) DO UPDATE SET ndoc = words.ndoc + 1
                """), {"message": message})
            return redirect(url_for("root"))
    return render_template("create_message.html", error=error)


def spelling_suggestion(conn, query):
    corrected, changed = [], False
    for w in re.findall(r"\w+", query.lower())[:10]:
        known = conn.execute(text("SELECT 1 FROM words WHERE word = :w"), {"w": w}).first()
        if known:
            corrected.append(w)
            continue

        best = conn.execute(text("""
            SELECT word FROM (
                SELECT word, word <-> :w AS dist FROM words
                ORDER BY word <-> :w
                LIMIT 1
            ) t
            WHERE dist < 0.7
        """), {"w": w}).first()
        if best and best.word != w:
            corrected.append(best.word)
            changed = True
        else:
            corrected.append(w)
    return " ".join(corrected) if changed else None


@app.route("/search")
def search():
    query = request.args.get("query", "").strip()
    page = get_page()
    results, has_next, suggestion = [], False, None
    if query:
        with engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT t.id_messages, u.username, t.created_at,
                       ts_headline('english', t.message,
                                   websearch_to_tsquery('english', :query),
                                   :opts) AS headline
                FROM (
                    SELECT id_messages, id_users, message, created_at,
                           tsv <=> websearch_to_tsquery('english', :query) AS rank
                    FROM messages
                    WHERE tsv @@ websearch_to_tsquery('english', :query)
                    ORDER BY tsv <=> websearch_to_tsquery('english', :query)
                    LIMIT :limit OFFSET :offset
                ) t
                JOIN users u USING (id_users)
                ORDER BY t.rank, t.id_messages
            """), {"query": query, "opts": HEADLINE_OPTS,
                   "limit": PAGE_SIZE + 1,
                   "offset": (page - 1) * PAGE_SIZE}).fetchall()
            results, has_next = rows[:PAGE_SIZE], len(rows) > PAGE_SIZE
            suggestion = spelling_suggestion(conn, query)
    return render_template("search.html", query=query, results=results,
                           page=page, has_next=has_next, suggestion=suggestion)
