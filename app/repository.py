import json
import sqlite3
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from .domain import Account, AccountNotFound, IdempotencyConflict, InsufficientFunds, InvalidTransfer, Transfer


class SQLiteWalletRepository:
    def __init__(self, database_path: str):
        self.database_path = database_path
        if database_path != ":memory:":
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    balance_paise INTEGER NOT NULL DEFAULT 0 CHECK (balance_paise >= 0)
                );
                CREATE TABLE IF NOT EXISTS transfers (
                    id TEXT PRIMARY KEY,
                    source_account_id TEXT NOT NULL REFERENCES accounts(id),
                    destination_account_id TEXT NOT NULL REFERENCES accounts(id),
                    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    key TEXT PRIMARY KEY,
                    request_json TEXT NOT NULL,
                    transfer_id TEXT NOT NULL REFERENCES transfers(id)
                );
                """
            )

    def create_account(self) -> Account:
        account = Account(str(uuid4()), 0)
        with self._connect() as connection:
            connection.execute("INSERT INTO accounts (id) VALUES (?)", (account.id,))
        return account

    def get_account(self, account_id: str) -> Account:
        with self._connect() as connection:
            row = connection.execute("SELECT id, balance_paise FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise AccountNotFound(account_id)
        return Account(row["id"], row["balance_paise"])

    def deposit(self, account_id: str, amount_paise: int) -> Account:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                "UPDATE accounts SET balance_paise = balance_paise + ? WHERE id = ?",
                (amount_paise, account_id),
            )
            if cursor.rowcount == 0:
                connection.rollback()
                raise AccountNotFound(account_id)
            row = connection.execute("SELECT id, balance_paise FROM accounts WHERE id = ?", (account_id,)).fetchone()
            connection.commit()
        return Account(row["id"], row["balance_paise"])

    def transfer(self, source_id: str, destination_id: str, amount_paise: int, idempotency_key: str | None = None) -> Transfer:
        if source_id == destination_id:
            raise InvalidTransfer("Source and destination must be different accounts")
        request = json.dumps([source_id, destination_id, amount_paise], separators=(",", ":"))
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if idempotency_key:
                existing = connection.execute(
                    "SELECT request_json, transfer_id FROM idempotency_keys WHERE key = ?", (idempotency_key,)
                ).fetchone()
                if existing:
                    if existing["request_json"] != request:
                        connection.rollback()
                        raise IdempotencyConflict("Idempotency key was already used for a different request")
                    row = connection.execute("SELECT * FROM transfers WHERE id = ?", (existing["transfer_id"],)).fetchone()
                    connection.commit()
                    return self._transfer_from_row(row)

            ids = {row["id"] for row in connection.execute(
                "SELECT id FROM accounts WHERE id IN (?, ?)", (source_id, destination_id)
            )}
            if source_id not in ids or destination_id not in ids:
                connection.rollback()
                raise AccountNotFound(source_id if source_id not in ids else destination_id)

            debit = connection.execute(
                "UPDATE accounts SET balance_paise = balance_paise - ? WHERE id = ? AND balance_paise >= ?",
                (amount_paise, source_id, amount_paise),
            )
            if debit.rowcount == 0:
                connection.rollback()
                raise InsufficientFunds(source_id)
            connection.execute("UPDATE accounts SET balance_paise = balance_paise + ? WHERE id = ?", (amount_paise, destination_id))
            transfer = Transfer(str(uuid4()), source_id, destination_id, amount_paise)
            connection.execute(
                "INSERT INTO transfers (id, source_account_id, destination_account_id, amount_paise) VALUES (?, ?, ?, ?)",
                (transfer.id, source_id, destination_id, amount_paise),
            )
            if idempotency_key:
                connection.execute(
                    "INSERT INTO idempotency_keys (key, request_json, transfer_id) VALUES (?, ?, ?)",
                    (idempotency_key, request, transfer.id),
                )
            connection.commit()
        return transfer

    @staticmethod
    def _transfer_from_row(row: sqlite3.Row) -> Transfer:
        return Transfer(row["id"], row["source_account_id"], row["destination_account_id"], row["amount_paise"])
