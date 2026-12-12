from pathlib import Path
import json, html


def report(log):
    page = """<!doctype html><meta charset="utf-8"><title>Brilliant • Протокол</title>
<style>body{margin:0;background:#eef2f5;color:#102338;font:18px Arial}header{padding:20px 3%;background:#102338;color:white}header b{color:#efc781;letter-spacing:3px}main{margin:22px auto;width:94%}details{background:white;border:1px solid #dae1e6;margin-bottom:8px;border-radius:9px}summary{padding:15px;cursor:pointer;font-weight:bold}span{color:#08735c;margin:0 16px}section{padding:0 18px 14px}pre{font:17px/1.45 monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f4f7;padding:12px;margin:6px 0 16px}small{font-weight:bold;color:#53687e}h3{font: bold 19px monospace;margin:5px 0 16px}</style>
<header><b>BRILLIANT</b>　 /　ИСИТ 2520　 ·　 Николай Кажан　 /　 Протокол HTTP</header><main>"""
    for i, r in enumerate(log, 1):

        def fmt(data):
            return (
                html.escape(json.dumps(data, ensure_ascii=False, indent=2))
                if data is not None
                else "—"
            )

        page += f"""<details id="t{i}"><summary>{i:02}　{html.escape(r["title"])}<span>✓ HTTP {r["status"]}</span></summary><section><h3>{r["method"]} {html.escape(r["url"])}</h3><small>ЗАГОЛОВКИ</small><pre>{fmt(r["headers"])}</pre><small>ТЕЛО ЗАПРОСА</small><pre>{fmt(r["body"])}</pre><small>ОТВЕТ СЕРВЕРА</small><pre>{fmt(r["response"])}</pre></section></details>"""
    Path("protocol.html").write_text(page + "</main>", encoding="utf8")


if __name__ == "__main__":
    report(json.loads(Path("results.json").read_text(encoding="utf8")))
