# Twitter Clone (CSCI143 Final Project)

[![tests](https://github.com/kseniia1803/Final-Project-csci143/actions/workflows/tests.yml/badge.svg)](https://github.com/kseniia1803/Final-Project-csci143/actions/workflows/tests.yml)

A database-backed Twitter clone built with Flask, PostgreSQL, Gunicorn, and Nginx, running in Docker. It is loaded with about 3.9 million real geotagged tweets from 1.1 million users, and every page loads in under a second.

## Features

| Route | Description |
|---|---|
| `/` | All messages, newest first, 20 per page with next/previous links |
| `/login` | Log in; shows an error for a wrong username or password |
| `/logout` | Logs out by deleting the session cookie |
| `/create_account` | Sign up; rejects duplicate usernames and mismatched passwords |
| `/create_message` | Post a new message (logged-in users only) |
| `/search` | Full text search ranked by relevance, with highlighted matches, pagination, and spelling suggestions |

## Database

`services/postgres/schema.sql` is loaded automatically the first time the database starts.

| Table | Purpose | Key indexes |
|---|---|---|
| `users` | accounts and password hashes | `UNIQUE (username)` btree |
| `messages` | tweets, with a generated `tsvector` column | btree on `(created_at, id_messages)`, RUM on `tsv` |
| `words` | vocabulary used for spelling suggestions | GiST `gist_trgm_ops` (pg_trgm) |

- Home page: walks the `created_at` index backwards, so it never sorts the whole table.
- Search: the RUM index returns matches already ordered by relevance (`tsv <=> query`).
- Spelling: nearest-neighbor trigram lookup (`word <-> 'misspeled'`) on the GiST index.
- All queries use bound parameters, so user input is never inserted directly into SQL.

## Running it

Copy `.env.example` to `.env` and choose a project name and ports.

**Development** (Flask dev server + Postgres):

    docker compose up -d --build

**Production** (Nginx + Gunicorn + Postgres):

    cp .env.prod.example .env.prod          # then set a real password and SECRET_KEY
    cp .env.prod.db.example .env.prod.db    # same password as in .env.prod
    docker compose -f docker-compose.prod.yml up -d --build

The database is stored in a named Docker volume, so `docker compose down` keeps the data.

## Loading data

Stream any geoTwitter zip file into the loader:

    unzip -p /data/tweets/geoTwitter20-01-01.zip | docker compose exec -T web python load_tweets.py

The loader drops the RUM index, bulk-loads the tweets in batches with `COPY`, rebuilds the index once at the end, fills the `words` table, and runs `VACUUM ANALYZE`. Every loaded user's password is `password`.

## Tests

GitHub Actions builds both the development and production stacks, loads a sample of real tweets, and runs `tests/smoke_test.sh`. That script checks every route, including the error messages, posting, search highlighting, and login/logout.
