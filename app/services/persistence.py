from datetime import datetime, timezone
from numbers import Real

from sqlalchemy import delete, update
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models import Client, Purchase
from app.services.dashboard import build_dashboard


def _record_id(record, key, label):
    value = record.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} sem identificador inteiro válido.")
    return value


def persist_extraction(users, carts, updated_at=None):
    if not isinstance(users, list) or not isinstance(carts, list):
        raise ValueError("A extração deve conter listas de clientes e carrinhos.")

    updated_at = updated_at or datetime.now(timezone.utc)
    users_by_id = {}
    for user in users:
        if not isinstance(user, dict):
            raise ValueError("A extração contém um cliente em formato inválido.")
        source_id = _record_id(user, "id", "Cliente")
        if source_id in users_by_id:
            raise ValueError(f"Identificador de cliente duplicado: {source_id}.")
        users_by_id[source_id] = user

    carts_by_id = {}
    for cart in carts:
        if not isinstance(cart, dict):
            raise ValueError("A extração contém um carrinho em formato inválido.")
        source_id = _record_id(cart, "id", "Carrinho")
        client_source_id = _record_id(cart, "userId", "Carrinho")
        if source_id in carts_by_id:
            raise ValueError(f"Identificador de carrinho duplicado: {source_id}.")
        if client_source_id not in users_by_id:
            raise ValueError(
                f"O carrinho {source_id} referencia um cliente inexistente."
            )
        total = cart.get("total")
        quantity = cart.get("totalQuantity")
        if isinstance(total, bool) or not isinstance(total, Real):
            raise ValueError(f"Total inválido no carrinho {source_id}.")
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValueError(f"Quantidade inválida no carrinho {source_id}.")
        carts_by_id[source_id] = (cart, client_source_id)

    dashboard = build_dashboard(users, carts)
    dashboard_clients = {
        client["source_id"]: client
        for client in dashboard["clients"]
    }

    try:
        db.session.execute(
            update(Client).where(Client.source_id.isnot(None)).values(is_active=False)
        )
        clients = {
            client.source_id: client
            for client in Client.query.filter(
                Client.source_id.in_(users_by_id) if users_by_id else False
            ).all()
        }

        for source_id in users_by_id:
            client = clients.get(source_id)
            if client is None:
                client = Client(source_id=source_id)
                db.session.add(client)
            calculated = dashboard_clients[source_id]
            client.full_name = calculated["name"][:150] or f"Cliente {source_id}"
            client.age = calculated["age"]
            client.trail = calculated["trail"]
            client.updated_at = updated_at
            client.is_active = True

        db.session.flush()
        clients = {
            client.source_id: client
            for client in Client.query.filter(
                Client.source_id.in_(users_by_id) if users_by_id else False
            ).all()
        }

        if carts_by_id:
            db.session.execute(
                delete(Purchase).where(
                    Purchase.source_id.notin_(carts_by_id)
                )
            )
        else:
            db.session.execute(delete(Purchase))

        purchases = {
            purchase.source_id: purchase
            for purchase in Purchase.query.filter(
                Purchase.source_id.in_(carts_by_id) if carts_by_id else False
            ).all()
        }
        for source_id, (cart, client_source_id) in carts_by_id.items():
            purchase = purchases.get(source_id)
            if purchase is None:
                purchase = Purchase(source_id=source_id)
                db.session.add(purchase)
            purchase.client = clients[client_source_id]
            purchase.total = float(cart["total"])
            purchase.quantity = cart["totalQuantity"]
            purchase.updated_at = updated_at

        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return {
        "clients": len(users_by_id),
        "purchases": len(carts_by_id),
        "updated_at": updated_at,
    }
