from typing import Annotated

from fastapi import FastAPI
from pydantic import BaseModel, StringConstraints

app = FastAPI(title="ТРПО. Лабораторная работа № 3", version="1.0.0")

BitString = Annotated[
    str,
    StringConstraints(strict=True, min_length=1, max_length=4096, pattern=r"^[01]+$"),
]


class InvertRequest(BaseModel):
    bits: BitString


class Inversion(BaseModel):
    inverted_bits: str
    decimal: str


class InvertResponse(BaseModel):
    data: Inversion


@app.post("/api/v1/lab3/invert", response_model=InvertResponse)
def invert_bits(request: InvertRequest) -> InvertResponse:
    inverted = request.bits.translate(str.maketrans("01", "10"))
    decimal = str(int(inverted, 2))
    print(f"Инвертированная строка: {inverted}\nДесятичное значение: {decimal}", flush=True)
    return InvertResponse(data=Inversion(inverted_bits=inverted, decimal=decimal))

from api import install
install(app)
