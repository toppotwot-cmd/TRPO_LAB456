import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main() -> int:
    try:
        bits = sys.argv[1] if len(sys.argv) > 1 else input("Введите двоичную строку: ")
    except EOFError:
        print("Ввод прерван.", file=sys.stderr)
        return 1

    request = Request(
        "http://127.0.0.1:8000/api/v1/lab3/invert",
        data=json.dumps({"bits": bits}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            result = json.load(response)["data"]
    except HTTPError as error:
        print(f"HTTP {error.code}", file=sys.stderr)
        print(error.read().decode("utf-8", errors="replace"), file=sys.stderr)
        return 1
    except (TimeoutError, URLError) as error:
        print(f"Сервер недоступен: {error}", file=sys.stderr)
        return 1

    print(f"Инвертированная строка: {result['inverted_bits']}")
    print(f"Десятичное значение: {result['decimal']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
