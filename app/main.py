import os

from fastapi import FastAPI, Header, HTTPException, status

from .domain import AccountNotFound, IdempotencyConflict, InsufficientFunds, InvalidTransfer
from .repository import SQLiteWalletRepository
from .schemas import AccountBalance, AccountCreated, DepositRequest, TransferRequest, TransferResponse


def create_app(database_path: str | None = None) -> FastAPI:
    repository = SQLiteWalletRepository(database_path or os.getenv("WALLET_DATABASE_PATH", "wallet.db"))
    app = FastAPI(title="Wallet API", version="1.0.0", description="Integer-paise wallet accounts and transfers.")
    app.state.wallet_repository = repository

    @app.get("/healthz", include_in_schema=False)
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/accounts", response_model=AccountCreated, status_code=status.HTTP_201_CREATED)
    def create_account() -> AccountCreated:
        account = repository.create_account()
        return AccountCreated(id=account.id, balance_paise=account.balance_paise)

    @app.get("/accounts/{account_id}", response_model=AccountBalance)
    def get_account(account_id: str) -> AccountBalance:
        try:
            account = repository.get_account(account_id)
        except AccountNotFound:
            raise HTTPException(status_code=404, detail="Account not found")
        return AccountBalance(id=account.id, balance_paise=account.balance_paise)

    @app.post("/accounts/{account_id}/deposits", response_model=AccountBalance)
    def deposit(account_id: str, body: DepositRequest) -> AccountBalance:
        try:
            account = repository.deposit(account_id, body.amount_paise)
        except AccountNotFound:
            raise HTTPException(status_code=404, detail="Account not found")
        return AccountBalance(id=account.id, balance_paise=account.balance_paise)

    @app.post("/transfers", response_model=TransferResponse, status_code=status.HTTP_201_CREATED)
    def transfer(body: TransferRequest, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")) -> TransferResponse:
        if idempotency_key is not None and (not idempotency_key.strip() or len(idempotency_key) > 200):
            raise HTTPException(status_code=422, detail="Idempotency-Key must contain 1 to 200 characters")
        try:
            result = repository.transfer(
                body.source_account_id, body.destination_account_id, body.amount_paise, idempotency_key
            )
        except AccountNotFound:
            raise HTTPException(status_code=404, detail="Account not found")
        except InsufficientFunds:
            raise HTTPException(status_code=409, detail="Insufficient funds")
        except InvalidTransfer as error:
            raise HTTPException(status_code=422, detail=str(error))
        except IdempotencyConflict as error:
            raise HTTPException(status_code=409, detail=str(error))
        return TransferResponse(
            id=result.id,
            source_account_id=result.source_account_id,
            destination_account_id=result.destination_account_id,
            amount_paise=result.amount_paise,
        )

    return app


app = create_app()
