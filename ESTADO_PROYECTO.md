# Estado del proyecto — Punto de retomar

> Documento de contexto para continuar otro día. Última actualización: 2026-07-02.

---

## 1. Visión general

Sistema de **3 capas** para diagnóstico de enfermedades foliares de papa, **100 % local y offline**:

1. **AgriVision** (modelo) — CNN (EfficientNet-B0) + Grad-CAM. Diagnostica 3 clases y explica visualmente. ✅ **Entrenado y guardado.**
2. **PapaScan** (capa de explicación + web) — app FastAPI que encadena CNN → Grad-CAM → severidad → motor de reglas → LLM, con interfaz web. ✅ **Construido y probado end-to-end.**
3. *(futuro)* LLM agrónomo de recomendaciones — la recomendación hoy la da un **motor de reglas** (no el LLM, por seguridad).

**El cerebro de PapaScan es multiagente** (`app/multiagente/`): un **Coordinador** (supervisor con plan determinístico) despacha 6 agentes especialistas — Percepción, Validador, Severidad, Agrónomo, Explicador, Conversacional — sobre una **pizarra compartida** (blackboard). Reutiliza los servicios existentes (`app.services.*`) como *herramientas*; no reentrena nada. Ver §9 para el detalle y el estado real de conexión con los routers. Frontend y API no cambian.

Specs: `agrivision_prompt (1).md` (modelo) y `brief_capa_explicacion.md` (capa LLM). Prototipos UI en `PROTOTIPOS DE INTERFAZ/`.

---

## 2. Qué está HECHO ✅

### Modelo AgriVision
- **VIGENTE: `artifacts/models/agrivision_v1_2026-06-18.pt` (v2, fondo enmascarado).** El anterior `..._2026-06-17.pt` (v1) queda como respaldo. La app toma el .pt más reciente por fecha.
- **Por qué v2:** el Grad-CAM de v1 reveló un **atajo de fondo** (en hojas sanas/tizón temprano el calor caía FUERA de la hoja). Se activó el enmascarado de fondo disease-agnostic (`ROI_BG_MASK_ENABLED=True`) y se reentrenó. Ahora el calor cae sobre la hoja/lesión (verificado: `outputs/v2_compare/`, `outputs/baseline_roi/`).
- **Test v2 (300 imgs, una vez): MCC=0.985, recall tizón tardío=0.97 (≥0.90 ✓), `listo_produccion=True`.** CV 5-fold MCC=1.000±0.000. 5 gráficos en `resultados/`.
- **No reentrenar para usar**: la inferencia solo carga el `.pt`.
- Hiperparámetros v2 (Optuna 40 trials, 13 pruned): lr=0.000599, batch=32, dropout=0.133, wd=0.00625, 5 bloques descongelados (98% de la red). Calibración T=0.5. Umbral sesgo=0.0 (con fondo enmascarado la masa-en-fondo de aciertos es ~0).

### App PapaScan (`app/`)
- **Backend FastAPI** completo: auth (JWT), diagnose, explain, chat, history.
- **PostgreSQL** BD `papascan` (tablas: users, cases, chat_messages). Columna `cases.masked_path` añadida con migración idempotente en `database.py` (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`).
- **LLM**: Ollama + `qwen3-vl:2b` (offline). Conexión por `127.0.0.1` (no `localhost`).
- **Frontend SPA** (`app/templates/index.html`, `app/static/`) — rediseñado como flujo tipo asistente:
  - Menú con 3 entradas: **Nuevo análisis** · **Asistente** · **Historial** (antes 5 pestañas que salían vacías).
  - Flujo: Nuevo análisis (subir + contenido educativo) → Diagnóstico (botón ← volver) → opciones **Explicabilidad** y **Recomendación** (cada una con ← volver).
  - **Explicabilidad** muestra 3 imágenes: original | **enmascarada** (lo que ve el modelo) | Grad-CAM. La enmascarada se genera en `predict.py` (`input_rgb`) y se sirve vía `/media`.
  - **Chat de seguimiento** en Explicabilidad y Recomendación (sincronizados, mismo caso) + pestaña **Asistente** = chat libre sin diagnóstico (`case_id` opcional, historial del cliente, no persistido). Cache-bust de estáticos con `?v=N` en index.html (subir N al editar css/js) — **hoy en `?v=15`**.
  - **Rediseño visual completo (tema "Campo") + vista diferenciada por rol** — ver §11. Login, sidebar con íconos, topbar y todas las secciones rediseñadas y responsive (drawer móvil). El **agricultor** ve un semáforo + checklist de acción; el **técnico** un dashboard de auditoría con métricas, las 3 imágenes y el diálogo entre agentes.
- **Motor de reglas** + KB curada (`app/knowledge_base/fito_kb.json`).
- **Probado end-to-end OK**: auth → diagnóstico → explicación LLM (multimodal, ~11s) → chat (con caso y libre) → historial.

---

## 3. Cómo arrancar todo (paso a paso)

```powershell
# 1. PostgreSQL (servicio) — normalmente ya arranca solo con Windows
Get-Service postgresql-x64-17    # debe estar Running

# 2. Ollama (servidor del LLM) — suele arrancar con el sistema
#    Verificar: debe responder en http://localhost:11434
ollama list                       # debe listar qwen3-vl:2b

# 3. App PapaScan  (NO fijar OLLAMA_HOST: el default 127.0.0.1 es offline-robusto)
cd "C:\Users\USER\Desktop\PROYECTO FINAL IA"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Abrir en el navegador: **http://localhost:8000**
- Desde otro dispositivo en la LAN: `http://<IP-de-la-PC>:8000`
- Usuario de prueba: `agricultor_demo` / `papa1234` (o crear cuenta nueva).

### Reentrenar el modelo (solo si se quiere otra versión)
```powershell
python scripts/01_train.py                 # pipeline completo (~45 min)
python scripts/01_train.py --smoke          # prueba rápida
python scripts/02_infer.py --image ruta.jpg # inferencia por CLI
python scripts/03_calibrate_bias.py         # recalibrar umbral de alerta de sesgo
```

---

## 4. Estructura del proyecto

```
config/config.py            Config del modelo (clases, rutas, umbrales)
src/                        Código del modelo AgriVision
  data/ models/ training/ evaluation/ inference/ utils/
scripts/                    01_train.py · 02_infer.py · 03_calibrate_bias.py
artifacts/models/           Modelo entrenado + metadatos
resultados/                 5 gráficos de evaluación
Train_Valid/  Test/         Dataset (1200 / 300 imágenes)

app/                        App PapaScan (capa de explicación + web)
  main.py settings.py database.py models.py schemas.py security.py deps.py
  services/   validation diagnosis severity rules_engine llm_client orchestrator
  routers/    auth diagnose explain chat history
  multiagente/              Motor multiagente (el "cerebro"; ver §9). CLI: python -m app.multiagente
    coordinator.py          Supervisor: plan determinístico, 2 fases (diagnóstico / explicación)
    web.py                  Puente FastAPI↔multiagente (mapea la pizarra al dict legado)
    core/    agent.py blackboard.py bootstrap.py media.py
    agents/  perception validator severity_agent agronomist explainer conversational
    tools/   registry vision severity knowledge explanation  (envuelven app.services.*)
  knowledge_base/fito_kb.json
  templates/index.html  static/css/styles.css  static/js/app.js
storage/                    uploads/ heatmaps/ (generados en runtime)
```

---

## 5. Configuración / credenciales (local)

| Qué | Valor |
|---|---|
| PostgreSQL | BD `papascan`, user `postgres`, pass `postgres`, puerto 5432 |
| Ollama | `http://localhost:11434`, modelo `qwen3-vl:2b` |
| App | puerto 8000 |
| GPU | RTX 5060 (Blackwell sm_120), torch nightly cu132 |

Todo configurable por variables de entorno (`PAPASCAN_*`, `OLLAMA_HOST`) — ver `app/settings.py`.

---

## 6. Decisiones y gotchas importantes (para no repetir investigación)

- **GPU RTX 50 (Blackwell)**: requiere torch **nightly cu132** (sm_120). NO instalar torch estable de PyPI.
- **bcrypt 5 ↔ passlib**: incompatibles. `app/security.py` usa **bcrypt directo** (no passlib).
- **qwen3-vl:2b quirk**: deja `content` VACÍO con system prompts largos o `format="json"` (mete todo en `thinking`). Solución aplicada: instrucción CONCRETA en el mensaje de USUARIO, sin `format=json`. El LLM **solo interpreta el mapa de calor**; los demás campos del JSON se arman determinísticamente (más fiable y más seguro).
- **Seguridad (brief)**: las recomendaciones vienen SOLO del motor de reglas, nunca del LLM. El LLM explica, no diagnostica ni receta.
- **Diagnóstico vs explicación separados**: `/diagnose` es rápido (sin LLM); `/explain/{id}` llama al LLM bajo demanda (capa opcional). Si el LLM falla, hay fallback determinístico.
- **`localhost` vs `127.0.0.1` (offline)**: usar SIEMPRE `127.0.0.1` para Ollama y PostgreSQL. En Windows `localhost` resuelve primero a IPv6 `::1` (donde Ollama no escucha): añade ~2 s de rodeo con red y, al desconectar el wifi, la conexión a `::1` deja de rechazarse limpio y el cliente HTTP falla → la explicación cae al respaldo determinístico (`disponible=False`). Los defaults en `app/settings.py` ya son `127.0.0.1`; el error del LLM ahora se registra (logger `papascan.llm`) en vez de tragarse.
- **Segmentación de hoja (roi.py) disease-agnostic**: la máscara une verde/amarillo ∪ marrón necrótico y rellena huecos (silueta sólida), para NO recortar la lesión. Sirve para el enmascarado de fondo (v2) y para la auditoría de sesgo. Flags en `config.py`: `ROI_BG_MASK_ENABLED=True`, `ROI_CROP_ENABLED=False`.
- **alerta_sesgo** del Grad-CAM: con v2 (fondo enmascarado) la masa-en-fondo de aciertos es ~0 → `umbral_sesgo_fondo=0.0`; la alerta casi no dispara (auditoría algo redundante). En v1 era 0.697.
- **Chat (`llm_client.chat`)**: el `content` vacío de qwen3-vl:2b es intermitente → se REINTENTA una vez; si sigue vacío se redirige (no se dice "caído"). Guardia off-topic con frase de rechazo FIJA en el turno de usuario. Dos prompts: `CHAT_SYSTEM_PROMPT` (chat de un caso) y `GENERAL_CHAT_SYSTEM_PROMPT` (pestaña Asistente, sin diagnóstico).

---

## 7. Pendientes / ideas para próximos días

- [ ] **Vía B — separar hoja de fondo sin depender solo del color (segmentación real).** La prueba del 2026-07-01 (ver §10) demostró que `foliar_fraction` por color HSV **no distingue hoja de fondo natural**: los fondos verdes/marrones (campo, madera, mano sobre verde) puntúan MÁS ALTO que una hoja limpia sobre blanco. Por eso el gate de la Vía A es solo una red de seguridad parcial. Pendiente real: mejorar `roi.leaf_mask()` con una señal que no sea color puro (p. ej. marrón válido solo si es adyacente a verde, elegir el componente por forma/centralidad/"verdor" no por área, rechazo de piel, o segmentación figura-fondo ligera) y **reentrenar** para mantener la coherencia train/inferencia + armar un set de validación con fondo real (el test PlantVillage es fondo limpio y no mide esto).
- [x] **Rediseño visual + vista por rol — HECHO** (ver §11). Queda pendiente solo la **verificación end-to-end en el navegador** de las dos vistas con una cuenta de cada rol (no pude lanzar el server en este entorno: falta `ollama`); recargar con caché limpia (`Ctrl+F5`, `?v=15`).
- [ ] **Validar la base de conocimiento `fito_kb.json`** (dosis/productos) con un ingeniero agrónomo / SENASA antes de uso real. Hoy son valores de referencia con disclaimer.
- [x] **Exportar reporte a PDF — HECHO.** Reporte generado en el **backend con `fpdf2`** (pure-Python, **100% offline**), servido por `GET /api/report/{case_id}` y descargado desde la sección Recomendación (reemplaza el `window.print()`). Incluye: diagnóstico, las 3 imágenes (original/enmascarada/Grad-CAM), interpretación del LLM (solo si existe), recomendación con fuentes, trazabilidad y disclaimer. Verificado con diagnóstico real y wifi apagado. Archivos: `app/services/report.py`, `app/routers/report.py`, `app/main.py`, `app/static/js/app.js`, `app/templates/index.html`, `requirements.txt`.
- [ ] Considerar `qwen3-vl:4b` si se quiere mejor calidad de explicación (cabe en la GPU).
- [ ] Opcional: estadio fenológico/región configurables por el usuario en la UI (hoy salen de la KB por defecto).
- [ ] Tests automatizados (pytest) del backend.

---

## 8. Estado al cerrar la sesión (2026-06-18)

Sesión del 18-jun-2026 (resumen de cambios):
1. **Fix offline**: Ollama/PostgreSQL ahora por `127.0.0.1` (el `localhost`→IPv6 rompía la explicación sin wifi). Error del LLM logueado, no tragado.
2. **Modelo v2** (`agrivision_v1_2026-06-18`): reentrenado con **enmascarado de fondo** porque el Grad-CAM de v1 reveló un atajo de fondo. Test MCC=0.985, recall tardío=0.97, listo_produccion=True. v1 conservado como respaldo.
3. **UI**: 3ª imagen (enmascarada) en Explicabilidad; rediseño a flujo asistente (Nuevo análisis → Diagnóstico → Explicabilidad/Recomendación con botones ← volver); contenido educativo; chat en Explicabilidad+Recomendación (sincronizado) y pestaña **Asistente** (chat libre).
4. **Chat**: manejo de respuesta vacía (reintento+redirección), guardia off-topic, prompt general para el chat libre.

- Todo probado end-to-end (vía API). Servidor y Ollama detenidos al cerrar (relanzar con la sección 3; NO fijar `OLLAMA_HOST` a localhost).
- Sin tareas a medio hacer ni código roto.
- Scripts de diagnóstico temporales en `scripts/_*.py` (baseline_roi, roi_preview, ejemplo_recorte, compare_overlays, test_chat) — auditables/borrables.
- **Pendiente sugerido**: ejecutar el flujo real en el navegador (recargar con caché limpia) para validación visual final.

---

## 9. Motor multiagente (`app/multiagente/`) — detalle y estado real

Reimplementación del "cerebro" de PapaScan con el patrón **supervisor + agentes especialistas sobre una pizarra compartida**. Introducido el 21-jun-2026 (commit `aab5972`, "Unifica el proyecto"). **No** reentrena ni reemplaza el modelo: envuelve `app.services.*` como *herramientas*.

### Piezas
- **`core/blackboard.py`** — `Blackboard`: memoria compartida de un caso (`data`, `flags`, `messages`). Los agentes NO se llaman entre sí: publican/leen aquí. `transcript()` deja el diálogo para trazabilidad.
- **`core/agent.py`** + **`tools/registry.py`** — clase base `Agent` y un `ToolRegistry`: las capacidades (CNN, reglas, LLM) se registran como herramientas con nombre y los agentes las invocan por nombre (desacople).
- **`coordinator.py`** — supervisor con **plan determinístico** (a propósito, robusto con un LLM pequeño). Dos fases, espejo de la API:
  - **Fase diagnóstico (sin LLM):** Percepción → Validador (pre-control) → Severidad → Agrónomo.
  - **Fase explicación (LLM opcional):** Explicador → Validador (post-control).
- **`web.py`** — puente FastAPI↔multiagente. Mapea la pizarra al **dict legado idéntico** que producía `orchestrator.run`. Expone `diagnosticar()`, `explicar()`, `responder()`.
- **CLI:** `python -m app.multiagente --image hoja.jpg [--no-llm] [--json] [--ask "..."]` — corre el flujo COMPLETO (diagnóstico + explicación) y puede imprimir el diálogo entre agentes.

### Los 6 agentes (`agents/`)
- **Percepción** — CNN AgriVision + Grad-CAM. Persiste medios (foto, enmascarada, overlay, heatmap) vía un `MediaSink` inyectado (web→carpetas de la app; CLI→`app/multiagente/outputs/`).
- **Validador** (crítico, idempotente) — *pre-control*: confianza baja o alerta de sesgo de fondo → marca **DERIVAR A TÉCNICO** (human-in-the-loop). *post-control*: verifica el invariante de seguridad (el "qué hacer" debe ser EXACTO del motor de reglas y el campo redactado por el LLM no debe traer dosis, vía regex). Si falla, **fuerza el respaldo determinístico**.
- **Severidad** — mide área lesionada + IoU activación-lesión. Incluye la **capa anti-falso-negativo** (commit `114e112`, 22-jun): si el veredicto es "sana" pero hay tejido lesionado ≥ umbral, degrada la confianza y marca DERIVAR A TÉCNICO.
- **Agrónomo** — recomienda SOLO desde la KB curada / motor de reglas; nunca inventa dosis ni productos.
- **Explicador** — único agente que genera texto libre (LLM multimodal local, solo interpreta el heatmap). Fallback determinístico si Ollama no responde.
- **Conversacional** — chat de seguimiento por caso o chat libre (pestaña Asistente).

### Estado de conexión con los routers
Los **tres** routers de la app web pasan por el motor multiagente (verificado en código):

| Router | Cómo llega al multiagente |
|---|---|
| `POST /api/diagnose` | ✅ `diagnose.py` → `orchestrator.run()` → `ma_web.diagnosticar()` → Coordinador (fase diagnóstico) |
| `POST /api/explain` | ✅ `ma_web.explicar` → Explicador + Validador |
| `POST /api/chat` | ✅ `ma_web` → Conversacional |

`app/services/orchestrator.py` **NO es el pipeline legado**: hoy es un *shim* de 3 líneas que delega en `ma_web.diagnosticar()` conservando la firma y el dict de salida de la versión anterior (por eso `diagnose.py` no tuvo que cambiar). La versión pipeline previa queda solo en el historial de git. La CLI (`python -m app.multiagente`) ejecuta el flujo multiagente completo (diagnóstico + explicación).

---

## 10. Gate de calidad ante fondo real — Vía A (HECHO)

Objetivo: cuando la foto tiene **poca hoja / mucho fondo no-foliar**, degradar la confianza y pedir **repetir la foto** en vez de dar un diagnóstico dudoso. No toca el input del modelo (no requiere reentrenar).

**Cómo funciona:**
- `tools/vision.py` calcula `fraccion_foliar` con `roi.foliar_fraction()` sobre la imagen **original** y la publica en la pizarra.
- `agents/validator.py` (`_precheck`): si `(1 - fraccion_foliar) > MAX_NONFOLIAR_FRAC` (settings, default **0.60**, env `PAPASCAN_MAX_NONFOLIAR`), añade el motivo, marca `derivar_a_tecnico` y degrada `estado_confianza` a `baja_confianza` (mismo patrón que el chequeo anti-falso-negativo del `SeverityAgent`).
- Se propaga `derivar_a_tecnico` + `motivo_calidad` por `web.py` → `DiagnoseResponse` (`schemas.py`, `routers/diagnose.py`).
- El frontend (`app.js`) muestra banner **"📷 Repite la foto acercando la hoja sobre fondo neutro"** (cache-bust `?v=7`).

**Archivos tocados:** `app/settings.py`, `app/multiagente/tools/vision.py`, `app/multiagente/agents/validator.py`, `app/multiagente/web.py`, `app/schemas.py`, `app/routers/diagnose.py`, `app/static/js/app.js`, `app/templates/index.html`.

**⚠ Límite conocido (medido, 2026-07-01):** `foliar_fraction` por color **NO es un proxy válido de "hoja dominante" contra fondos naturales verdes/marrones**. La métrica mide "cuánto del frame es verde o marrón", no "cuánta hoja hay", y los fondos naturales caen en esos mismos rangos HSV → los inflan; además `_fill_holes` puede subir el componente mayor por encima del color real. Resultado: una hoja limpia bien encuadrada puntúa BAJO (no llena el rectángulo) y los fondos malos puntúan ALTO → el gate protege contra el caso equivocado.

Prueba de sanidad (5 fotos, `scratchpad/diagnostico_roi.py`):

| archivo | foliar% (gate) | verde% | marrón% | n_comp | ¿dispara? (foliar<40%) |
|---|---|---|---|---|---|
| 1_hoja_blanco (hoja perfecta / fondo blanco) | 45.7% | 45.7% | 0.0% | 1 | No (pasa, por poco margen) |
| 2_campo_cielo | 63.7% | 26.4% | 35.2% | 15 | No (fondo NO atrapado) |
| 3_mano_verde | 76.6% | 52.2% | 16.1% | 24 | No (fondo NO atrapado) |
| 4_madera | 64.5% | 29.4% | 42.6% | 399 | No (fondo NO atrapado) |
| 5_tierra | 29.7% | 30.9% | 13.1% | 178 | Sí (único que dispara) |

Conclusión: el gate queda como **red de seguridad PARCIAL** — solo atrapa fondos extremos (tipo tierra pura de color fuera del verde) y evita el diagnóstico dudoso en esos casos. **NO** distingue una hoja limpia de un fondo verde/marrón cargado, y una hoja limpia alejada podría dar falso positivo. **La mejora real (separar hoja de fondo sin depender solo del color) es la Vía B** (ver §7). El código del gate se deja tal cual a propósito.

---

## 11. Rediseño visual + vista diferenciada por rol (HECHO, 2026-07-02)

Rediseño completo de la interfaz (tema agro **"Campo"**) y **dos experiencias distintas según el rol** del usuario. **Regla de oro respetada:** no se tocó la lógica de negocio, las llamadas a la API, ni ningún `id`/flujo que use `app.js`; todo es **aditivo y solo presentación**. Sin cambios de backend ni migración de BD.

### Rediseño visual (etapas 1-3)
- Tokens de diseño (`:root`) tema "Campo"; **fuente Inter self-hosted** (`app/static/fonts/inter-var.woff2`, sin CDN, offline).
- Login rediseñado, **sidebar con íconos SVG**, topbar sticky, todas las secciones repintadas.
- **Responsive**: sidebar como **drawer** con overlay y botón ☰ en móvil, targets táctiles grandes, grids que se apilan.

### Vista por rol (opción "roles con significado real")
- **Gating por CSS** con la clase `body.role-tecnico` (la fija `enterApp` leyendo `/api/auth/me`). Marcadores `.tecnico-only` / `.agricultor-only`. Badge de rol en la topbar (🔬 Técnico / 👨‍🌾 Agricultor).
- **Vista AGRICULTOR** (simple, orientada a la acción): banner "Resultado de tu hoja", **semáforo** grande (🟢 sana / 🟠 tizón temprano / 🔴 tizón tardío) con estado en palabras, **seguridad en texto** (Alta ≥0.80 / Media 0.60–0.80 / Baja <0.60, sin porcentajes crudos), **checklist "Qué hacer ahora"** generada desde los títulos de `recomendacion.controles` (marcable, no se persiste). Explicabilidad simplificada: solo el mapa de calor Grad-CAM explicado en palabras simples.
- **Vista TÉCNICO** (dashboard de auditoría): banner "🔬 Modo análisis técnico" con la versión del modelo; panel de **Predicción** (clase, nombre científico, confianza, barras de probabilidad) + panel **"Métricas de auditoría"** en tiles (predicción, confianza, estado de confianza, severidad, área lesionada, IoU, capa Grad-CAM, versión modelo, alerta de sesgo — con resaltado ámbar en baja confianza / sesgo). Las **3 imágenes** (original/enmascarada/Grad-CAM) y el **diálogo entre agentes** (transcript en consola colapsable). Los valores crudos se traducen a texto legible (`baja_confianza` → "Baja").

### Datos y límites
- **Reutiliza los datos que ya llegan.** Campos aditivos en `DiagnoseResponse` (`schemas.py`): `motivos_derivacion`, `severidad_detalle`, `transcript` (+ `derivar_a_tecnico`, `motivo_calidad` de la Vía A), mapeados en `web.py` (`_to_legacy`) y `routers/diagnose.py`. Todos opcionales con default.
- El gating por CSS **no es control de seguridad**: los datos avanzados viajan al cliente y se ocultan por CSS (aceptable en app local/offline).
- El **diálogo de agentes y los motivos NO se persisten** (sin migración de BD): en el **historial** el técnico ve lo que sí se guarda (predicción, confianza, estado, severidad, versión); área/IoU/motivos/diálogo salen vacíos o con placeholder.

### Archivos tocados
`app/templates/index.html`, `app/static/css/styles.css`, `app/static/js/app.js` (funciones aditivas `renderAgricultor` y `renderTecnico`; `enterApp` fija la clase de rol y el badge), `app/static/fonts/inter-var.woff2`, y los aditivos de backend ya citados. Cache-bust final **`?v=15`**.

**Pendiente:** verificación end-to-end en el navegador con una cuenta de cada rol (no se pudo lanzar el server aquí por falta de `ollama`).
