"""Servicio RAG del Gate 2: recupera, filtra, cita, genera y registra."""

import argparse
import json

from rag_indexer import cargar_vectorstore
from registro_rag import registrar_consulta


def procesar_consulta(
    pregunta: str,
    k: int = 4,
    vectorstore=None,
    modelo=None,
    ruta_registro=None,
):
    vs = vectorstore or cargar_vectorstore("vectorstore_ejemplo")
    return registrar_consulta(
        vs,
        pregunta,
        k=k,
        modelo=modelo,
        ruta_registro=ruta_registro,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pregunta", required=True)
    parser.add_argument("--k", type=int, default=4)
    args = parser.parse_args()

    resultado = procesar_consulta(
        args.pregunta,
        args.k,
        ruta_registro="registro_latencia_costo_rag.jsonl",
    )
    registro = resultado["registro"]
    print(
        json.dumps(
            {
                "estado": resultado["estado"],
                "respuesta": resultado["respuesta"],
                "fuentes": registro["fuentes"],
                "trace_id": registro["trace_id"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
