# Agente de delivery con RAG

Hola amigos, este es mi bitacora del gate 2, como podran notar hice la migracion de nuevo desde Deepseek hacia Gemini, debido a que decidi animarme a hacer el ejercicio del finetuneo, realmente me dolio esas 30 lucas que se me descontaron como deposito, aunque se que puedo tener un reembolso, pero aun asi. Todo por aprender mas sobre agentes.Este es un servicio de consultas sobre un corpus propio, con recuperación citada, filtro de inyección,
registro de costo y latencia, versionado de prompt y un punto de supervisión humana.
El corpus actual es el manual de operaciones; el agente de delivery usa además herramientas
de estado de envío, costo de envío y reembolso con aprobación humana.

## Requisitos

- Python 3.13
- Una clave de API de Gemini (Google AI Studio)
- El entorno virtual `venv` del repositorio

## Instalación

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Copiar `.env.example` a `.env` y completar los valores:

```text
GEMINI_API_KEY=tu_clave
GEMINI_MODEL=gemini-3.5-flash-lite
```

`.env` está en `.gitignore`: no se sube al repositorio.

## Índice

El índice persistido ya está en `vectorstore_ejemplo/` y se reutiliza en cada corrida.
No se reconstruye al arrancar.

Para reconstruirlo desde cero:

```powershell
python src\reindexar.py --force
```

Eso cambia los IDs de los chunks. Después hay que actualizar los IDs de
`src/evaluador_rag.py` y volver a generar el reporte.

## Consulta de punta a punta

```powershell
python src\servicio_gate2.py --pregunta "¿Cuánto tarda un envío nacional?"
```

La salida incluye `estado`, `respuesta`, `fuentes` y `trace_id`. El pipeline:

1. recupera del índice,
2. filtra documentos sospechosos por `page_content`,
3. corta sin llamar al modelo si no hay contexto limpio,
4. construye el prompt con la versión activa,
5. valida que la respuesta cite fuentes existentes,
6. registra latencia, tokens y costo sin guardar la pregunta ni la respuesta crudas.

## Evaluación de recuperación

```powershell
python src\evaluador_rag.py
```

Genera `resultados_evaluacion_rag.txt` con precisión, exhaustividad y F1 de los cuatro casos.

## Supervisión humana del prompt

```powershell
python src\grafo_supervision.py --verificar
```

Prueba pausa, aprobación y rechazo sin cambiar la versión activa. Para activar una versión nueva:

```powershell
python src\grafo_supervision.py
```

El comando pausa, muestra el diff y pide `aprobar` o `rechazar`. Solo una aprobación escribe
`.local/prompt_activo.json`, que leen el servicio y los agentes.

## Matriz de riesgos

```powershell
python src\matriz_riesgos.py
```

Genera `docs/matriz_riesgos.md` y `docs/matriz_riesgos.json` con los siete riesgos del
agente de delivery, su puntaje y el punto de supervisión asociado.

## Pruebas

```powershell
python -m pytest -q
python -m pytest tests\test_gate2.py -v
```

`tests/test_gate2.py` cubre los cuatro criterios no compensables: pipeline sin excepciones,
respuesta con cita válida, logs sin contenido crudo y supervisión que pausa y reanuda.

## Evidencia

- `docs/registro_prompts.json` y `docs/diff_prompts.txt`: historial y cambio del prompt.
- `docs/evidencias/supervision.json`: aprobación y rechazo verificados.
- `docs/matriz_riesgos.md`: matriz y controles.
- `docs/decision_personalizacion.md`: decisión RAG frente a fine-tuning y PEFT.
- `registro_latencia_costo_rag.jsonl`: consumo real por consulta, sin PII.

## Límites conocidos

- El corpus indexado es el manual de operaciones; no es un catálogo de delivery.
- Las herramientas de pedidos y envíos usan datos simulados.
- No se entrenó ningún modelo: la decisión de personalización fue RAG.
- El checkpointer de supervisión vive en memoria; no sobrevive a un reinicio.
