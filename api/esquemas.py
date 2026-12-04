from pydantic import BaseModel, Field, ConfigDict


class Consulta(BaseModel):
    # Limpieza automática: quita espacios al inicio y al final del texto
    model_config = ConfigDict(str_strip_whitespace=True)

    pregunta: str = Field(
        # Documentación que aparece en /docs
        description="Pregunta del usuario, en lenguaje natural",
        examples=["¿Cuál es el plazo para devolución?"],
        # Validaciones: si no se cumplen, FastAPI responde 422
        min_length=3,
        max_length=500,
    )


class Respuesta(BaseModel):
    respuesta: str
    fuentes: list[str]


class EstadoEnvio(BaseModel):
    pedido_id: str
    estado: str
