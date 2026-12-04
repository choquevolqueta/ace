# pip install fastapi uvicorn pydantic httpx2
# FastAPI: framework para crear una API con endpoints (método, ruta, cuerpo)
# Uvicorn: servidor web local
# Ejecutar: uvicorn main:app --reload
# Otro puerto: uvicorn main:app --reload --port 8001

from fastapi import FastAPI, status, HTTPException, Path
from typing import Annotated

# Pydantic: clases que validan la información de entrada y salida
from esquemas import Consulta, Respuesta, EstadoEnvio

# Manejadores personalizados de errores
from errores import registrar

app = FastAPI(title="API ejemplo", version="0.1.0")

# Activa los manejadores personalizados (404, 405, 422 y 500)
registrar(app)


# @app.metodo("/ruta")
# def funcion():  # acción y respuesta que quiero entregar al usuario
@app.get("/bienvenido")
def bienvenido():
    return {"respuesta": "Bienvenido a la API de ejemplo"}


# Parámetro de consulta (query parameter)
# http://127.0.0.1:8000/search?q=perritos
@app.get("/search", tags=["busquedas"], summary="Búsqueda de término q")
def search(q: str):
    """
    Recibe un término de búsqueda y devuelve un mensaje indicando qué se busca.
    """
    return {"respuesta": f"Estás buscando: {q}"}


# Parámetro de ruta (path parameter)
# http://127.0.0.1:8000/busqueda/computadora
@app.get("/busqueda/{termino}", tags=["busquedas"])
def busqueda(termino: str):
    return {"respuesta": f"Estás buscando: {termino} a través de la ruta"}


# Versión 1: recibe un dict sin validación (si falta "pregunta", falla con 500)
@app.post("/consultas_v1", status_code=status.HTTP_201_CREATED)
def consultar_v1(datos: dict):
    print(datos)
    pregunta = datos["pregunta"]
    if "devolucion" in pregunta.lower():
        return {
            "respuesta": "Tienes 30 días para hacer la devolución",
            "fuentes": ["manual.pdf"],
        }
    return {
        "respuesta": "No encuentro esa información en el manual",
        "fuentes": [],
    }


# Versión 2: recibe un esquema Pydantic validado
@app.post(
    "/consultas_v2",
    summary="Consulta de manual",
    tags=["consultas"],
    response_model=Respuesta,
)
def consultar_v2(datos: Consulta):
    if "devolucion" in datos.pregunta.lower():
        return Respuesta(
            respuesta="Tienes 30 días para la devolución.",
            fuentes=["manual.pdf"],
        )
    return Respuesta(
        respuesta="No encuentro esa información en el manual",
        fuentes=["manual.pdf"],
    )


# Base de datos simulada para buscar pedidos
PEDIDOS = {
    "PED-1001": "En tránsito",
    "PED-1002": "Entregado",
}


@app.get(
    "/envios/{pedido_id}",
    response_model=EstadoEnvio,
    summary="Consulta de envíos",
    tags=["envios"],
)
def consultar_envio(
    # Valida que el path cumpla con el patrón PED-0000
    pedido_id: Annotated[
        str,
        Path(
            pattern=r"^PED-\d{4}$",
            description="Identificador con formato PED-0000",
            examples=["PED-1001"],
        ),
    ]
):
    """
    Devuelve el estado del pedido según los datos simulados.
    """
    estado = PEDIDOS.get(pedido_id)
    if estado is None:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontró el pedido {pedido_id}",
        )

    return EstadoEnvio(pedido_id=pedido_id, estado=estado)
