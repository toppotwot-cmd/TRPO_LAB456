"""Render entry point for a separate teaching database."""
import os
import secrets
from pathlib import Path
import uvicorn
from fastapi.responses import JSONResponse
from api import connect
from app import app

KEY = os.environ["DEMO_KEY"]
if len(KEY) < 24 or not os.environ.get("DATABASE_URL"):
    raise RuntimeError("Set DATABASE_URL and a strong DEMO_KEY")


def initialize():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(2520005)")
        if not db.execute("SELECT to_regclass('brilliant.products') AS t").fetchone()["t"]:
            for filename in ("01_schema.sql", "02_seed.sql"):
                db.execute((Path("sql") / filename).read_text(encoding="utf-8"))
            print("Brilliant: schema and seed loaded", flush=True)


def public(method, path):
    return method == "GET" and (
        path in {"/", "/docs", "/redoc", "/openapi.json", "/openapi.yaml",
                 "/health", "/api/v1/products", "/api/v1/categories",
                 "/api/v1/product-statuses"}
        or path.startswith("/api/v1/products/")
    )


@app.middleware("http")
async def cloud_access(request, call_next):
    if not public(request.method, request.url.path) or "X-User-Id" in request.headers:
        if not secrets.compare_digest(request.headers.get("X-Demo-Key", "").encode(), KEY.encode()):
            return JSONResponse({"error": {"code": "DEMO_KEY_REQUIRED",
                "message": "Private demo operation", "details": []}}, 403)
    return await call_next(request)


@app.get("/health", include_in_schema=False)
def health():
    with connect() as db:
        return db.execute("""SELECT 'ok' AS status, 'PostgreSQL' AS database,
                 COUNT(*) AS products FROM brilliant.products""").fetchone()


schema = app.openapi()
schema["components"]["securitySchemes"] = {
    "DemoKey": {"type": "apiKey", "in": "header", "name": "X-Demo-Key"}
}
for path, methods in schema["paths"].items():
    for method, operation in methods.items():
        if not public(method.upper(), path):
            operation["security"] = [{"DemoKey": []}]

if __name__ == "__main__":
    initialize()
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
