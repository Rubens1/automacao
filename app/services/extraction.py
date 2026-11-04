import json
from datetime import datetime, timedelta
from pathlib import Path

import requests


BASE_URL = "https://dummyjson.com"
RAW_FIELDS = {
    "users": ("id", "firstName", "lastName", "age"),
    "carts": ("id", "userId", "total", "totalQuantity"),
}


def minimize_data(data, dataset):
    fields = RAW_FIELDS.get(dataset)
    if fields is None:
        raise ValueError(f"Tipo de arquivo bruto não permitido: {dataset}.")
    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise ValueError(f"Os dados de {dataset} devem ser uma lista de objetos.")
    return [
        {key: item[key] for key in fields if key in item}
        for item in data
    ]


class ExtractionError(Exception):
    """Falha esperada ao consultar ou interpretar a API de origem."""


def fetch_data(endpoint):
    """
    Busca todos os registros de um endpoint da DummyJSON.
    """

    if endpoint not in RAW_FIELDS:
        raise ExtractionError(f"Endpoint de extração não permitido: {endpoint}.")

    url = f"{BASE_URL}/{endpoint}"

    try:
        response = requests.get(
            url,
            params={"limit": 0},
            timeout=30
        )

        response.raise_for_status()

        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get(endpoint), list):
            raise ExtractionError(f"Resposta inválida da API {endpoint}: lista ausente.")
        return data[endpoint]

    except requests.RequestException as error:
        raise ExtractionError(f"Erro ao consultar {endpoint}: {error}") from error

    except (ValueError, KeyError) as error:
        raise ExtractionError(f"Resposta inválida da API {endpoint}: {error}") from error


def save_raw_data(data, filename, timestamp, raw_directory=None):
    """
    Salva os dados brutos em JSON.
    """

    date_folder = timestamp.strftime("%Y-%m-%d")

    directory = (
        Path(raw_directory)
        if raw_directory is not None
        else Path(__file__).resolve().parents[2] / "data" / "raw"
    ) / date_folder

    directory.mkdir(parents=True, exist_ok=True)

    file_path = directory / f"{filename}_{timestamp.strftime('%H%M%S_%f')}.json"
    minimized_data = minimize_data(data, filename)

    with open(file_path, "x", encoding="utf-8") as file:
        json.dump(
            minimized_data,
            file,
            ensure_ascii=False,
            indent=4
        )

    return file_path


def prune_raw_data(raw_directory, retention_days=30, now=None):
    if retention_days < 1:
        raise ValueError("A retenção dos arquivos brutos deve ser de pelo menos 1 dia.")

    raw_directory = Path(raw_directory)
    if not raw_directory.is_dir():
        return 0

    cutoff = (now or datetime.now()).timestamp() - timedelta(days=retention_days).total_seconds()
    removed = 0
    for folder in raw_directory.iterdir():
        if not folder.is_dir():
            continue
        try:
            datetime.strptime(folder.name, "%Y-%m-%d")
        except ValueError:
            continue
        for pattern in ("users_*.json", "carts_*.json"):
            for file_path in folder.glob(pattern):
                if file_path.is_file() and file_path.stat().st_mtime < cutoff:
                    file_path.unlink()
                    removed += 1
    return removed


def extract_all(retention_days=30):
    """
    Executa a extração completa dos clientes e carrinhos.
    """

    timestamp = datetime.now()

    users = fetch_data("users")
    carts = fetch_data("carts")

    users_path = save_raw_data(users, "users", timestamp)
    carts_path = save_raw_data(carts, "carts", timestamp)
    project_root = Path(__file__).resolve().parents[2]
    prune_raw_data(project_root / "data" / "raw", retention_days)

    print("\nExtração concluída!")

    print(f"Clientes encontrados: {len(users)}")
    print(f"Carrinhos encontrados: {len(carts)}")

    print(f"\nArquivo minimizado de clientes: {users_path}")
    print(f"Arquivo minimizado de carrinhos: {carts_path}")

    return {
        "users": users,
        "carts": carts
    }


if __name__ == "__main__":
    extract_all()