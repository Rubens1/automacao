import ipaddress
import json
from datetime import datetime
from urllib.parse import urlsplit

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models import SimulationHistory
from app.services.dashboard import TRAILS, build_dashboard, latest_snapshot
from app.services.extraction import ExtractionError, extract_all
from app.services.persistence import persist_extraction
from app.services.simulation import simulate_daily_campaign

main = Blueprint("main", __name__)

SENSITIVE_REQUEST_KEYS = {"authorization", "access_token", "token", "client_secret"}
LOCAL_MUTATION_PATHS = {"/extract", "/api/simulations", "/api/simulations/today"}


## função para restringir a aplicação ao ambiente local
@main.before_app_request
def restrict_application_to_local_requests():
    if not current_app.config["LOCAL_ONLY_MODE"]:
        return None

    try:
        remote_is_local = ipaddress.ip_address(request.remote_addr).is_loopback
        host = urlsplit(f"//{request.host}").hostname
    except (TypeError, ValueError):
        remote_is_local = False
        host = None

    if not remote_is_local or host not in {"localhost", "127.0.0.1", "::1"}:
        return jsonify(error="A aplicação está restrita ao ambiente local."), 403

    is_mutation = (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and request.path in LOCAL_MUTATION_PATHS
    )
    if not is_mutation:
        return None

    origin = request.headers.get("Origin")
    referer = request.headers.get("Referer")
    for source in (origin, referer):
        if source and urlsplit(source).netloc.casefold() != request.host.casefold():
            return jsonify(error="Origem inválida para uma operação de alteração."), 403

    return None


## função para redigir dados sensíveis
def redact_secrets(value):
    if isinstance(value, dict):
        return {
            key: (
                "[REDACTED]"
                if key.casefold().replace("-", "_") in SENSITIVE_REQUEST_KEYS
                else redact_secrets(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


## rotas da aplicação
@main.route("/")
def index():
    snapshot = latest_snapshot()
    dashboard = build_dashboard(*snapshot[:2]) if snapshot else None
    extracted_at = (
        datetime.fromtimestamp(snapshot[2]).astimezone()
        if snapshot
        else None
    )
    return render_template(
        "dashboard.html",
        dashboard=dashboard,
        trails=TRAILS,
        extracted_at=extracted_at,
        history_count=SimulationHistory.query.count(),
    )


## rotas da API simulador
@main.route("/api/simulations", methods=["GET", "POST"])
def simulations():
    if request.method == "GET":
        try:
            limit = int(request.args.get("limit", 50))
            offset = int(request.args.get("offset", 0))
        except ValueError:
            return jsonify(error="limit e offset devem ser números inteiros."), 400

        if not 1 <= limit <= 100 or offset < 0:
            return jsonify(error="Use limit entre 1 e 100 e offset maior ou igual a 0."), 400

        query = SimulationHistory.query.order_by(
            SimulationHistory.simulated_at.desc(),
            SimulationHistory.id.desc(),
        )
        total = query.count()
        entries = query.offset(offset).limit(limit).all()
        return jsonify(
            items=[entry.to_dict() for entry in entries],
            total=total,
            limit=limit,
            offset=offset,
        )

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("simulations"), list):
        return jsonify(error="Envie um objeto JSON com uma lista 'simulations'."), 400

    records = payload["simulations"]
    if not records or len(records) > 500:
        return jsonify(error="A lista deve conter entre 1 e 500 simulações."), 400

    validated = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            return jsonify(error=f"A simulação {index + 1} deve ser um objeto."), 400

        client_name = record.get("client_name")
        trail = record.get("trail")
        message = record.get("message")
        if not isinstance(client_name, str) or not client_name.strip() or len(client_name) > 150:
            return jsonify(error=f"Nome inválido na simulação {index + 1}."), 400
        if not isinstance(trail, str) or trail not in TRAILS:
            return jsonify(error=f"Trilha inválida na simulação {index + 1}."), 400
        if not isinstance(message, str) or not message.strip() or len(message) > 2000:
            return jsonify(error=f"Mensagem inválida na simulação {index + 1}."), 400

        request_snapshot = record.get("request")
        if request_snapshot is not None and not isinstance(request_snapshot, dict):
            return jsonify(error=f"'request' deve ser um objeto na simulação {index + 1}."), 400

        validated.append(
            SimulationHistory(
                client_name=client_name.strip(),
                trail=trail,
                message=message.strip(),
                request_snapshot=(
                    json.dumps(redact_secrets(request_snapshot), ensure_ascii=False)
                    if request_snapshot is not None
                    else None
                ),
            )
        )

    try:
        db.session.add_all(validated)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Falha ao persistir o histórico de simulações.")
        return jsonify(error="Não foi possível salvar as simulações."), 500

    return jsonify(
        created=len(validated),
        items=[entry.to_dict() for entry in validated],
    ), 201


## rotas de extração e simulação semanal
@main.post("/extract")
def extract():
    try:
        result = extract_all(
            retention_days=current_app.config["RAW_DATA_RETENTION_DAYS"],
        )
    except (ExtractionError, OSError, ValueError) as error:
        flash(f"Não foi possível concluir a extração: {error}", "error")
        return redirect(url_for("main.index"))

    try:
        persisted = persist_extraction(result["users"], result["carts"])
    except ValueError as error:
        flash(f"Os dados foram extraídos, mas não puderam ser persistidos: {error}", "error")
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Falha ao persistir os dados tratados da extração.")
        flash("Os dados foram extraídos, mas não puderam ser persistidos no banco.", "error")
    else:
        flash(
            f'Extração concluída: {persisted["clients"]} clientes e '
            f'{persisted["purchases"]} compras persistidos no banco.',
            "success",
        )
    return redirect(url_for("main.index"))


## rota de simulação do dia
@main.post("/api/simulations/today")
def simulate_today():
    try:
        result = simulate_daily_campaign(
            timezone_name=current_app.config["SCHEDULE_TIMEZONE"],
        )
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Falha ao registrar as simulações de hoje.")
        return jsonify(error="Não foi possível registrar as simulações de hoje."), 500

    return jsonify(result)
