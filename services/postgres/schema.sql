CREATE EXTENSION IF NOT EXISTS rum;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE users (
    id_users      BIGSERIAL PRIMARY KEY,
    username      TEXT        NOT NULL UNIQUE
                              CHECK (length(username) BETWEEN 1 AND 64),
    password_hash TEXT        NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE messages (
    id_messages BIGSERIAL PRIMARY KEY,
    id_users    BIGINT      NOT NULL REFERENCES users(id_users) ON DELETE CASCADE,
    message     TEXT        NOT NULL CHECK (length(message) BETWEEN 1 AND 1000),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    tsv         TSVECTOR    GENERATED ALWAYS AS (to_tsvector('english', message)) STORED
);

CREATE INDEX messages_created_at_idx ON messages (created_at, id_messages);

CREATE INDEX messages_id_users_idx ON messages (id_users);

CREATE INDEX messages_tsv_rum_idx ON messages USING rum (tsv rum_tsvector_ops);

CREATE TABLE words (
    word TEXT    PRIMARY KEY,
    ndoc INTEGER NOT NULL DEFAULT 1 CHECK (ndoc >= 0)
);

CREATE INDEX words_word_trgm_idx ON words USING gist (word gist_trgm_ops);
