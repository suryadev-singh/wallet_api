from fastapi.testclient import TestClient

from app.main import create_app


def make_client(tmp_path):
    return TestClient(create_app(str(tmp_path / "test-wallet.db")))


def create_account(client):
    response = client.post("/accounts")
    assert response.status_code == 201
    return response.json()["id"]


def test_transfer_succeeds_and_updates_both_balances(tmp_path):
    client = make_client(tmp_path)
    source, destination = create_account(client), create_account(client)
    client.post(f"/accounts/{source}/deposits", json={"amount_paise": 1000})

    response = client.post("/transfers", json={
        "source_account_id": source,
        "destination_account_id": destination,
        "amount_paise": 375,
    })

    assert response.status_code == 201
    assert client.get(f"/accounts/{source}").json()["balance_paise"] == 625
    assert client.get(f"/accounts/{destination}").json()["balance_paise"] == 375


def test_transfer_without_sufficient_funds_is_refused_atomically(tmp_path):
    client = make_client(tmp_path)
    source, destination = create_account(client), create_account(client)
    client.post(f"/accounts/{source}/deposits", json={"amount_paise": 100})

    response = client.post("/transfers", json={
        "source_account_id": source,
        "destination_account_id": destination,
        "amount_paise": 101,
    })

    assert response.status_code == 409
    assert client.get(f"/accounts/{source}").json()["balance_paise"] == 100
    assert client.get(f"/accounts/{destination}").json()["balance_paise"] == 0


def test_idempotent_transfer_retry_has_one_effect(tmp_path):
    client = make_client(tmp_path)
    source, destination = create_account(client), create_account(client)
    client.post(f"/accounts/{source}/deposits", json={"amount_paise": 100})
    payload = {"source_account_id": source, "destination_account_id": destination, "amount_paise": 50}

    first = client.post("/transfers", json=payload, headers={"Idempotency-Key": "request-1"})
    retry = client.post("/transfers", json=payload, headers={"Idempotency-Key": "request-1"})

    assert first.status_code == retry.status_code == 201
    assert first.json()["id"] == retry.json()["id"]
    assert client.get(f"/accounts/{source}").json()["balance_paise"] == 50
    assert client.get(f"/accounts/{destination}").json()["balance_paise"] == 50


def test_database_survives_app_restart(tmp_path):
    database_path = str(tmp_path / "persistent-wallet.db")
    first_client = TestClient(create_app(database_path))
    account_id = create_account(first_client)
    first_client.post(f"/accounts/{account_id}/deposits", json={"amount_paise": 800})

    restarted_client = TestClient(create_app(database_path))
    assert restarted_client.get(f"/accounts/{account_id}").json()["balance_paise"] == 800
