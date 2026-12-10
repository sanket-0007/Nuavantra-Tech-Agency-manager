#!/usr/bin/env bash
# Local e2e orchestration: fireemu (auth+firestore) → backend → vite → playwright.
# Usage: bash e2e/run.sh [playwright args…]   (e.g. bash e2e/run.sh e2e/01-owner-signup.spec.ts)
set -euo pipefail

cd "$(dirname "$0")/.."

# Provision the e2e vite mode env (gitignored; dummy emulator values only).
if [[ ! -f .env.e2e ]]; then
  cat > .env.e2e <<'ENVEOF'
# Playwright e2e mode — loads with `vite --mode e2e` (run.sh).
# Dummy values only: with VITE_USE_FIREBASE_EMULATORS=true the SDK talks to the
# local Auth/Firestore emulators and never reaches Google.
VITE_USE_FIREBASE_EMULATORS=true
VITE_FIREBASE_API_KEY=demo-api-key
VITE_FIREBASE_AUTH_DOMAIN=localhost
VITE_FIREBASE_PROJECT_ID=nuavantra-test
VITE_FIREBASE_APP_ID=demo-app-id
VITE_FIREBASE_MESSAGING_SENDER_ID=demo-sender
VITE_FIREBASE_STORAGE_BUCKET=demo-bucket
VITE_API_BASE_URL=http://localhost:8000/api/v1
ENVEOF
fi # frontend/

PROJECT=nuavantra-test
FIREBASE_JSON=../firebase/firebase.json
FIREEMU=./node_modules/.bin/fireemu
OWNER_PW='E2eOwnerPassw0rd!xyz'
EMP_PW='E2eEmpPassw0rd!xyz'
SUPER_PW='E2eSuperPassw0rd!xyz'
SUPER_EMAIL='superadmin@e2e.nuavantra.dev'

if [ ! -x "$FIREEMU" ]; then
  echo "fireemu not found — run: npm install" >&2
  exit 1
fi

# sparticuz chromium needs its bundled Amazon Linux libs (libnspr4/libnss3/…).
if [ ! -f /tmp/al2023/lib/libnspr4.so ]; then
  node -e '
    const z = require("zlib"), fs = require("fs");
    const buf = z.brotliDecompressSync(fs.readFileSync("node_modules/@sparticuz/chromium/bin/al2023.tar.br"));
    fs.writeFileSync("/tmp/al2023.tar", buf);
  '
  mkdir -p /tmp/al2023
  tar -xf /tmp/al2023.tar -C /tmp/al2023
  rm -f /tmp/al2023.tar
fi
export LD_LIBRARY_PATH="/tmp/al2023/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export FONTCONFIG_PATH="${FONTCONFIG_PATH:-/tmp/fonts}"

export CHROMIUM_EXECUTABLE_PATH
CHROMIUM_EXECUTABLE_PATH="$(node -e 'require("@sparticuz/chromium").default.executablePath().then(p=>process.stdout.write(p))')"
export CHROMIUM_ARGS
CHROMIUM_ARGS="$(node -e 'process.stdout.write(JSON.stringify(require("@sparticuz/chromium").default.args))')"

# Backend env (mirrors tests/conftest.py; emulators are started by fireemu exec below).
export APP_ENV=test
export FIREBASE_PROJECT_ID=$PROJECT
export USE_FIREBASE_EMULATORS=true
export MFA_ENCRYPTION_KEY='MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY='
export ALLOWED_ORIGINS='http://localhost:5173'
export RATE_LIMIT_AUTH_PER_MINUTE=120
export RATE_LIMIT_API_PER_MINUTE=2000
export APP_CHECK_ENFORCED=false
export DOCS_ENABLED=false
export PYTHONUNBUFFERED=1
export E2E_SUPERADMIN_EMAIL='superadmin@e2e.nuavantra.dev'
export E2E_SUPERADMIN_PASSWORD='E2eSuperPassw0rd!xyz'

echo "▶ starting emulators (auth:9099, firestore:8080) + backend + frontend…"
# The auth emulator prints each verification link ("follow this link: …") — capture
# the full stream so tests can read oobCodes from /tmp/fireemu-e2e.log.
FIREEMU_LOG=/tmp/fireemu-e2e.log
export FIREEMU_LOG
: > "$FIREEMU_LOG"
set -o pipefail
"$FIREEMU" exec --firebase-json "$FIREBASE_JSON" --project "$PROJECT" --only auth,firestore -- \
  bash -c '
    set -euo pipefail
    cd frontend 2>/dev/null || cd .

    cleanup() { kill "${BACK_PID:-0}" "${FRONT_PID:-0}" 2>/dev/null || true; }
    trap cleanup EXIT

    ( cd ../backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 ) &
    BACK_PID=$!
    ( npm run dev -- --mode e2e --port 5173 --host 127.0.0.1 --strictPort ) &
    FRONT_PID=$!

    for i in $(seq 1 90); do
      curl -sf http://localhost:8000/api/v1/health >/dev/null 2>&1 && break
      sleep 1
      [ "$i" = 90 ] && { echo "backend did not become healthy"; exit 1; }
    done
    for i in $(seq 1 90); do
      curl -sf http://localhost:5173/ >/dev/null 2>&1 && break
      sleep 1
      [ "$i" = 90 ] && { echo "frontend dev server did not start"; exit 1; }
    done

    # Bootstrap the superAdmin (local script — the only path that can create one).
    (
      cd ../backend
      .venv/bin/python scripts/create_superadmin.py \
        --email "$E2E_SUPERADMIN_EMAIL" \
        --create-with-password "$E2E_SUPERADMIN_PASSWORD" \
        --enroll-totp
    ) || { echo "superadmin bootstrap failed"; exit 1; }

    npx playwright test "$@"
  ' -- "$@" 2>&1 | tee "$FIREEMU_LOG"
