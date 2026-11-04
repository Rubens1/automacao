import json
from pathlib import Path


TRAILS = {
    "high_value": "Alto valor",
    "volume": "Compra em quantidade",
    "incentive": "Incentivo",
    "young": "Público jovem",
    "general": "Geral",
}


def latest_snapshot():
    project_root = Path(__file__).resolve().parents[2]
    raw_directory = project_root / "data" / "raw"
    if not raw_directory.is_dir():
        return None

    snapshots = []

    for folder in raw_directory.iterdir():
        if not folder.is_dir():
            continue
        for users_path in folder.glob("users_*.json"):
            suffix = users_path.stem.removeprefix("users_")
            carts_path = users_path.with_name(f"carts_{suffix}.json")
            if carts_path.is_file():
                snapshots.append((users_path, carts_path))

    if not snapshots:
        return None

    users_path, carts_path = max(
        snapshots,
        key=lambda pair: pair[0].stat().st_mtime,
    )

    with users_path.open(encoding="utf-8") as file:
        users = json.load(file)
    with carts_path.open(encoding="utf-8") as file:
        carts = json.load(file)

    if not isinstance(users, list) or not isinstance(carts, list):
        raise ValueError("Os arquivos da última extração têm formato inválido.")

    return users, carts, users_path.stat().st_mtime


def build_dashboard(users, carts):
    purchases_by_user = {}
    for cart in carts:
        user_id = cart.get("userId")
        if user_id is None:
            continue
        purchase = purchases_by_user.setdefault(user_id, {"total": 0, "quantity": 0})
        purchase["total"] += cart.get("total", 0)
        purchase["quantity"] += cart.get("totalQuantity", 0)

    clients = []
    for user in users:
        purchase = purchases_by_user.get(user.get("id"), {"total": 0, "quantity": 0})
        total = purchase["total"]
        quantity = purchase["quantity"]

        if total >= 10_000:
            trail = "high_value"
        elif quantity >= 15:
            trail = "volume"
        elif total < 1_000:
            trail = "incentive"
        elif user.get("age", 0) < 30:
            trail = "young"
        else:
            trail = "general"

        clients.append(
            {
                "name": f'{user.get("firstName", "")} {user.get("lastName", "")}'.strip(),
                "source_id": user.get("id"),
                "age": user.get("age"),
                "total": total,
                "quantity": quantity,
                "trail": trail,
            }
        )

    clients.sort(key=lambda client: client["name"].casefold())
    counts = {trail: 0 for trail in TRAILS}
    for client in clients:
        counts[client["trail"]] += 1

    return {
        "clients": clients,
        "counts": counts,
        "total_spend": sum(client["total"] for client in clients),
        "total_items": sum(client["quantity"] for client in clients),
    }
