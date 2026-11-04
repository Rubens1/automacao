import os

from dotenv import load_dotenv
from flask import Flask, current_app
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

load_dotenv()

db = SQLAlchemy()


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)

    app.config["SECRET_KEY"] = os.getenv(
        "SECRET_KEY",
        "development-key"
    )

    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL",
        "sqlite:///database.sqlite"
    )

    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 1_048_576
    app.config["SCHEDULE_DAY_OF_WEEK"] = os.getenv("SCHEDULE_DAY_OF_WEEK", "mon")
    app.config["SCHEDULE_HOUR"] = int(os.getenv("SCHEDULE_HOUR", "9"))
    app.config["SCHEDULE_MINUTE"] = int(os.getenv("SCHEDULE_MINUTE", "0"))
    app.config["SCHEDULE_TIMEZONE"] = os.getenv(
        "SCHEDULE_TIMEZONE",
        "America/Sao_Paulo",
    )
    app.config["LOCAL_ONLY_MODE"] = True
    app.config["BOTMAKER_ACCESS_TOKEN"] = os.getenv("BOTMAKER_ACCESS_TOKEN", "")
    app.config["BOTMAKER_CHANNEL_ID"] = os.getenv("BOTMAKER_CHANNEL_ID", "")
    app.config["BOTMAKER_INTENT_ID"] = os.getenv("BOTMAKER_INTENT_ID", "")
    app.config["RAW_DATA_RETENTION_DAYS"] = int(
        os.getenv("RAW_DATA_RETENTION_DAYS", "30")
    )
    if test_config:
        app.config.update(test_config)

    app.jinja_env.filters["brl"] = lambda value: (
        f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    )

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)

    from app.routes import main

    app.register_blueprint(main)

    with app.app_context():
        from app import models

        _upgrade_legacy_clients_table()
        db.create_all()
        _ensure_client_source_index()

    @app.cli.command("run-scheduler")
    def run_scheduler_command():
        """Run the weekly simulation scheduler as a separate process."""
        import threading

        from app.services.scheduler import start_scheduler

        scheduler = start_scheduler(current_app._get_current_object())
        current_app.logger.info(
            "Agendador ativo: %s às %02d:%02d (%s).",
            current_app.config["SCHEDULE_DAY_OF_WEEK"],
            current_app.config["SCHEDULE_HOUR"],
            current_app.config["SCHEDULE_MINUTE"],
            current_app.config["SCHEDULE_TIMEZONE"],
        )
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            scheduler.shutdown(wait=True)

    return app


def _upgrade_legacy_clients_table():
    inspector = inspect(db.engine)
    if "clients" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("clients")}
    additions = {
        "source_id": "INTEGER",
        "age": "INTEGER",
        "trail": "VARCHAR(40)",
        "updated_at": "DATETIME",
        "is_active": "BOOLEAN NOT NULL DEFAULT 1",
    }
    for name, column_type in additions.items():
        if name not in columns:
            db.session.execute(
                text(f"ALTER TABLE clients ADD COLUMN {name} {column_type}")
            )
    db.session.commit()


def _ensure_client_source_index():
    indexes = inspect(db.engine).get_indexes("clients")
    if any(index["name"] == "uq_clients_source_id" for index in indexes):
        return

    db.session.execute(
        text("CREATE UNIQUE INDEX uq_clients_source_id ON clients (source_id)")
    )
    db.session.commit()