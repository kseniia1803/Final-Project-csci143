#!/usr/bin/env bash
set -euo pipefail
BASE="${1:-http://localhost:5000}"

echo "Waiting for $BASE ..."
for i in $(seq 1 60); do
  if curl -sf "$BASE/" -o /dev/null; then break; fi
  if [ "$i" = 60 ]; then echo "server never came up"; exit 1; fi
  sleep 2
done

echo "GET every page"
for path in / "/?page=2" /login /create_account /search "/search?query=coffee" "/search?query=cofee"; do
  curl -sf "$BASE$path" -o /dev/null || { echo "FAILED: $path"; exit 1; }
done

JAR="$(mktemp)"
USER="ciuser$RANDOM$RANDOM"
WORD="zebrafish$RANDOM"

echo "create_account: mismatched passwords shows an error"
curl -sf -c "$JAR" -b "$JAR" --data "username=$USER&password=a&password2=b" "$BASE/create_account" | grep -q "do not match"

echo "create_account: success"
curl -sf -c "$JAR" -b "$JAR" --data "username=$USER&password=pw123&password2=pw123" "$BASE/create_account" -o /dev/null

echo "create_message"
curl -sf -c "$JAR" -b "$JAR" --data-urlencode "message=hello from CI $WORD" "$BASE/create_message" -o /dev/null

echo "message shows up on /"
curl -sf "$BASE/" | grep -q "$WORD"

echo "search finds and highlights it"
curl -sf "$BASE/search?query=$WORD" | grep -q "<mark>$WORD</mark>"

echo "logout, then duplicate account is rejected"
curl -sf -c "$JAR" -b "$JAR" "$BASE/logout" -o /dev/null
curl -sf -c "$JAR" -b "$JAR" --data "username=$USER&password=x&password2=x" "$BASE/create_account" | grep -q "already exists"

echo "login: wrong password shows error, right password works"
curl -sf --data "username=$USER&password=wrong" "$BASE/login" | grep -q "Incorrect"
curl -s -o /dev/null -w "%{http_code}" --data "username=$USER&password=pw123" "$BASE/login" | grep -q 302

echo "ALL SMOKE TESTS PASSED"
