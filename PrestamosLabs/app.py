import logging
import os
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum
from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger("prestamos")
logger.setLevel(logging.INFO)

PRESTAMOS_TABLE = os.environ.get(
    "PRESTAMOS_TABLE", "PrestamosLabs-prestamos-dev"
)
ESTADO_INDEX = os.environ.get("ESTADO_INDEX", "estado-fecha-index")
ESTADOS_VALIDOS = ("prestado", "devuelto", "vencido")

dynamodb = boto3.resource(
    "dynamodb",
    region_name=os.environ.get("AWS_REGION", "us-east-1"),
)
tabla = dynamodb.Table(PRESTAMOS_TABLE)


class PrestamoBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    equipoId: str = Field(min_length=1, max_length=100)
    nombreEquipo: str = Field(min_length=1, max_length=200)
    tipoLaboratorio: str = Field(min_length=1, max_length=100)
    nombreEstudiante: str = Field(min_length=1, max_length=200)
    correo: str = Field(min_length=3, max_length=200)
    fechaPrestamo: Optional[datetime] = None

    @field_validator(
        "equipoId",
        "nombreEquipo",
        "tipoLaboratorio",
        "nombreEstudiante",
        "correo",
    )
    @classmethod
    def no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("no puede estar vacío")
        return valor

    @field_validator("correo")
    @classmethod
    def correo_valido(cls, valor: str) -> str:
        valor = valor.strip()
        if "@" not in valor or "." not in valor.rsplit("@", 1)[-1]:
            raise ValueError("formato de correo inválido")
        return valor

    @field_validator("fechaPrestamo", mode="before")
    @classmethod
    def fecha_vacia(cls, valor):
        if valor in ("", None):
            return None
        return valor


class PrestamoCreate(PrestamoBase):
    pass


class PrestamoUpdate(PrestamoBase):
    pass


class PrestamoResponse(BaseModel):
    id: str
    equipoId: str
    nombreEquipo: str
    tipoLaboratorio: str
    nombreEstudiante: str
    correo: str
    fechaPrestamo: str
    fechaDevolucion: str = ""
    estado: str
    actualizadoEn: Optional[str] = None


class PrestamosList(BaseModel):
    total: int
    items: list[PrestamoResponse]


class MensajeResponse(BaseModel):
    mensaje: str
    id: str


class ResumenResponse(BaseModel):
    prestamosActivos: int
    porLaboratorio: dict[str, int]


def ahora_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def normalizar_fecha(valor: datetime) -> str:
    if valor.tzinfo is None:
        valor = valor.replace(tzinfo=timezone.utc)
    return (
        valor.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def error(status_code: int, mensaje: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": mensaje})


def consultar_por_estado(estado: str) -> list[dict]:
    items = []
    kwargs = {
        "IndexName": ESTADO_INDEX,
        "KeyConditionExpression": Key("estado").eq(estado),
        "ScanIndexForward": False,
    }
    while True:
        resultado = tabla.query(**kwargs)
        items.extend(resultado.get("Items", []))
        ultimo = resultado.get("LastEvaluatedKey")
        if not ultimo:
            break
        kwargs["ExclusiveStartKey"] = ultimo
    return items


def construir_actualizacion(payload: PrestamoUpdate):
    valores = {
        "equipoId": payload.equipoId,
        "nombreEquipo": payload.nombreEquipo,
        "tipoLaboratorio": payload.tipoLaboratorio,
        "nombreEstudiante": payload.nombreEstudiante,
        "correo": payload.correo,
        "actualizadoEn": ahora_iso(),
    }
    if payload.fechaPrestamo:
        valores["fechaPrestamo"] = normalizar_fecha(payload.fechaPrestamo)
    expresion = []
    nombres = {}
    atributos = {}
    for posicion, (campo, valor) in enumerate(valores.items(), start=1):
        alias = f"#c{posicion}"
        marcador = f":v{posicion}"
        nombres[alias] = campo
        atributos[marcador] = valor
        expresion.append(f"{alias} = {marcador}")
    return "SET " + ", ".join(expresion), nombres, atributos


app = FastAPI(
    title="PrestamosLabs API",
    description="API FastAPI para el inventario de préstamos de equipos.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
):
    logger.warning(
        "Validación fallida en %s %s", request.method, request.url.path
    )
    return JSONResponse(status_code=400, content={"error": "Datos inválidos"})


@app.exception_handler(ClientError)
async def dynamo_error_handler(request: Request, exc: ClientError):
    logger.error(
        "Error de DynamoDB en %s %s: %s",
        request.method,
        request.url.path,
        exc,
    )
    return JSONResponse(
        status_code=500,
        content={"error": "Error al acceder a la base de datos"},
    )


@app.get("/", tags=["Salud"])
def health():
    return {
        "servicio": "PrestamosLabs",
        "estado": "ok",
        "tabla": PRESTAMOS_TABLE,
    }


@app.post(
    "/prestamos",
    response_model=PrestamoResponse,
    response_model_exclude_none=True,
    status_code=201,
    tags=["Préstamos"],
)
def crear_prestamo(payload: PrestamoCreate):
    fecha_prestamo = (
        normalizar_fecha(payload.fechaPrestamo)
        if payload.fechaPrestamo
        else ahora_iso()
    )
    item = {
        "id": str(uuid4()),
        "equipoId": payload.equipoId,
        "nombreEquipo": payload.nombreEquipo,
        "tipoLaboratorio": payload.tipoLaboratorio,
        "nombreEstudiante": payload.nombreEstudiante,
        "correo": payload.correo,
        "fechaPrestamo": fecha_prestamo,
        "fechaDevolucion": "",
        "estado": "prestado",
    }
    tabla.put_item(Item=item)
    logger.info("prestamo_creado id=%s", item["id"])
    return item


@app.get(
    "/prestamos",
    response_model=PrestamosList,
    response_model_exclude_none=True,
    tags=["Préstamos"],
)
def listar_prestamos(
    estado: Optional[Literal["prestado", "devuelto", "vencido"]] = Query(
        default=None
    ),
    tipoLaboratorio: Optional[str] = Query(default=None, max_length=100),
):
    estados = (estado,) if estado else ESTADOS_VALIDOS
    items = []
    for valor in estados:
        items.extend(consultar_por_estado(valor))
    if tipoLaboratorio:
        objetivo = tipoLaboratorio.strip().lower()
        items = [
            item
            for item in items
            if item.get("tipoLaboratorio", "").lower() == objetivo
        ]
    items.sort(key=lambda item: item.get("fechaPrestamo", ""), reverse=True)
    return {"total": len(items), "items": items}


@app.get(
    "/prestamos/{prestamo_id}",
    response_model=PrestamoResponse,
    response_model_exclude_none=True,
    tags=["Préstamos"],
)
def obtener_prestamo(prestamo_id: str):
    item = tabla.get_item(
        Key={"id": prestamo_id}, ConsistentRead=True
    ).get("Item")
    if not item:
        return error(404, "Préstamo no encontrado")
    return item


@app.put(
    "/prestamos/{prestamo_id}",
    response_model=PrestamoResponse,
    response_model_exclude_none=True,
    tags=["Préstamos"],
)
def actualizar_prestamo(prestamo_id: str, payload: PrestamoUpdate):
    update_expression, nombres, atributos = construir_actualizacion(payload)
    try:
        resultado = tabla.update_item(
            Key={"id": prestamo_id},
            UpdateExpression=update_expression,
            ExpressionAttributeNames=nombres,
            ExpressionAttributeValues=atributos,
            ConditionExpression="attribute_exists(id)",
            ReturnValues="ALL_NEW",
        )
    except ClientError as exc:
        codigo = exc.response["Error"]["Code"]
        if codigo == "ConditionalCheckFailedException":
            return error(404, "Préstamo no encontrado")
        raise
    return resultado["Attributes"]


@app.put(
    "/prestamos/{prestamo_id}/devolucion",
    response_model=PrestamoResponse,
    response_model_exclude_none=True,
    tags=["Préstamos"],
)
def registrar_devolucion(prestamo_id: str):
    fecha = ahora_iso()
    try:
        resultado = tabla.update_item(
            Key={"id": prestamo_id},
            UpdateExpression=(
                "SET #estado = :devuelto, fechaDevolucion = :fecha, "
                "actualizadoEn = :fecha"
            ),
            ExpressionAttributeNames={"#estado": "estado"},
            ExpressionAttributeValues={
                ":devuelto": "devuelto",
                ":prestado": "prestado",
                ":fecha": fecha,
            },
            ConditionExpression=(
                "attribute_exists(id) AND #estado = :prestado"
            ),
            ReturnValues="ALL_NEW",
        )
        return resultado["Attributes"]
    except ClientError as exc:
        codigo = exc.response["Error"]["Code"]
        if codigo != "ConditionalCheckFailedException":
            raise

    actual = tabla.get_item(
        Key={"id": prestamo_id}, ConsistentRead=True
    ).get("Item")
    if not actual:
        return error(404, "Préstamo no encontrado")
    return error(
        409,
        f'El préstamo ya está en estado "{actual.get("estado")}"',
    )


@app.delete(
    "/prestamos/{prestamo_id}",
    response_model=MensajeResponse,
    tags=["Préstamos"],
)
def eliminar_prestamo(prestamo_id: str):
    try:
        tabla.delete_item(
            Key={"id": prestamo_id},
            ConditionExpression="attribute_exists(id)",
        )
    except ClientError as exc:
        codigo = exc.response["Error"]["Code"]
        if codigo == "ConditionalCheckFailedException":
            return error(404, "Préstamo no encontrado")
        raise
    return {
        "mensaje": f"Préstamo {prestamo_id} eliminado",
        "id": prestamo_id,
    }


@app.get("/resumen", response_model=ResumenResponse, tags=["Resumen"])
def resumen():
    activos = consultar_por_estado("prestado")
    por_laboratorio = {}
    for item in activos:
        tipo = item.get("tipoLaboratorio", "Sin tipo")
        por_laboratorio[tipo] = por_laboratorio.get(tipo, 0) + 1
    return {
        "prestamosActivos": len(activos),
        "porLaboratorio": por_laboratorio,
    }


handler = Mangum(app, lifespan="off")
