import logging

from fastapi.exceptions import RequestValidationError  # 422: un dato no cumple el formato
from starlette.exceptions import HTTPException as StarletteHTTPException  # 404, 405, etc.
from fastapi.responses import JSONResponse  # construir la respuesta HTTP con su código y su JSON

# Guarda en la consola del servidor lo que pasa internamente
logger = logging.getLogger("servicio")

# Diccionario de códigos HTTP con etiquetas legibles
CODIGOS = {
    404: "no_encontrado",
    405: "metodo_no_permitido",
}


# Molde único: todos los errores de la API tienen la misma estructura JSON
def error(estado: int, codigo: str, mensaje: str, **extra):
    contenido = {"codigo": codigo, "mensaje": mensaje, **extra}
    return JSONResponse(status_code=estado, content=contenido)


# Manejador 1: errores HTTP como 404 y 405
async def error_http(request, exc: StarletteHTTPException):
    codigo = CODIGOS.get(exc.status_code, f"http_{exc.status_code}")
    return error(exc.status_code, codigo, str(exc.detail))


# Manejador 2: errores de validación (422)
async def entrada_invalida(request, exc: RequestValidationError):
    campos = []
    for e in exc.errors():
        # e["loc"] trae algo como ('body', 'pregunta') o ('path', 'pedido_id').
        # [1:] quita 'body'/'path'; isinstance(p, str) ignora índices numéricos.
        partes = [p for p in e["loc"][1:] if isinstance(p, str)]
        campos.append(
            {
                "campo": ".".join(partes) or "cuerpo",
                "problema": e["msg"],
                # PRIVACIDAD: no incluimos e["input"] para no devolver datos sensibles
            }
        )
    return error(
        422,
        "entrada_invalida",
        "La petición no cumple el formato esperado.",
        campos=campos,
    )


# Manejador 3: error interno del servidor (500)
async def error_interno(request, exc: Exception):
    # El detalle real se registra SOLO en el servidor, para que lo investigue el equipo
    logger.error(
        "error interno en %s %s: %s",
        request.method,
        request.url.path,
        type(exc).__name__,
    )
    # Al cliente se le da un mensaje genérico para no filtrar rutas, SQL ni contraseñas
    return error(500, "error_interno", "Ocurrió un error inesperado.")


def registrar(app):
    app.add_exception_handler(StarletteHTTPException, error_http)
    app.add_exception_handler(RequestValidationError, entrada_invalida)
    app.add_exception_handler(Exception, error_interno)
