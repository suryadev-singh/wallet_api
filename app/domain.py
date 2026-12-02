from dataclasses import dataclass


@dataclass(frozen=True)
class Account:
    id: str
    balance_paise: int


@dataclass(frozen=True)
class Transfer:
    id: str
    source_account_id: str
    destination_account_id: str
    amount_paise: int


class WalletError(Exception):
    """Base class for expected wallet errors."""


class AccountNotFound(WalletError):
    pass


class InsufficientFunds(WalletError):
    pass


class InvalidTransfer(WalletError):
    pass


class IdempotencyConflict(WalletError):
    pass
