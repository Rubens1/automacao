from datetime import datetime
from datetime import timezone
import sqlite3
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import inspect

from app import create_app, db
from app.models import Client, Purchase, ScheduledSimulation, SimulationHistory
from app.services.persistence import persist_extraction
from app.services.scheduler import start_scheduler
from app.services.simulation import simulate_daily_campaign


@pytest.fixture
def app():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
        }
    )
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def test_persist_extraction_updates_clients_and_purchases_idempotently(app):
    users = [
        {"id": 15, "firstName": "Ana", "lastName": "Cliente", "age": 35},
    ]
    carts = [
        {"id": 102, "userId": 15, "total": 1200, "totalQuantity": 2},
    ]

    with app.app_context():
        first_update = datetime(2026, 11, 1, tzinfo=ZoneInfo("UTC"))
        persist_extraction(users, carts, first_update)
        carts[0]["total"] = 10_000
        second_update = datetime(2026, 11, 2, tzinfo=ZoneInfo("UTC"))
        persist_extraction(users, carts, second_update)

        assert Client.query.count() == 1
        assert Purchase.query.count() == 1
        client = Client.query.one()
        purchase = Purchase.query.one()
        assert client.source_id == 15
        assert client.full_name == "Ana Cliente"
        assert client.trail == "high_value"
        assert client.updated_at.replace(tzinfo=timezone.utc) == second_update
        assert purchase.source_id == 102
        assert purchase.total == 10_000
        assert purchase.quantity == 2
        assert purchase.updated_at.replace(tzinfo=timezone.utc) == second_update


def test_extraction_route_persists_treated_data(app, monkeypatch):
    monkeypatch.setattr(
        "app.routes.extract_all",
        lambda **kwargs: {
            "users": [
                {"id": 15, "firstName": "Ana", "lastName": "Cliente", "age": 35},
            ],
            "carts": [
                {"id": 102, "userId": 15, "total": 1200, "totalQuantity": 2},
            ],
        },
    )

    with app.test_client() as test_client:
        response = test_client.post("/extract")

    assert response.status_code == 302
    with app.app_context():
        assert Client.query.filter_by(source_id=15, trail="general").count() == 1
        assert Purchase.query.filter_by(source_id=102, total=1200).count() == 1


def test_daily_simulations_rotate_and_do_not_duplicate_a_day(app):
    users = [
        {"id": 15, "firstName": "Ana", "lastName": "Cliente", "age": 35},
    ]
    carts = [
        {"id": 102, "userId": 15, "total": 10_000, "totalQuantity": 2},
    ]
    day_1 = datetime(2026, 11, 2, 9, tzinfo=ZoneInfo("America/Sao_Paulo"))
    day_2 = datetime(2026, 11, 3, 9, tzinfo=ZoneInfo("America/Sao_Paulo"))

    with app.app_context():
        app.config["BOTMAKER_ACCESS_TOKEN"] = "unit-test-secret"
        app.config["BOTMAKER_CHANNEL_ID"] = "demo-channel"
        app.config["BOTMAKER_INTENT_ID"] = "demo-intent"
        persist_extraction(users, carts)
        first_run = simulate_daily_campaign(day_1)
        duplicate_run = simulate_daily_campaign(day_1)
        next_day_run = simulate_daily_campaign(day_2)

        assert first_run["created"] == 1
        request_snapshot = first_run["items"][0]["request"]
        assert request_snapshot["method"] == "POST"
        assert request_snapshot["url"] == (
            "https://api.botmaker.com/v2.0/chats-actions/trigger-intent"
        )
        assert request_snapshot["headers"]["access-token"] == "[REDACTED]"
        assert request_snapshot["body"]["chat"] == {
            "channelId": "demo-channel",
            "contactId": "{{BOTMAKER_CONTACT_ID}}",
        }
        assert request_snapshot["body"]["intentIdOrName"] == "demo-intent"
        assert request_snapshot["body"]["variables"]["campaign_message"] == (
            first_run["items"][0]["message"]
        )
        assert "unit-test-secret" not in str(request_snapshot)
        assert duplicate_run["created"] == 0
        assert next_day_run["created"] == 1
        assert first_run["cycle_key"] == "2026-11-02"
        assert next_day_run["cycle_key"] == "2026-11-03"
        assert first_run["items"][0]["message"] != next_day_run["items"][0]["message"]
        assert SimulationHistory.query.count() == 2
        assert ScheduledSimulation.query.count() == 2


def test_daily_simulation_never_performs_http_requests(app, monkeypatch):
    def reject_request(*args, **kwargs):
        pytest.fail("A simulação não deve executar chamadas HTTP.")

    monkeypatch.setattr("requests.sessions.Session.request", reject_request)
    with app.app_context():
        persist_extraction(
            [{"id": 1, "firstName": "Ana", "lastName": "Cliente", "age": 35}],
            [{"id": 1, "userId": 1, "total": 12_000, "totalQuantity": 2}],
        )
        result = simulate_daily_campaign(
            datetime(2026, 11, 2, 9, tzinfo=ZoneInfo("America/Sao_Paulo"))
        )

        assert result["created"] == 1


def test_daily_simulation_imports_existing_snapshot_once(app, monkeypatch):
    snapshot = (
        [{"id": 15, "firstName": "Ana", "lastName": "Cliente", "age": 35}],
        [{"id": 102, "userId": 15, "total": 10_000, "totalQuantity": 2}],
        datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp(),
    )
    monkeypatch.setattr("app.services.simulation.latest_snapshot", lambda: snapshot)
    cycle_time = datetime(2026, 11, 2, 9, tzinfo=ZoneInfo("America/Sao_Paulo"))

    with app.app_context():
        result = simulate_daily_campaign(cycle_time)

        assert result["created"] == 1
        assert Client.query.filter_by(source_id=15).count() == 1
        assert Purchase.query.filter_by(source_id=102).count() == 1


def test_scheduler_uses_configured_weekday_time_and_timezone(app):
    scheduler = start_scheduler(app)
    try:
        job = scheduler.get_job("weekly-simulation")

        assert job.trigger.fields[4].name == "day_of_week"
        assert str(job.trigger.fields[4]) == "mon"
        assert job.trigger.fields[5].name == "hour"
        assert str(job.trigger.fields[5]) == "9"
        assert job.trigger.fields[6].name == "minute"
        assert str(job.trigger.fields[6]) == "0"
        assert str(job.trigger.timezone) == "America/Sao_Paulo"
    finally:
        scheduler.shutdown(wait=True)


def test_existing_client_table_is_migrated_without_losing_rows(tmp_path):
    database_path = tmp_path / "legacy.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE clients (id INTEGER PRIMARY KEY, full_name VARCHAR(150) NOT NULL)"
        )
        connection.execute(
            "INSERT INTO clients (full_name) VALUES ('Cliente legado')"
        )

    migrated_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
        }
    )
    with migrated_app.app_context():
        legacy_client = Client.query.one()
        assert legacy_client.full_name == "Cliente legado"
        assert legacy_client.source_id is None
        assert legacy_client.is_active is True
        assert Purchase.query.count() == 0
        assert any(
            index["name"] == "uq_clients_source_id"
            for index in inspect(db.engine).get_indexes("clients")
        )

        db.session.remove()
        db.drop_all()
