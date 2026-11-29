"""Reconstruye el índice del manual en vectorstore_ejemplo."""

import argparse
import shutil
import sys
from pathlib import Path

from langchain_core.documents import Document

from rag_indexer import indexar_corpus

DESTINO = Path("vectorstore_ejemplo")
POLITICA_ENVIOS = ["Los envíos nacionales tardan entre 5 y 10 días hábiles"]


def cargar_documentos(ruta=Path("manual_de_usuario.txt")):
    ruta = Path(ruta)
    contenido = ruta.read_text(encoding="utf-8")
    return [
        Document(
            page_content=contenido,
            metadata={"fuente": ruta.name, "fecha": "2026-11-13"},
        )
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="Borra el índice actual antes de reconstruirlo.",
    )
    args = parser.parse_args()

    if DESTINO.exists():
        if not args.force:
            sys.exit(
                f"{DESTINO} ya existe. Usá --force para reconstruirlo "
                "(cambia los IDs y hay que actualizar el evaluador)."
            )
        shutil.rmtree(DESTINO)

    vectorstore = indexar_corpus(
        cargar_documentos(), str(DESTINO), es_documento=True
    )
    vectorstore.add_documents(
        documents=[
            Document(
                page_content=POLITICA_ENVIOS[0],
                metadata={"fuente": "politica_envios.txt", "fecha": "2026-11-13"},
            )
        ],
        ids=["doc_nuevo_0"],
    )
    print("chunks:", vectorstore._collection.count())


if __name__ == "__main__":
    main()
