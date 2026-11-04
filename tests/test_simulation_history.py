import pytest

from app import create_app, db


@pytest.fixture
def client():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
        }
    )
    with app.app_context():
        db.create_all()

    with app.test_client() as test_client:
        yield test_client

    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_post_and_get_simulation_history_redacts_credentials(client):
    response = client.post(
        "/api/simulations",
        json={
            "simulations": [
                {
                    "client_name": "Ana Cliente",
                    "trail": "high_value",
                    "message": "Olá, Ana!",
                    "request": {
                        "method": "POST",
                        "headers": {
                            "Authorization": "Bearer do-not-store",
                            "Content-Type": "application/json",
                            "access-token": "do-not-store",
                        },
                        "body": {"message": "Olá, Ana!"},
                    },
                }
            ]
        },
    )

    assert response.status_code == 201
    assert response.json["created"] == 1
    assert response.json["items"][0]["status"] == "simulated"
    assert response.json["items"][0]["request"]["headers"]["Authorization"] == "[REDACTED]"
    assert response.json["items"][0]["request"]["headers"]["access-token"] == "[REDACTED]"
    assert "do-not-store" not in response.get_data(as_text=True)
    assert response.json["items"][0]["simulated_at"].endswith("+00:00")

    history = client.get("/api/simulations?limit=10&offset=0")
    assert history.status_code == 200
    assert history.json["total"] == 1
    assert history.json["items"][0]["client_name"] == "Ana Cliente"
    assert history.json["items"][0]["message"] == "Olá, Ana!"


def test_post_rejects_invalid_simulation(client):
    response = client.post(
        "/api/simulations",
        json={
            "simulations": [
                {
                    "client_name": "Ana Cliente",
                    "trail": "unknown",
                    "message": "Olá, Ana!",
                }
            ]
        },
    )

    assert response.status_code == 400
    assert "Trilha inválida" in response.json["error"]
    assert client.get("/api/simulations").json["total"] == 0


def test_get_validates_pagination(client):
    response = client.get("/api/simulations?limit=1000&offset=0")

    assert response.status_code == 400


@pytest.mark.parametrize("path", ["/extract", "/api/simulations", "/api/simulations/today"])
def test_mutations_are_restricted_to_local_requests(client, path):
    response = client.post(
        path,
        json={"simulations": []},
        headers={"Host": "localhost"},
        environ_base={"REMOTE_ADDR": "192.0.2.15"},
    )

    assert response.status_code == 403
    assert "restrita ao ambiente local" in response.json["error"]


def test_application_pages_are_restricted_to_local_requests(client):
    response = client.get(
        "/",
        headers={"Host": "localhost"},
        environ_base={"REMOTE_ADDR": "192.0.2.15"},
    )

    assert response.status_code == 403


def test_mutations_reject_cross_origin_requests(client):
    response = client.post(
        "/api/simulations/today",
        headers={
            "Host": "localhost",
            "Origin": "https://attacker.example",
        },
    )

    assert response.status_code == 403
    assert "Origem inválida" in response.json["error"]


def test_dashboard_displays_simulation_history_section(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Hist\xc3\xb3rico de simula\xc3\xa7\xc3\xb5es" in response.data
    assert b"Simular envios de hoje" in response.data


def test_today_simulation_endpoint_returns_daily_cycle(client, monkeypatch):
    monkeypatch.setattr("app.services.simulation.latest_snapshot", lambda: None)
    response = client.post("/api/simulations/today")

    assert response.status_code == 200
    assert response.json["created"] == 0
    assert len(response.json["cycle_key"]) == 10
