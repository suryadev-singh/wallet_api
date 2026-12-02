# Wallet API

A small FastAPI service for accounts and transfers. Balances are stored as integer paise; no floating-point currency values are used. SQLite transactions keep each transfer atomic, and the database persists across restarts.

## Run with Docker (recommended)

Install Docker Desktop, then run:

```bash
docker compose up --build
```

Open `http://localhost:8000/docs`. Docker builds the image and installs the pinned Python dependencies; no Python installation is needed on the host. The named Docker volume `wallet_data` keeps `wallet.db` across container restarts. Stop with `Ctrl+C`, then `docker compose down`.

Run the test suite in a disposable container:

```bash
docker compose run --build --rm test
```

## Run locally (optional)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API docs are available at `http://127.0.0.1:8000/docs`. By default the database is `wallet.db` in the working directory. Set `WALLET_DATABASE_PATH` to change it.

## Endpoints

- `POST /accounts` creates an account.
- `GET /accounts/{account_id}` reads its balance.
- `POST /accounts/{account_id}/deposits` deposits a positive integer number of paise.
- `POST /transfers` transfers paise between accounts. An optional `Idempotency-Key` header makes retries safe; reusing a key with a different request returns `409`.

Example transfer body:

```json
{"source_account_id":"...","destination_account_id":"...","amount_paise":2500}
```

## Notes

SQLite serializes writes with `BEGIN IMMEDIATE`, and the debit is guarded by `balance_paise >= amount_paise`. Both account updates and the idempotency record commit together. For a multi-instance, high-throughput deployment, use a server database such as PostgreSQL and add authentication, authorization, rate limiting, migrations, backups, and operational monitoring. This sample intentionally has no authentication or payment rail integration.

## Tests

```bash
pytest
```
