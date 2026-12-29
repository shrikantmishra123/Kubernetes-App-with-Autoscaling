from fastapi.testclient import TestClient

from app.main import MAX_WORK, app

client = TestClient(app)


def test_health_and_readiness():
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}


def test_info_and_version():
    info = client.get("/api/info").json()
    assert info["hostname"]
    assert info["version"] == client.get("/api/version").json()["version"]
    assert client.get("/").status_code == 200


def test_work_is_bounded():
    assert client.get("/api/work?iterations=10").json()["iterations"] == 10
    assert client.get(f"/api/work?iterations={MAX_WORK + 1}").status_code == 400
    assert client.get("/api/work?iterations=0").status_code == 422


def test_metrics_include_requests():
    client.get("/health")
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert 'app_http_requests_total{method="GET",route="/health",status="200"}' in metrics.text