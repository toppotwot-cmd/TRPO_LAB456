import httpx
from api import connect
from pathlib import Path


def show():
    with connect() as db:
        print(db.execute(Path("check.sql").read_text()).fetchone(), flush=True)


show()
for _ in range(2):
    r = httpx.post(
        "http://127.0.0.1:8000/api/v1/receipts",
        trust_env=False,
        headers={"X-User-Id": "11111111-1111-4111-8111-111111111102"},
        json={"orderId": "33333333-3333-4333-8333-333333333303"},
    )
    print(r.request.method, r.url, r.status_code, r.text, flush=True)
    show()
