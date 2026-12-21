# Twitter Clone (CSCI143 Final Project)

[![tests](https://github.com/kseniia1803/Final-Project-csci143/actions/workflows/tests.yml/badge.svg)](https://github.com/kseniia1803/Final-Project-csci143/actions/workflows/tests.yml)

A small Twitter clone running on 3.9 million real tweets from New Year's Day 2020.

**What you can do:** browse the newest messages, create an account, log in and out, post, and search. Search results are ranked by relevance with matching words highlighted, and misspelled searches get a "Did you mean...?" suggestion.

**Built with:** Flask · PostgreSQL (RUM, pg_trgm) · Gunicorn · Nginx · Docker

## Setup

1. `cp .env.example .env` and choose a project name and port.
2. Start the database and app: `docker compose up -d --build`
3. Load tweets (all loaded users have the password `password`):
   `unzip -p /data/tweets/geoTwitter20-01-01.zip | docker compose exec -T web python load_tweets.py`
4. Open `http://localhost:<port>`.

For production (Nginx + Gunicorn), create `.env.prod` and `.env.prod.db` from the `.example` files, then run the same steps with `docker compose -f docker-compose.prod.yml -p kseniia_prod`.

## Notes

- The schema (`services/postgres/schema.sql`) loads automatically when the database is first created.
- Data lives in a Docker volume. `down` keeps it; `down -v` deletes it.
- GitHub Actions builds both stacks, loads sample tweets, and tests every page with `tests/smoke_test.sh`.
