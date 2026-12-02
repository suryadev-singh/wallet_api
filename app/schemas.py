from pydantic import BaseModel, ConfigDict, Field


class AccountCreated(BaseModel):
    id: str
    balance_paise: int


class AccountBalance(BaseModel):
    id: str
    balance_paise: int


class DepositRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_paise: int = Field(gt=0)


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_account_id: str = Field(min_length=1)
    destination_account_id: str = Field(min_length=1)
    amount_paise: int = Field(gt=0)


class TransferResponse(BaseModel):
    id: str
    source_account_id: str
    destination_account_id: str
    amount_paise: int
