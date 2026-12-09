# Nuavantra Tech — one-command setup & common tasks
.PHONY: setup install lint test test-rules test-integration test-e2e dev dev-backend dev-frontend build migrate status superadmin

setup: install
	@echo ""
	@echo "Next steps:"
	@echo "  cp backend/.env.example backend/.env"
	@echo "  cp frontend/.env.example frontend/.env.local"
	@echo "  make dev"

install:
	python3 -m venv backend/.venv
	backend/.venv/bin/pip install -q -r backend/requirements-dev.txt
	cd frontend && npm install --no-audit --no-fund

lint:
	cd backend && .venv/bin/ruff check app tests scripts migrations && .venv/bin/mypy app
	cd frontend && npm run lint && npm run typecheck

test:
	cd backend && .venv/bin/pytest -q
	cd frontend && npm run test -- --run

# Firestore rules tests — uses fireemu (no Java required locally)
test-rules:
	cd frontend && npm run test:rules

# Repository integration tests against the Firestore emulator (no Java required)
test-integration:
	cd backend && ../frontend/node_modules/.bin/fireemu exec --firebase-json ../firebase/firebase.json --project nuavantra-test --only firestore -- .venv/bin/pytest -q -m integration

# Full e2e (Playwright) against local emulators: auth+firestore via fireemu,
# backend :8000, vite :5173. Pass specs with ARGS=… (defaults to all e2e/ specs).
test-e2e:
	cd frontend && bash e2e/run.sh $(ARGS)

dev:
	@make -j2 dev-backend dev-frontend

dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm run dev

build:
	cd frontend && npm run build

migrate:
	cd backend && .venv/bin/python migrations/runner.py $(ARGS)

status:
	cd backend && .venv/bin/python migrations/runner.py --status

superadmin:
	cd backend && .venv/bin/python scripts/create_superadmin.py --email $(EMAIL)
