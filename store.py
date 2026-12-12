"""Бизнес-операции. Все запросы одной операции используют общую транзакцию."""

import bcrypt, re, hashlib, base64
from decimal import Decimal
from uuid import UUID


class Error(Exception):
    def __init__(self, code, field=""):
        self.code, self.field = code, field


def check(ok, field):
    if not ok:
        raise Error("VALIDATION_ERROR", field)


def password(value):
    return (
        base64.b64encode(hashlib.sha256(value.encode()).digest())
        if len(value.encode()) > 72
        else value.encode()
    )


def column(k):
    return {"category": "category_code", "status": "status_code"}.get(
        k, re.sub("[A-Z]", lambda m: "_" + m[0].lower(), k)
    )


def view(row):
    return {
        {"status_code": "status", "category_code": "category"}.get(
            k, re.sub("_(.)", lambda m: m[1].upper(), k)
        ): v
        for k, v in row.items()
        if k not in ("password_hash", "is_logged_in", "sort_order")
    }


def process(db, n, uid, role, id, b):
    def one(sql, *args):
        return db.execute(sql, args).fetchone()

    def get(table, key, missing):
        row = one(f"SELECT * FROM {table} WHERE id=%s FOR UPDATE", key)
        if not row:
            raise Error(missing)
        return row

    # Поля ограничены схемой входного JSON, значения передаются параметрами.
    def write(table, data, key=None):
        cols = [column(k) for k in data]
        if key:
            pairs = ",".join(k + "=%s" for k in cols)
            return one(
                f"UPDATE {table} SET {pairs} WHERE id=%s RETURNING *",
                *data.values(),
                key,
            )
        return one(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) RETURNING *",
            *data.values(),
        )

    def account(a):
        return {k: v for k, v in view(a).items() if k != "updatedAt"}

    if "email" in b:
        b["email"] = b["email"].lower()
    if n in (1, 28, 29) and "password" in b:
        b["password_hash"] = bcrypt.hashpw(
            password(b.pop("password")), bcrypt.gensalt(10)
        ).decode()
    if n in (1, 28):
        a = write(
            "accounts",
            dict(b, role="USER" if n == 1 else "OPERATOR", email_confirmed=n == 28),
        )
        return dict(accountId=a["id"], email=a["email"]) if n == 1 else account(a)
    if n in (2, 3, 4):
        a = one("SELECT * FROM accounts WHERE email=%s FOR UPDATE", b["email"])
        if n == 3 and (
            not a
            or not bcrypt.checkpw(password(b["password"]), a["password_hash"].encode())
        ):
            raise Error("INVALID_CREDENTIALS")
        if not a:
            raise Error("ACCOUNT_NOT_FOUND")
        if n == 2:
            if a["email_confirmed"]:
                raise Error("EMAIL_ALREADY_CONFIRMED")
            write("accounts", dict(email_confirmed=True), a["id"])
            return dict(emailConfirmed=True)
        if not a["email_confirmed"]:
            raise Error("EMAIL_NOT_CONFIRMED")
        if a["is_blocked"]:
            raise Error("ACCOUNT_BLOCKED")
        if n == 4:
            write(
                "accounts",
                dict(
                    password_hash=bcrypt.hashpw(
                        password(b["newPassword"]), bcrypt.gensalt(10)
                    ).decode(),
                    is_logged_in=False,
                ),
                a["id"],
            )
            return dict(passwordChanged=True)
        a = write("accounts", dict(is_logged_in=True), a["id"])
    if n in (3, 5):
        if n == 5:
            a = get("accounts", uid, "ACCOUNT_NOT_FOUND")
        data = account(a)
        return {
            k: data[k]
            for k in ["id", "email", "fullName", "role", "emailConfirmed"][
                : 4 if n == 3 else 5
            ]
        }
    if n == 6:
        write("accounts", dict(is_logged_in=False), uid)
        return dict(loggedOut=True)
    if n in (7, 8, 9):
        table = {7: "product_statuses", 8: "order_statuses", 9: "product_categories"}[n]
        return [
            view(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY sort_order")
        ]
    if n >= 23:
        target = "USER" if n <= 25 else "OPERATOR"
        if n in (23, 26):
            return [
                account(r)
                for r in db.execute(
                    "SELECT * FROM accounts WHERE role=%s ORDER BY full_name", (target,)
                )
                if r["is_blocked"] == b.get("isBlocked", r["is_blocked"])
            ]
        a = one("SELECT * FROM accounts WHERE id=%s AND role=%s FOR UPDATE", id, target)
        if n in (24, 27):
            return account(a) if a else {}
        if not a:
            raise Error("ACCOUNT_NOT_FOUND")
        if b.get("isBlocked") or "password_hash" in b:
            b["is_logged_in"] = False
        return account(write("accounts", b, id))
    if n in (10, 11, 17, 18, 20, 21):
        table, sort = (
            ("products", "article")
            if n <= 11
            else ("orders", "created_at DESC")
            if n <= 18
            else ("receipts", "issued_at DESC")
        )
        sql = "SELECT x.*" + (
            ",p.name product_name FROM orders x LEFT JOIN products p ON p.id=x.product_id"
            if table == "orders"
            else f" FROM {table} x"
        )
        if id:
            b["id"] = id
        if role == "USER" and table != "products":
            b["userId"] = uid
        check(b.get("priceMin", 0) <= b.get("priceMax", float("inf")), "priceMax")
        check(b.get("dateFrom", "") <= b.get("dateTo", "9999-12-31"), "dateTo")
        filters = {
            "priceMin": "price>=",
            "priceMax": "price<=",
            "dateFrom": "issued_at::date>=",
            "dateTo": "issued_at::date<=",
        }
        if b:
            sql += " WHERE " + " AND ".join(
                "x." + filters.get(k, column(k) + "=") + "%s" for k in b
            )
        rows = [
            view(r) for r in db.execute(sql + " ORDER BY x." + sort, tuple(b.values()))
        ]
        return (rows or [{}])[0] if id else rows
    if n in (12, 13, 14):
        old = get("products", id, "PRODUCT_NOT_FOUND") if id else {}
        if n == 14:
            if one(
                "SELECT id FROM orders WHERE product_id=%s AND status_code NOT IN ('ISSUED','CANCELLED')",
                id,
            ):
                raise Error("PRODUCT_HAS_ACTIVE_ORDERS")
            db.execute("DELETE FROM products WHERE id=%s", (id,))
            return dict(deleted=True)
        stock = b.get("stockQuantity", old.get("stock_quantity"))
        if not id:
            b.setdefault("status", "IN_STOCK" if stock else "OUT_OF_STOCK")
        check(stock or b.get("status", old.get("status_code")) != "IN_STOCK", "status")
        for key in ("price", "weightG"):
            if key in b:
                check(Decimal(str(b[key])) % Decimal(".01") == 0, key)
        return view(write("products", b, id))
    if n == 15:
        p = get("products", b["productId"], "PRODUCT_NOT_FOUND")
        check(("ringSize" in b) == (p["category_code"] == "RING"), "ringSize")
        if p["status_code"] not in ("IN_STOCK", "ON_ORDER"):
            raise Error("PRODUCT_NOT_AVAILABLE")
        if p["status_code"] == "IN_STOCK" and b["quantity"] > p["stock_quantity"]:
            raise Error("INSUFFICIENT_STOCK")
        return view(dict(write("orders", dict(b, user_id=uid)), product_name=p["name"]))
    o = get("orders", b.get("orderId", id), "ORDER_NOT_FOUND")
    if role == "USER" and o["user_id"] != UUID(uid):
        raise Error("ORDER_NOT_FOUND")
    state = o["status_code"]
    if n == 22:
        if state != "READY":
            raise Error("ORDER_NOT_READY")
        p = get("products", o["product_id"], "PRODUCT_NOT_FOUND")
        q = o["quantity"]
        left = p["stock_quantity"] - q
        if left < 0:
            raise Error("INSUFFICIENT_STOCK")
        status = (
            "OUT_OF_STOCK"
            if not left and p["status_code"] == "IN_STOCK"
            else p["status_code"]
        )
        write("products", dict(stock_quantity=left, status_code=status), p["id"])
        write("orders", dict(status_code="ISSUED"), o["id"])
        return view(
            write(
                "receipts",
                dict(
                    order_id=o["id"],
                    user_id=o["user_id"],
                    product_id=p["id"],
                    product_name=p["name"],
                    product_article=p["article"],
                    quantity=q,
                    unit_price=p["price"],
                    total_amount=p["price"] * q,
                    issued_by=uid,
                ),
            )
        )
    if n == 16:
        allowed = state == "NEW" or (role != "USER" and state in ("CONFIRMED", "READY"))
        target = "CANCELLED"
    else:
        target = b["status"]
        allowed = {"NEW": "CONFIRMED", "CONFIRMED": "READY"}.get(state) == target
    if not allowed:
        raise Error("INVALID_STATUS_TRANSITION")
    return view(
        dict(
            write("orders", dict(status_code=target), id),
            product_name=one("SELECT name FROM products WHERE id=%s", o["product_id"])[
                "name"
            ],
        )
    )
