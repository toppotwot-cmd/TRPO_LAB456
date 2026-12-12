import os, re, time, logging, json, yaml, psycopg
from collections import defaultdict, deque
from pathlib import Path
from uuid import UUID
from jsonschema import Draft202012Validator, FormatChecker
from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, FileResponse
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool
from psycopg.rows import dict_row
from store import Error, check, process
from errors import ERRORS

spec = yaml.safe_load(
    Path(__file__).with_name("openapi.yaml").read_text(encoding="utf8")
)


def connect():
    return psycopg.connect(
        os.environ.get(
            "DATABASE_URL", "postgresql://postgres:postgres@localhost/brilliant"
        ),
        row_factory=dict_row,
        options="-c search_path=brilliant -c timezone=Europe/Minsk",
    )


def fail(code, field=""):
    status, msg = ERRORS[code]
    details = (
        [dict(field=field or "body", message="Проверьте формат и ограничения поля")]
        if status == 400
        else []
    )
    return JSONResponse(
        dict(error=dict(code=code, message=msg, details=details)), status
    )


def validate(s, value, key):
    e = next(
        Draft202012Validator(s, format_checker=FormatChecker()).iter_errors(value), None
    )
    if e:
        raise Error("VALIDATION_ERROR", str(next(iter(e.path), key)))


def execute(request, raw):
    op = request.state.op
    try:
        with connect() as db:
            uid = request.headers.get("X-User-Id")
            role = "GUEST"
            if uid is not None:
                try:
                    UUID(uid)
                except ValueError:
                    return fail("UNAUTHORIZED")
                a = (
                    db.execute(
                        "SELECT * FROM accounts WHERE id=%s FOR SHARE", (uid,)
                    ).fetchone()
                    if op["x-number"] not in (6, 25, 29)
                    else db.execute(
                        "SELECT * FROM accounts WHERE id=%s FOR UPDATE", (uid,)
                    ).fetchone()
                )
                if a and a["is_blocked"]:
                    return fail("ACCOUNT_BLOCKED")
                if not a or not a["is_logged_in"]:
                    return fail("UNAUTHORIZED")
                role = a["role"]
            if role not in op["x-roles"]:
                return fail(
                    "UNAUTHORIZED"
                    if role == "GUEST"
                    else "ALREADY_AUTHENTICATED"
                    if op["x-roles"] == ["GUEST"]
                    else "FORBIDDEN"
                )
            id = request.path_params.get("id")
            b = {}
            params = {
                p["name"]: p["schema"] for p in op["parameters"] if p["in"] == "query"
            }
            if id is not None:
                validate({"type": "string", "format": "uuid"}, id, "id")
            for key, v in request.query_params.multi_items():
                check(key in params and key not in b, key)
                s = params[key]
                if s["type"] != "string":
                    v = json.loads(v)
                validate(s, v, key)
                b[key] = v
            if "requestBody" in op:
                b = json.loads(raw)
                validate(
                    op["requestBody"]["content"]["application/json"]["schema"],
                    b,
                    "body",
                )
            else:
                check(not raw, "body")
            check(
                not any(isinstance(v, str) and chr(0) in v for v in b.values()), "body"
            )
            data = process(db, op["x-number"], uid, role, id, b)
            return JSONResponse(
                jsonable_encoder({"data": data}), int(next(iter(op["responses"])))
            )
    except Error as e:
        return fail(e.code, e.field)
    except psycopg.errors.UniqueViolation as e:
        return fail(
            "ARTICLE_ALREADY_EXISTS"
            if e.diag.table_name == "products"
            else "EMAIL_ALREADY_EXISTS"
        )
    except (ValueError, psycopg.DataError, psycopg.errors.CheckViolation):
        return fail("VALIDATION_ERROR")
    except Exception:
        logging.exception("Ошибка обработки")
        return fail("INTERNAL_ERROR")


def install(app):
    schema = app.openapi()
    schema["info"] = spec["info"]
    schema["paths"].update(spec["paths"])
    schema["components"]["schemas"].update(spec["components"]["schemas"])
    app.openapi = lambda: schema
    app.add_api_route("/", lambda: RedirectResponse("/docs"), include_in_schema=False)
    app.add_api_route(
        "/openapi.yaml",
        lambda: FileResponse(Path(__file__).with_name("openapi.yaml")),
        include_in_schema=False,
    )
    rules = {}

    async def handler(request: Request):
        return request.state.result

    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            app.add_api_route(
                path, handler, methods=[method.upper()], include_in_schema=False
            )
            rules[method.upper(), path] = op

    @app.middleware("http")
    async def access(request, call_next):
        for (method, path), op in rules.items():
            match = re.fullmatch(
                path.replace("{id}", "(?P<id>[^/]+)"), request.url.path
            )
            if method == request.method and match:
                request.scope["path_params"] = match.groupdict()
                request.state.op = op
                request.state.result = await run_in_threadpool(
                    execute, request, await request.body()
                )
                if request.state.result.status_code >= 400:
                    return request.state.result
                break
        return await call_next(request)

    history = defaultdict(deque)

    @app.middleware("http")
    async def throttle(request, call_next):
        if request.url.path.startswith("/api/v1/"):
            now = time.monotonic()
            q = history[request.client.host]
            while q and q[0] <= now - 10:
                q.popleft()
            if len(q) >= int(os.getenv("RATE_LIMIT", "120")):
                response = fail("TOO_MANY_REQUESTS")
                response.headers["Retry-After"] = "10"
                return response
            q.append(now)
        return await call_next(request)
