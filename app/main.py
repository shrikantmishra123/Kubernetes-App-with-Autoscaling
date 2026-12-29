import json
import logging
import os
import socket
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"level": record.levelname, "message": record.getMessage(), "time": self.formatTime(record), **getattr(record, "fields", {})})


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("cloud_native_app")
logger.addHandler(handler)
logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
logger.propagate = False

APP_NAME = os.getenv("APP_NAME", "Cloud Native Demo")
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
MAX_WORK = max(1, int(os.getenv("MAX_WORK_ITERATIONS", "2000000")))
DEFAULT_WORK = min(500000, MAX_WORK)
WORK_SLOTS = threading.BoundedSemaphore(max(1, int(os.getenv("MAX_CONCURRENT_WORK", "2"))))
BASE_DIR = Path(__file__).resolve().parent
REQUESTS = Counter("app_http_requests_total", "HTTP responses", ["method", "route", "status"])
DURATION = Histogram("app_http_request_duration_seconds", "HTTP response duration", ["method", "route"])

app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.middleware("http")
async def metrics_and_logging(request: Request, call_next):
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        if path != "/metrics":
            REQUESTS.labels(request.method, path, str(status)).inc()
            DURATION.labels(request.method, path).observe(time.perf_counter() - started)
        logger.info("request", extra={"fields": {"method": request.method, "route": path, "status": status, "duration_ms": round((time.perf_counter() - started) * 1000, 2)}})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(BASE_DIR / "templates" / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    return {"status": "ready"}


@app.get("/api/info")
def info():
    return {"name": APP_NAME, "version": APP_VERSION, "status": "ok", "hostname": socket.gethostname(), "namespace": os.getenv("POD_NAMESPACE", "local"), "pod_ip": os.getenv("POD_IP", "unknown"), "deployment": os.getenv("DEPLOYMENT_NAME", "local")}


@app.get("/api/version")
def version():
    return {"version": APP_VERSION}


@app.get("/api/work")
def work(iterations: int = Query(default=DEFAULT_WORK, ge=1)):
    if iterations > MAX_WORK:
        raise HTTPException(status_code=400, detail=f"iterations must not exceed {MAX_WORK}")
    if not WORK_SLOTS.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="work capacity reached")
    try:
        result = 0
        for number in range(iterations):
            result = (result + number * number) % 1000000007
        return {"iterations": iterations, "result": result, "hostname": socket.gethostname()}
    finally:
        WORK_SLOTS.release()


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})