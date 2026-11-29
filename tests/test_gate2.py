import json
import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from registro_rag import construir_registro, registrar_consulta


class RetrieverFijo:
    def __init__(self, documentos, k):
        self.documentos = documentos
        self.k = k

    def invoke(self, pregunta):
        return self.documentos[: self.k]


class StoreFijo:
    def __init__(self, documentos):
        self.documentos = documentos

    def as_retriever(self, search_kwargs):
        return RetrieverFijo(self.documentos, search_kwargs.get("k", 3))


class ModeloFalso:
    def __init__(self, texto="Los envíos tardan 5 días [1]."):
        self.texto = texto
        self.llamadas = 0

    def invoke(self, entrada):
        self.llamadas += 1
        return AIMessage(
            content=self.texto,
            usage_metadata={
                "input_tokens": 10,
                "output_tokens": 5,
                "total_tokens": 15,
            },
        )


def documento(texto="Los envíos tardan 5 días hábiles.", fuente="envios.md"):
    return Document(page_content=texto, metadata={"fuente": fuente})


def test_registro_no_guarda_pregunta():
    pregunta = "Mi correo es ana.perez@example.com, ¿cuánto tarda el envío?"
    registro = construir_registro(
        pregunta=pregunta,
        k=4,
        version={"huella": "abc123"},
        respuesta="30 días [1]",
        citas={1: "envios.md"},
        tiempos={},
        tokens=None,
        costo=None,
        estado="respondido",
        guardar_pregunta=False,
    )
    texto = json.dumps(registro, ensure_ascii=False)
    assert registro["pregunta"] is None
    assert registro["pregunta_len"] == len(pregunta)
    assert "ana.perez@example.com" not in texto
    assert "respuesta_generada" not in registro


def test_registrar_consulta_devuelve_contrato(tmp_path):
    resultado = registrar_consulta(
        StoreFijo([documento()]),
        "¿Cuánto tarda el envío?",
        k=4,
        modelo=ModeloFalso("Los envíos tardan 5 días [1]."),
        ruta_registro=tmp_path / "registro.jsonl",
    )
    assert set(resultado) == {"registro", "respuesta", "estado", "citas"}
    assert resultado["estado"] == "respondido"
    assert "5 días" in resultado["respuesta"]
    assert (tmp_path / "registro.jsonl").exists()
    assert resultado["registro"]["pregunta"] is None
