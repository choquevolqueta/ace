import hashlib
import time #Latencia
import json #Registrar en jsonl la info
import uuid
from contextlib import contextmanager #administrador de contexto: ejecuta antes, durante y después de hacerse una acción
from datetime import datetime, timezone
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI #Modelo para instanciar gemini

from rag_indexer import cargar_vectorstore
from registro_prompts import obtener_activa
from seguridad_gate2 import (
    RESPUESTA_RETENIDA,
    SIN_CONTEXTO,
    construir_mensajes,
    citas_validas,
    detectar_inyeccion,
    filtrar_documentos,
    texto_respuesta,
)

load_dotenv()

#Plantilla histórica de la profe; el prompt activo ahora sale de registro_prompts.
def aprox_tokens(texto: str) -> int:
    return len(texto) // 4

#Latencia
@contextmanager #Administrador de contexto
def medir(tiempos: dict, etapa: str):
    """
    Cronometrar bloques de código (sin "ensuciar" la lógica)
    Uso:
        with medir(tiempos, "nombre_etapa"): #ej: "embedding_y_consulta"
            #Codigo que quiero medir
            retriever = vs.as_retriever....
            chunks = ....
    """
    #1.- ANTES del bloque with
    inicio = time.perf_counter() #empiezo a contar el tiempo

    #2.- PAUSA (yield): le cede el control al código que puse en el bloque de código dentro del with
    yield

    #3.- DESPUÉS del bloque with: cuando el código termina, vuelvo aquí y detengo el tiempo
    tiempos[etapa] = time.perf_counter() - inicio #Tiempo total en el que se ejecutó esa etapa/tarea

#Calculo de costos (tokens_entrada, tokens_salida, tarifa_entrada, tarifa_salida)
def calcular_costo(tokens_entrada: int, tokens_salida: int, tarifa_entrada_x1M: float = .3, tarifa_salida_x1M: float = 2.5) -> float:
    """
    Calcula el costo monetario real de la consulta con contexto de mi RAG
    """
    costo_entrada = (tokens_entrada / 1000000) * tarifa_entrada_x1M
    costo_salida = (tokens_salida / 1000000) * tarifa_salida_x1M

    return round(costo_entrada + costo_salida, 6)

def construir_registro(
    pregunta,
    k,
    version,
    respuesta,
    citas,
    tiempos,
    tokens,
    costo,
    estado,
    guardar_pregunta=False,
    trace_id=None,
    factor_crecimiento=None,
):
    respuesta = respuesta or ""
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "trace_id": trace_id,
        "estado": estado,
        "pregunta": pregunta if guardar_pregunta else None,
        "pregunta_len": len(pregunta),
        "k": k,
        "prompt_huella": version["huella"],
        "respuesta_len": len(respuesta),
        "respuesta_huella": hashlib.sha256(respuesta.encode("utf-8")).hexdigest()[:12],
        "citas_disponibles": citas,
        "fuentes": sorted({str(fuente) for fuente in citas.values()}),
        "tiempo_ms": {etapa: round(seg * 1000, 2) for etapa, seg in tiempos.items()},
        "tiempo_total_ms": round(sum(tiempos.values()) * 1000, 2),
        "factor_crecimiento": factor_crecimiento,
        "tokens": tokens,
        "costo_estimado_usd": None if costo is None else f"{costo:.6f}",
    }


#Registrar consulta
def registrar_consulta(
    vectorstore,
    pregunta: str,
    k: int = 3,
    modelo=None,
    ruta_registro=None,
    guardar_pregunta: bool = False,
) -> dict:
    """
    Ejecutar de punta a punta el proceso completo con RAG. (Recuperación + Prompt con contexto + Generación con Gemini),
    Medir la latencia de cada etapa y extraer los tokens consumidos (reales) y el costo de esto
    """
    tiempos = {} #Es donde voy a almacenar la latencia de cada etapa
    version = obtener_activa() #Prompt aprobado y activo (Bloque 32)
    trace_id = "trace-" + uuid.uuid4().hex[:8]

    if detectar_inyeccion(pregunta):
        texto = "Consulta detenida: la pregunta contiene instrucciones sospechosas."
        registro = construir_registro(
            pregunta=pregunta,
            k=k,
            version=version,
            respuesta=texto,
            citas={},
            tiempos={},
            tokens=None,
            costo=None,
            estado="revision_pendiente",
            guardar_pregunta=guardar_pregunta,
            trace_id=trace_id,
        )
        if ruta_registro is not None:
            guardar_registro_jsonl(registro, ruta_archivo=ruta_registro)
        return {
            "registro": registro,
            "respuesta": texto,
            "estado": "revision_pendiente",
            "citas": {},
        }

    chat_model = modelo or ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")
    
    #Etapa 1: Embed y la busqueda vectorial (Consulta a mi VS) - Acción Local
    with medir(tiempos, "embed_y_busqueda"):
        retriever = vectorstore.as_retriever(search_kwargs={"k": k})
        chunks = retriever.invoke(pregunta) #busqueda vectorial con Chroma

    limpios, sospechosos = filtrar_documentos(chunks)
    estado = "respondido"
    texto = ""
    citas = {}
    tokens_reales = None
    costo_usd = None
    factor_crecimiento = None

    if sospechosos:
        estado = "revision_pendiente"
        texto = "Consulta detenida: un documento requiere revisión humana antes de reintentar."
    elif not limpios:
        estado = "sin_evidencia"
        texto = SIN_CONTEXTO
    else:
        #Etapa 2: Armado del prompt (agregando el contexto/chunks formateados) - Acción Local
        with medir(tiempos, "armado_prompt"):
            mensajes, citas = construir_mensajes(pregunta, limpios, version["texto"])
            largo_prompt = sum(len(mensaje.content) for mensaje in mensajes)

        #Etapa 3: Generación de la respuesta con Gemini
        with medir(tiempos, "generacion"):
            respuesta = chat_model.invoke(mensajes)

        texto = texto_respuesta(respuesta.content)

        #respuesta tiene usage_metadata -> tokens se gastaron. 
        #respuesta["usage_metadata"]["input_tokens"], respuesta["usage_metadata"]["output_tokens"]
        tokens_reales = dict(respuesta.usage_metadata) if respuesta.usage_metadata else None

        if tokens_reales:
            costo_usd = calcular_costo(
                tokens_entrada = tokens_reales.get("input_tokens", 0),
                tokens_salida = tokens_reales.get("output_tokens", 0), #output_tokens YA INCLUYE tokens de razonamiento
                tarifa_entrada_x1M = .3,
                tarifa_salida_x1M = 2.5
            )

        if not citas_validas(texto, citas):
            estado = "revision_pendiente"
            texto = RESPUESTA_RETENIDA

        factor_crecimiento = round(largo_prompt / len(pregunta), 1) if pregunta else None

    registro = construir_registro(
        pregunta=pregunta,
        k=k,
        version=version,
        respuesta=texto,
        citas=citas,
        tiempos=tiempos,
        tokens=tokens_reales,
        costo=costo_usd,
        estado=estado,
        guardar_pregunta=guardar_pregunta,
        trace_id=trace_id,
        factor_crecimiento=f"{factor_crecimiento}x" if factor_crecimiento else None,
    )

    if ruta_registro is not None:
        guardar_registro_jsonl(registro, ruta_archivo=ruta_registro)

    return {"registro": registro, "respuesta": texto, "estado": estado, "citas": citas}

def guardar_registro_jsonl(registro: dict, ruta_archivo: str = "registro_latencia_costo_rag.jsonl"):
    """
    Guarda cada corrida/registro generado y lo agrega a un json
    """
    with open(ruta_archivo, "a", encoding="utf-8") as f: #agrego al final del archivo
        f.write(json.dumps(registro, ensure_ascii=False)+"\n")
    
    print(f"Registro guardado en {ruta_archivo}")

if __name__ == "__main__":
    CARPETA_DB = "vectorstore_ejemplo"
    K = 4
    vs = cargar_vectorstore(CARPETA_DB)

    pregunta = "¿Cuántos intentos hace el cliente ante un TimeoutError y cuánto espera entre cada uno?"

    # tiempos = {}
    # with medir(tiempos, "embed_y_busqueda"):
    #     retriever = vs.as_retriever(search_kwargs={"k": K})
    #     chunks = retriever.invoke(pregunta)

    # contexto, citas = formatear_contexto(chunks)
    # prompt_con_rag = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta) #Prompt con los chunks que recibimos de vs y la pregunta

    # print(f"Pregunta sola. Caracteres: {len(pregunta)}. Tokens Aprox: {aprox_tokens(pregunta)}")
    # print(f"Prompt con RAG. Caracteres: {len(prompt_con_rag)}. Tokens Aprox: {aprox_tokens(prompt_con_rag)}") #Ya incluye chunks
    # print("Factor de crecimiento:", round(len(prompt_con_rag) / len(pregunta), 1), "x")

    # print("Tiempos:", tiempos)

    resultado = registrar_consulta(vs, pregunta, K)
    print(resultado["registro"])

    guardar_registro_jsonl(resultado["registro"])

    """
    #Flujo normal:
    #Etapa 1: Embed y la busqueda vectorial (Consulta a mi VS) - Acción Local
    retriever = vectorstore.as_retriever(search_kwargs={"k": k})
    chunks = retriever.invoke(pregunta) #busqueda vectorial con Chroma

    #Etapa 2: Armado del prompt (agregando el contexto/chunks formateados) - Acción Local
    contexto, citas = formatear_contexto(chunks)
    prompt = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta)

    #Etapa 3: Generación de la respuesta con Gemini
    respuesta = chat_model.invoke(prompt)
    """
