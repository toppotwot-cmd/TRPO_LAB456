"""Прогон в одноразовой БД на том же сервере PostgreSQL."""

import os, json, uuid, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import psycopg
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from app import app
from api import spec, connect
from starlette.routing import Match


def key(i):
    x = str(i)[0]
    return x * 8 + "-" + x * 4 + "-4" + x * 3 + "-8" + x * 3 + "-" + x * 8 + str(i)


A, O, U, V = map(key, [1101, 1102, 1104, 1105])
P, Q, R = map(key, [2201, 2202, 3303])
log = []
covered = set()
client = TestClient(app)


def test(
    title, path, status=200, user=None, body=None, code=None, method=None, expected=None
):
    method = method or ("POST" if body != None else "GET")
    url = "/api/v1/" + path
    headers = {"X-User-Id": user} if user else {}
    r = client.request(method, url, headers=headers, json=body)
    result = r.json()
    print(f"{len(log) + 1:02}  {r.status_code}  {title}", flush=True)
    assert r.status_code == status, (title, r.text)
    op = next(
        op
        for route, methods in spec["paths"].items()
        for m, op in methods.items()
        if m == method.lower()
        and __import__("re").fullmatch(
            route.replace("{id}", "[^/]+"), url.split("?")[0]
        )
    )
    s = op["responses"][str(status)]["content"]["application/json"]["schema"]
    if status >= 400:
        assert result["error"]["code"] == code, result
        s = spec["components"]["schemas"]["Error"]
    else:
        covered.add(op["x-number"])
    Draft202012Validator(s, format_checker=FormatChecker()).validate(result)
    data = result.get("data")
    if expected is not None:
        assert data == expected, data
    log.append(
        dict(
            title=title,
            method=method,
            url=url,
            headers=dict(
                headers,
                **({"Content-Type": "application/json"} if body != None else {}),
            ),
            body=body,
            status=status,
            response=result,
        )
    )
    return data


def suite():
    t = test
    reg = dict(email="Test@demo.by", password="LabTest123", fullName="Иван Тестов")
    email = dict(email="test@demo.by")
    uid = t("Регистрация покупателя", "auth/register", 201, None, reg)["accountId"]
    t("Подтверждение адреса", "auth/confirm-email", 200, None, email)
    login = dict(email, password=reg["password"])
    assert t("Вход покупателя", "auth/login", 200, None, login)["id"] == uid
    t("Профиль без хэша", "account", 200, uid)
    t("Завершение сессии", "auth/logout", 200, uid, method="POST")
    t(
        "Смена пароля",
        "auth/password-reset",
        200,
        None,
        dict(email, newPassword="Reset1234"),
    )
    for path, title, count in [
        ("categories", "Категории", 6),
        ("product-statuses", "Статусы изделий", 4),
        ("order-statuses", "Статусы заказов", 5),
    ]:
        assert len(t(title, path, 200, U if count == 5 else None)) == count
    assert (
        len(
            t(
                "Фильтр колец по пробе, цене и наличию",
                "products?category=RING&fineness=585&priceMax=640&priceMin=640&status=IN_STOCK",
            )
        )
        == 1
    )
    assert t("Карточка кольца", "products/" + Q)["stockQuantity"] == 12
    item = dict(
        article="BR-BRH-0020",
        name="Брошь «Искра»",
        category="BROOCH",
        fineness=925,
        weightG=2.35,
        price=10.25,
        stockQuantity=2,
    )
    pid = t("Добавление броши", "products", 201, A, item)["id"]
    product = "products/" + pid
    t("Изменение цены", "products/" + Q, 200, A, dict(price=640), method="PATCH")
    order = dict(productId=pid, quantity=2)
    oid = t("Заказ двух брошей", "orders", 201, U, order)["id"]
    path = "orders/" + oid
    t("Список собственных заказов", "orders?status=NEW", 200, U)
    t("Карточка своего заказа", path, 200, U)
    for state in ["CONFIRMED", "READY"]:
        assert (
            t(
                "Переход в " + state,
                path + "/status",
                200,
                O,
                dict(status=state),
                method="PATCH",
            )["status"]
            == state
        )
    t("Цена меняется после заказа", product, 200, A, dict(price=12.35), method="PATCH")
    rec = t("Выдача по текущей цене", "receipts", 201, O, dict(orderId=oid))
    assert rec["totalAmount"] == 24.7
    assert t("Нулевой остаток меняет статус", product)["status"] == "OUT_OF_STOCK"
    t("Чеки за октябрь", "receipts?dateFrom=2026-10-01&dateTo=2026-10-31", 200, O)
    t("Удаление после выдачи", product, 200, A, method="DELETE")
    assert (
        t("Чек сохраняет цену после удаления", "receipts/" + rec["id"], 200, U)[
            "unitPrice"
        ]
        == 12.35
    )
    t(
        "Отмена своего нового заказа",
        "orders/" + key(3301) + "/cancel",
        200,
        U,
        method="POST",
    )
    t("Активные покупатели", "users?isBlocked=false", 200, O)
    t("Карточка покупателя", "users/" + uid, 200, O)
    t(
        "Блокировка покупателя",
        "users/" + uid,
        200,
        O,
        dict(isBlocked=True),
        method="PATCH",
    )
    op = t("Новый оператор", "operators", 201, A, dict(reg, email="new@demo.by"))["id"]
    t("Список операторов", "operators", 200, A)
    t("Карточка оператора", "operators/" + op, 200, A)
    t(
        "Изменение ФИО оператора",
        "operators/" + op,
        200,
        A,
        dict(fullName="Я" * 200),
        method="PATCH",
    )
    assert covered == set(range(1, 30)), covered
    t(
        "Заказ под изготовление при нуле",
        "orders",
        201,
        U,
        dict(productId=key(2205), quantity=10, comment="Ю" * 500),
    )
    t(
        "Минимальный размер кольца",
        "orders",
        201,
        U,
        dict(productId=P, quantity=1, ringSize=14),
    )
    t(
        "Максимальный размер кольца",
        "orders",
        201,
        U,
        dict(productId=P, quantity=1, ringSize=24),
    )
    t("Пустая выборка", "products?priceMax=0", expected=[])
    t("Чужой заказ скрыт", "orders/" + R, 200, U, expected={})
    t("Чужой чек скрыт", "receipts/" + key(4401), 200, U, expected={})
    t(
        "Отмена чужого заказа",
        "orders/" + R + "/cancel",
        404,
        U,
        None,
        "ORDER_NOT_FOUND",
        "POST",
    )
    t("Гость без входа", "orders", 401, None, None, "UNAUTHORIZED")
    t("Недействительный заголовок", "categories", 401, "abc", None, "UNAUTHORIZED")
    t(
        "Покупатель не может выдать заказ",
        "receipts",
        403,
        U,
        dict(orderId=R),
        "FORBIDDEN",
    )
    t("Оператор не администратор", "operators", 403, O, None, "FORBIDDEN")
    t("Вход при активной сессии", "auth/login", 403, U, login, "ALREADY_AUTHENTICATED")
    t("Повтор email", "auth/register", 409, None, reg, "EMAIL_ALREADY_EXISTS")
    t(
        "Повтор подтверждения",
        "auth/confirm-email",
        409,
        None,
        email,
        "EMAIL_ALREADY_CONFIRMED",
    )
    t("Неверный пароль", "auth/login", 401, None, login, "INVALID_CREDENTIALS")
    t(
        "Вход после блокировки",
        "auth/login",
        403,
        None,
        dict(email, password="Reset1234"),
        "ACCOUNT_BLOCKED",
    )
    t(
        "Неподтверждённый адрес",
        "auth/login",
        403,
        None,
        dict(email="melnik.anna@yandex.by", password="User12345!"),
        "EMAIL_NOT_CONFIRMED",
    )
    t(
        "Неизвестная учётка",
        "auth/confirm-email",
        404,
        None,
        dict(email="none@test.by"),
        "ACCOUNT_NOT_FOUND",
    )
    t(
        "Дубликат артикула",
        "products",
        409,
        A,
        dict(item, article="BR-RNG-0001"),
        "ARTICLE_ALREADY_EXISTS",
    )
    t(
        "Удаление при активном заказе",
        "products/" + Q,
        409,
        A,
        None,
        "PRODUCT_HAS_ACTIVE_ORDERS",
        "DELETE",
    )
    t(
        "Нельзя отменить выданный заказ",
        path + "/cancel",
        409,
        O,
        None,
        "INVALID_STATUS_TRANSITION",
        "POST",
    )
    t(
        "Выдача до готовности",
        "receipts",
        409,
        O,
        dict(orderId=key(3302)),
        "ORDER_NOT_READY",
    )
    t("Нет изделия", "orders", 404, U, order, "PRODUCT_NOT_FOUND")
    t(
        "Снято с продажи",
        "orders",
        409,
        U,
        dict(productId=key(2207), quantity=1, ringSize=17),
        "PRODUCT_NOT_AVAILABLE",
    )
    t(
        "Заказ больше остатка",
        "orders",
        409,
        U,
        dict(productId=P, quantity=6, ringSize=17),
        "INSUFFICIENT_STOCK",
    )
    for title, b in [
        ("Без полей", {}),
        ("Без размера", dict(quantity=1, productId=P)),
        ("Лишний размер", dict(quantity=1, productId=key(2203), ringSize=17)),
    ] + [
        (
            str(k) + " = " + str(v)[:18],
            dict(dict(productId=P, quantity=1, ringSize=17), **{k: v}),
        )
        for k, v in [
            ("quantity", 0),
            ("quantity", -1),
            ("quantity", 11),
            ("quantity", "1"),
            ("quantity", True),
            ("ringSize", 17.1),
            ("ringSize", 13.5),
            ("ringSize", 24.5),
            ("contactPhone", "+375001234567"),
            ("comment", "а" * 501),
            ("extra", 1),
        ]
    ]:
        t(title, "orders", 400, U, b, "VALIDATION_ERROR")
    t("Отсутствует тело", "orders", 400, U, None, "VALIDATION_ERROR", "POST")
    for k, v in [
        ("price", 0),
        ("weightG", -1),
        ("name", " "),
        ("name", "а" * 201),
        ("article", "####"),
        ("status", "BAD"),
        ("fineness", 1),
        ("stockQuantity", -1),
        ("unexpected", 1),
    ]:
        t(
            "Недопустимое поле " + k,
            "products/" + P,
            400,
            A,
            {k: v},
            "VALIDATION_ERROR",
            "PATCH",
        )
    for p in [
        "products/bad",
        "products?priceMin=3&priceMax=2",
        "receipts?dateFrom=2026-02-30",
        "users?isBlocked=1",
    ]:
        t("Проверка " + p, p, 400, A, None, "VALIDATION_ERROR")
    t(
        "Уменьшение остатка до единицы",
        "products/" + Q,
        200,
        A,
        dict(stockQuantity=1),
        method="PATCH",
    )
    t(
        "Недостаточно при выдаче",
        "receipts",
        409,
        O,
        dict(orderId=R),
        "INSUFFICIENT_STOCK",
    )
    assert t("Заказ остался готовым", "orders/" + R, 200, O)["status"] == "READY"
    t(
        "Пополнение до 12",
        "products/" + Q,
        200,
        A,
        dict(stockQuantity=12),
        method="PATCH",
    )

    def issue(i):
        return client.post(
            "/api/v1/receipts", headers={"X-User-Id": O}, json={"orderId": R}
        )

    with ThreadPoolExecutor(2) as pool:
        pair = list(pool.map(issue, range(2)))
    assert sorted(r.status_code for r in pair) == [201, 409]
    assert (
        next(r for r in pair if r.status_code == 201).json()["data"]["totalAmount"]
        == 1280
    )
    print("Параллельная выдача: 201 + 409")
    with connect() as db:
        row = db.execute(Path("check.sql").read_text()).fetchall()
        assert (
            len(row) == 1
            and row[0]["stock_quantity"] == 10
            and row[0]["status_code"] == "ISSUED"
        )
    t("Повторная выдача", "receipts", 409, O, dict(orderId=R), "ORDER_NOT_READY")
    os.environ["RATE_LIMIT"] = "1"
    t("Превышение лимита", "categories", 429, None, None, "TOO_MANY_REQUESTS")
    print("OK:", len(log), "HTTP tests + concurrent issue + SQL | 29/29")
    if "--export" in sys.argv:
        from viewer import report

        report(log)
        Path("results.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2), encoding="utf8"
        )


if __name__ == "__main__":
    dbname = "test_" + uuid.uuid4().hex
    with connect() as admin:
        admin.autocommit = True
        admin.execute("CREATE DATABASE " + dbname)
        try:
            os.environ["DATABASE_URL"] = make_conninfo(
                admin.info.dsn,
                dbname=dbname,
                password=admin.info.password.decode()
                if isinstance(admin.info.password, bytes)
                else admin.info.password,
            )
            os.environ["RATE_LIMIT"] = "500"
            with connect() as db:
                for file in sorted(Path("sql").glob("*.sql")):
                    db.execute(file.read_text(encoding="utf8"))
            suite()
        finally:
            admin.execute("DROP DATABASE " + dbname)
