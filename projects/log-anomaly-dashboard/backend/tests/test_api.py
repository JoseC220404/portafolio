from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert set(body["levels"]) == {"entity", "global"}
    assert body["alerts_per_day"] == 10
    assert body["dataset_start"] < body["dataset_end"]


def test_metrics_topk_y_evaluacion(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    body = response.json()
    assert body["alerts_per_day"] == 10
    assert body["n_events"] == 90_351
    assert body["date_range"]["days"] == 7
    assert body["evaluation"] is not None
    assert set(body["levels"]) == {"entity", "global"}
    assert "path_scan" in body["scenarios"]

    for level in body["levels"].values():
        assert level["n_windows"] > 0
        assert level["n_alerts_topk"] > 0
        assert level["alerts_per_day_actual"] <= 10.0
        assert level["threshold"] > 0
        assert level["n_features"] in (24, 28)
        assert level["daily_alert_counts"]
        assert all(0 < day["alerts"] <= 10 for day in level["daily_alert_counts"])
        assert set(level["scenarios_detected_topk"]) <= set(level["scenarios"])

    entity = body["levels"]["entity"]
    assert len(entity["scenarios"]) == 6
    assert len(entity["scenarios_detected_topk"]) == 6


def test_serie_global_topk_por_dia(client):
    body = client.get("/series").json()
    assert body["count"] == len(body["items"]) > 9_000
    assert body["alerts_per_day"] == 10
    starts = [item["window_start"] for item in body["items"]]
    assert starts == sorted(starts)
    assert any(item["is_alert"] for item in body["items"])

    per_day: dict[str, int] = {}
    for item in body["items"]:
        if item["is_alert"]:
            day = item["window_start"][:10]
            per_day[day] = per_day.get(day, 0) + 1
    assert per_day
    assert all(count <= 10 for count in per_day.values())

    for item in body["items"]:
        assert isinstance(item["score"], float)
        assert item["daily_rank"] >= 1


def test_anomalias_filtros_y_paginacion(client):
    default = client.get("/anomalies").json()
    assert default["total"] > 0
    assert default["items"]
    assert all(item["is_alert"] for item in default["items"])
    assert all(item["level"] == "entity" for item in default["items"])
    assert all(len(item["top_features"]) == 3 for item in default["items"])

    static = client.get(
        "/anomalies", params={"level": "entity", "static_only": True, "limit": 200}
    ).json()
    assert static["total"] > 0
    assert all(item["static_alert"] for item in static["items"])

    page = client.get(
        "/anomalies", params={"level": "entity", "limit": 5, "offset": 5}
    ).json()
    assert page["limit"] == 5 and page["offset"] == 5
    assert len(page["items"]) == 5
    assert {item["window_id"] for item in page["items"]}.isdisjoint(
        {item["window_id"] for item in default["items"][:5]}
    )

    scenario = client.get(
        "/anomalies", params={"level": "entity", "scenario": "path_scan"}
    ).json()
    assert scenario["total"] > 0
    assert all(item["level"] == "entity" for item in scenario["items"])
    assert all("path_scan" in item["ground_truth"]["kinds"] for item in scenario["items"])

    by_time = client.get(
        "/anomalies",
        params={"level": "global", "sort": "time", "limit": 20},
    ).json()
    starts = [item["window_start"] for item in by_time["items"]]
    assert starts == sorted(starts, reverse=True)

    filtered = client.get(
        "/anomalies",
        params={"level": "both", "start": "2026-01-11T00:00:00", "limit": 100},
    ).json()
    assert filtered["total"] > 0
    assert all(item["window_start"] >= "2026-01-11T00:00:00" for item in filtered["items"])

    no_explain = client.get(
        "/anomalies", params={"level": "entity", "limit": 3, "explain": False}
    ).json()
    assert all(item["top_features"] == [] for item in no_explain["items"])


def test_detalle_con_explicacion_y_enlaces(client):
    listing = client.get("/anomalies", params={"limit": 1}).json()
    window_id = listing["items"][0]["window_id"]
    response = client.get(f"/anomalies/{quote(window_id, safe='')}")
    assert response.status_code == 200
    body = response.json()
    assert body["window_id"] == window_id
    assert len(body["top_features"]) == 5
    assert body["features"]
    assert body["request_count"] == len(body["linked_requests"]) > 0
    assert body["window_end"] > body["window_start"]
    assert body["linked_requests"][0]["request_id"].startswith("req-")
    assert body["linked_requests"][0]["scenario"] != "nan"


def test_detalle_inexistente(client):
    response = client.get("/anomalies/no-existe")
    assert response.status_code == 404


def test_cors(client):
    response = client.options(
        "/anomalies",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers["access-control-allow-origin"] == "*"
