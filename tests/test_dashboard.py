from app.services.dashboard import build_dashboard


def test_build_dashboard_applies_trail_priority_and_aggregates_carts():
    users = [
        {"id": 1, "firstName": "Ana", "lastName": "Alto", "age": 20},
        {"id": 2, "firstName": "Bia", "lastName": "Volume", "age": 29},
        {"id": 3, "firstName": "Caio", "lastName": "Incentivo", "age": 40},
        {"id": 4, "firstName": "Duda", "lastName": "Jovem", "age": 29},
        {"id": 5, "firstName": "Eli", "lastName": "Geral", "age": 30},
        {"id": 6, "firstName": "Fê", "lastName": "Sem compra", "age": 35},
    ]
    carts = [
        {"userId": 1, "total": 10_000, "totalQuantity": 2},
        {"userId": 2, "total": 1_000, "totalQuantity": 10},
        {"userId": 2, "total": 0, "totalQuantity": 5},
        {"userId": 3, "total": 999.99, "totalQuantity": 14},
        {"userId": 4, "total": 1_000, "totalQuantity": 14},
        {"userId": 5, "total": 1_000, "totalQuantity": 14},
    ]

    dashboard = build_dashboard(users, carts)
    clients = {client["name"]: client for client in dashboard["clients"]}

    assert clients["Ana Alto"]["trail"] == "high_value"
    assert clients["Bia Volume"]["trail"] == "volume"
    assert clients["Bia Volume"]["quantity"] == 15
    assert clients["Caio Incentivo"]["trail"] == "incentive"
    assert clients["Duda Jovem"]["trail"] == "young"
    assert clients["Eli Geral"]["trail"] == "general"
    assert clients["Fê Sem compra"]["trail"] == "incentive"
    assert dashboard["counts"] == {
        "high_value": 1,
        "volume": 1,
        "incentive": 2,
        "young": 1,
        "general": 1,
    }
    assert dashboard["total_spend"] == 13_999.99
    assert dashboard["total_items"] == 59
