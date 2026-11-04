import json
import os
from datetime import datetime, timedelta

import pytest
import requests

from app.services.extraction import (
    ExtractionError,
    fetch_data,
    minimize_data,
    prune_raw_data,
    save_raw_data,
)


def test_minimize_data_keeps_only_fields_needed_by_the_app():
    users = minimize_data(
        [
            {
                "id": 7,
                "firstName": "Ana",
                "lastName": "Cliente",
                "age": 31,
                "email": "not-retained@example.test",
                "password": "not-retained",
            }
        ],
        "users",
    )
    carts = minimize_data(
        [
            {
                "id": 9,
                "userId": 7,
                "total": 125,
                "totalQuantity": 2,
                "products": [{"title": "not-retained"}],
            }
        ],
        "carts",
    )

    assert users == [{"id": 7, "firstName": "Ana", "lastName": "Cliente", "age": 31}]
    assert carts == [{"id": 9, "userId": 7, "total": 125, "totalQuantity": 2}]


def test_minimize_data_rejects_unknown_datasets_and_invalid_payloads():
    with pytest.raises(ValueError, match="não permitido"):
        minimize_data([], "secrets")
    with pytest.raises(ValueError, match="lista de objetos"):
        minimize_data({"users": []}, "users")


def test_save_raw_data_persists_only_minimized_fields(tmp_path):
    path = save_raw_data(
        [
            {
                "id": 7,
                "firstName": "Ana",
                "lastName": "Cliente",
                "age": 31,
                "email": "not-retained@example.test",
            }
        ],
        "users",
        datetime(2026, 11, 2, 9),
        raw_directory=tmp_path,
    )

    assert json.loads(path.read_text(encoding="utf-8")) == [
        {"id": 7, "firstName": "Ana", "lastName": "Cliente", "age": 31}
    ]


def test_fetch_data_uses_all_records_and_translates_request_errors(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"users": [{"id": 1}]}

    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params, timeout))
        return Response()

    monkeypatch.setattr("app.services.extraction.requests.get", fake_get)

    assert fetch_data("users") == [{"id": 1}]
    assert calls == [("https://dummyjson.com/users", {"limit": 0}, 30)]

    def failed_get(*args, **kwargs):
        raise requests.Timeout("timeout")

    monkeypatch.setattr("app.services.extraction.requests.get", failed_get)
    with pytest.raises(ExtractionError, match="Erro ao consultar users"):
        fetch_data("users")

    class InvalidResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"items": []}

    monkeypatch.setattr(
        "app.services.extraction.requests.get",
        lambda *args, **kwargs: InvalidResponse(),
    )
    with pytest.raises(ExtractionError, match="Resposta inválida"):
        fetch_data("users")


def test_prune_raw_data_removes_only_expired_snapshot_files(tmp_path):
    raw_directory = tmp_path / "raw"
    old_folder = raw_directory / "2025-01-01"
    recent_folder = raw_directory / "2026-10-30"
    old_folder.mkdir(parents=True)
    recent_folder.mkdir()
    expired = old_folder / "users_old.json"
    recent = recent_folder / "users_recent.json"
    unrelated = old_folder / "notes.json"
    for path in (expired, recent, unrelated):
        path.write_text("{}", encoding="utf-8")

    now = datetime(2026, 11, 2, 12)
    old_timestamp = (now - timedelta(days=40)).timestamp()
    recent_timestamp = (now - timedelta(days=2)).timestamp()
    expired.touch()
    recent.touch()
    unrelated.touch()
    os.utime(expired, (old_timestamp, old_timestamp))
    os.utime(recent, (recent_timestamp, recent_timestamp))
    os.utime(unrelated, (old_timestamp, old_timestamp))

    removed = prune_raw_data(raw_directory, retention_days=30, now=now)

    assert removed == 1
    assert not expired.exists()
    assert recent.exists()
    assert unrelated.exists()
