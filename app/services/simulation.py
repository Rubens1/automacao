import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app import db
from app.models import Client, ScheduledSimulation, SimulationHistory
from app.services.botmaker import build_botmaker_snapshot
from app.services.dashboard import latest_snapshot
from app.services.persistence import persist_extraction


MESSAGES_BY_TRAIL = {
    "high_value": [
        "Olá, {nome}! Você é um dos nossos clientes especiais: a partir desta semana, tem frete grátis em todos os pedidos.",
        "{nome}, separamos produtos que combinam com suas últimas compras. Confira no app.",
        "{nome}, queremos ouvir você: responda nossa pesquisa de 1 minuto e ganhe um cupom de 10%.",
    ],
    "volume": [
        "Olá, {nome}! Pedidos acima de 20 itens têm 5% de desconto automático.",
        "{nome}, você pode agendar a entrega para o dia que preferir. Veja como no app.",
        "{nome}, monte sua lista de compras recorrentes e receba um lembrete na hora de repor.",
    ],
    "incentive": [
        "Olá, {nome}! Use o cupom BEMVINDO e ganhe 15% na próxima compra.",
        "{nome}, temos produtos a partir de R$ 9,90 com entrega rápida. Aproveite para experimentar.",
        "{nome}, seu cupom de 15% expira em 7 dias. Não deixe passar!",
    ],
    "young": [
        "E aí, {nome}! Siga a gente nas redes e veja os lançamentos antes de todo mundo.",
        "{nome}, indique um amigo e vocês dois ganham R$ 20 de desconto.",
        "{nome}, chegou a nova coleção. Dá uma olhada e conta pra gente o que achou.",
    ],
    "general": [
        "Olá, {nome}! Obrigado por comprar com a gente. Confira as novidades da semana.",
        "{nome}, ative as notificações do app para não perder nenhuma promoção.",
        "{nome}, conta pra gente como foi sua última compra respondendo uma pesquisa rápida.",
    ],
}


def daily_cycle(at=None, timezone_name="America/Sao_Paulo"):
    zone = ZoneInfo(timezone_name)
    if at is None:
        at = datetime.now(zone)
    elif at.tzinfo is None:
        at = at.replace(tzinfo=zone)
    else:
        at = at.astimezone(zone)

    return at.date().isoformat(), (at.date().toordinal() - 1) % 3


def message_for_day(trail, name, day_index):
    messages = MESSAGES_BY_TRAIL.get(trail)
    if messages is None:
        raise ValueError(f"Trilha sem mensagens configuradas: {trail}.")
    if not 0 <= day_index < len(messages):
        raise ValueError("Índice diário de mensagem inválido.")
    return messages[day_index].replace("{nome}", name)


def simulate_daily_campaign(at=None, timezone_name="America/Sao_Paulo"):
    cycle_key, message_index = daily_cycle(at, timezone_name)
    has_persisted_clients = Client.query.filter(
        Client.source_id.isnot(None)
    ).first()
    if has_persisted_clients is None:
        snapshot = latest_snapshot()
        if snapshot:
            persist_extraction(
                snapshot[0],
                snapshot[1],
                datetime.fromtimestamp(snapshot[2], timezone.utc),
            )

    clients = Client.query.filter_by(is_active=True).filter(
        Client.source_id.isnot(None),
        Client.trail.isnot(None),
    ).order_by(Client.id).all()

    if not clients:
        return {"created": 0, "cycle_key": cycle_key, "items": []}

    existing_client_ids = {
        row[0]
        for row in db.session.query(ScheduledSimulation.client_id)
        .filter(ScheduledSimulation.cycle_key == cycle_key)
        .all()
    }
    new_clients = [
        client for client in clients
        if client.id not in existing_client_ids
    ]

    if not new_clients:
        return {"created": 0, "cycle_key": cycle_key, "items": []}

    history_entries = []
    try:
        for client in new_clients:
            message = message_for_day(
                client.trail,
                client.full_name,
                message_index,
            )
            history = SimulationHistory(
                client_name=client.full_name,
                trail=client.trail,
                message=message,
                request_snapshot=json.dumps(
                    build_botmaker_snapshot(
                        message,
                        current_app.config["BOTMAKER_CHANNEL_ID"],
                        current_app.config["BOTMAKER_INTENT_ID"],
                        current_app.config["BOTMAKER_ACCESS_TOKEN"],
                    ),
                    ensure_ascii=False,
                ),
            )
            db.session.add(history)
            db.session.flush()
            db.session.add(
                ScheduledSimulation(
                    client_id=client.id,
                    cycle_key=cycle_key,
                    simulation_history_id=history.id,
                )
            )
            history_entries.append(history)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        already_scheduled = {
            row[0]
            for row in db.session.query(ScheduledSimulation.client_id)
            .filter(
                ScheduledSimulation.cycle_key == cycle_key,
                ScheduledSimulation.client_id.in_(
                    [client.id for client in new_clients]
                ),
            )
            .all()
        }
        if already_scheduled == {client.id for client in new_clients}:
            return {"created": 0, "cycle_key": cycle_key, "items": []}
        raise

    return {
        "created": len(history_entries),
        "cycle_key": cycle_key,
        "items": [entry.to_dict() for entry in history_entries],
    }
