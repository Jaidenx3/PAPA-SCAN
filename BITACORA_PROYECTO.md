# Bitácora del proyecto — PapaScan / AgriVision

> Documento para que otra persona (o su Claude Code) entienda **todo** el trabajo de
> estas sesiones: qué se hizo, qué **no** se pudo, y **por qué**. Está escrito en tono
> explicativo y honesto, no como una simple lista técnica. Si vas a retomar el proyecto,
> lee primero el **Resumen** y luego salta a **Lo que NO se pudo** (sección 5): ahí está
> el razonamiento que evita repetir investigación.
>
> Documentos hermanos: `ESTADO_PROYECTO.md` (estado técnico detallado por secciones) y
> `README.md`. Esta bitácora es la versión "para humanos" del porqué.

---

## 1. Resumen

**PapaScan** es un sistema para **diagnosticar enfermedades foliares de la papa** a partir
de una foto de una hoja. Distingue tres estados: **hoja sana**, **tizón temprano**
(*Alternaria solani*) y **tizón tardío** (*Phytophthora infestans*). Todo funciona
**100 % local y sin Internet**: las imágenes nunca salen del equipo.

El sistema tiene dos "cerebros":

- **AgriVision** — el modelo de visión. Una red neuronal convolucional (CNN,
  EfficientNet-B0) que clasifica la hoja y, con **Grad-CAM**, genera un "mapa de calor"
  que muestra en qué zonas de la hoja se fijó para decidir. Ya está **entrenado y
  guardado** (`artifacts/models/agrivision_v1_2026-06-18.pt`).
- **PapaScan** — la app web (FastAPI) que envuelve al modelo: recibe la foto, la pasa por
  la CNN + Grad-CAM, estima la severidad, consulta un **motor de reglas** (base de
  conocimiento curada) para la recomendación de manejo, y opcionalmente pide a un **LLM
  local** (Ollama + `qwen3-vl:2b`) que **explique en palabras** el mapa de calor. El LLM
  **solo explica**, nunca receta (por seguridad, las dosis salen siempre del motor de
  reglas).

Por dentro, PapaScan está organizado como un **sistema multiagente** (`app/multiagente/`):
un Coordinador reparte el trabajo entre agentes especialistas (Percepción, Validador,
Severidad, Agrónomo, Explicador, Conversacional) que se comunican por una "pizarra"
compartida. No reentrena nada; reutiliza los servicios existentes como herramientas.

**Estado en el que quedó:** la app está **completa y funcionando end-to-end** (registro/login,
diagnóstico, explicabilidad, recomendación, chat de seguimiento, historial, export a PDF).
Se le hizo un **rediseño visual completo** y **dos vistas según el rol** del usuario. Se
puede usar **desde el celular** mediante un túnel HTTPS. Quedaron **dos límites conocidos y
sin resolver** (el problema del fondo real y el filtro "no es hoja" sin calibrar), ambos
con la misma solución de fondo pendiente: reentrenar el modelo ("Vía B"). Todo esto se
explica en detalle abajo.

---

## 2. Cómo levantar el proyecto

Necesitas: **Docker Desktop**, **Python** con el entorno virtual del proyecto, y (para el
LLM) **Ollama** con el modelo `qwen3-vl:2b`. La base de datos corre en Docker; el resto en
tu máquina.

### Pasos (Windows / PowerShell)

```powershell
# 1) Abre Docker Desktop (la aplicación) y espera a que diga "Engine running".

# 2) Entra a la carpeta del proyecto y activa el entorno virtual.
cd "C:\Users\JAIRO\Desktop\PAPA-SCAN"
.\.venv\Scripts\Activate.ps1

# 3) Levanta PostgreSQL en segundo plano (la BD "papascan" se crea sola).
docker compose up -d
#    Verifica que esté arriba:  docker ps   (debe verse el contenedor papascan-db)

# 4) (Opcional pero recomendado) Ollama para las explicaciones del LLM.
#    Suele arrancar con el sistema. Verifica:  ollama list   (debe listar qwen3-vl:2b)
#    Si no está el modelo:  ollama pull qwen3-vl:2b

# 5) Arranca la app.
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Abre en el navegador de la PC: **http://localhost:8000**
Usuario de prueba: `agricultor_demo` / `papa1234` (o crea una cuenta nueva).

> **Nota offline importante:** NO fijes `OLLAMA_HOST` a `localhost`. Los defaults del
> proyecto usan `127.0.0.1` a propósito: en Windows `localhost` resuelve primero a IPv6
> (`::1`), donde Ollama no escucha, y al desconectar el wifi la explicación del LLM se cae
> al respaldo. Con `127.0.0.1` funciona sin Internet.

### Usarlo desde el celular (con cámara)

Para abrir la app en el teléfono y **tomar fotos con la cámara**, hace falta **HTTPS**
(los navegadores móviles bloquean la cámara en páginas no seguras). La forma que funcionó
es un **túnel de Cloudflare**. Con la app ya corriendo (paso 5), en **otra terminal**:

```powershell
cloudflared tunnel --url http://localhost:8000
```

Cloudflared imprime una **URL pública HTTPS** (algo como
`https://xxxx-xxxx.trycloudflare.com`). Ábrela en el celular y listo: la cámara funciona.
La app sigue corriendo 100 % local en tu PC; el túnel es solo el **puente** hacia afuera.
Ver la sección 4 para el porqué de todo esto.

> La URL del túnel gratuito **cambia cada vez que reinicias cloudflared**. Para una URL
> fija habría que configurar un túnel con nombre (requiere cuenta de Cloudflare y un
> dominio). Para pruebas puntuales, la URL temporal alcanza.

---

## 3. Lo que se hizo (con el porqué de cada cosa)

### 3.1 Rediseño visual completo
Se rediseñó toda la interfaz con un tema agro coherente llamado **"Campo"**: paleta de
verdes/tierra, **fuente Inter** (auto-alojada, sin CDN, para que funcione offline), login
nuevo, **sidebar con íconos**, topbar, todas las secciones repintadas y **responsive para
móvil** (la barra lateral se vuelve un cajón deslizante con botón ☰).
**Por qué:** la versión anterior se veía provisional y no daba confianza; una herramienta
que un agricultor o técnico va a usar en campo necesita verse clara y profesional. Se hizo
de forma **puramente visual**, sin tocar la lógica ni las llamadas a la API, para no
arriesgar la funcionalidad que ya andaba.

### 3.2 Vistas diferenciadas por rol (agricultor vs. técnico)
El sistema ya pedía un "rol" al registrarse, pero no hacía nada con él. Se le dio
**significado real** creando **dos experiencias distintas**:

- **Agricultor** (simple, orientado a la acción): un **semáforo** grande (🟢 sana /
  🟠 tizón temprano / 🔴 tizón tardío), lenguaje sencillo **sin jerga ni porcentajes
  crudos** (la confianza se muestra como "Alta / Media / Baja"), y una **checklist de
  "Qué hacer ahora"**. La explicabilidad se simplifica: solo el mapa de calor explicado
  en palabras.
- **Técnico** (auditoría): un **dashboard** con las métricas agrupadas — probabilidades,
  confianza, estado, severidad, área lesionada, IoU, capa Grad-CAM, versión del modelo,
  alerta de sesgo — más las **3 imágenes** (original / enmascarada / Grad-CAM) y el
  **diálogo entre los agentes** del sistema.

**Por qué:** un agricultor no necesita (ni le sirven) los números técnicos; necesita saber
qué pasa y qué hacer. Un técnico sí quiere auditar el modelo. Mismo diagnóstico, dos
presentaciones.

> **Aclaración importante sobre el rol:** es un **modo de vista**, **no** un control de
> seguridad. La diferencia se hace **en el frontend** (se ocultan bloques con CSS). Los
> datos "avanzados" igual viajan al navegador; simplemente no se muestran en la vista del
> agricultor. Es aceptable porque la app es local/offline, pero **no** hay que confundirlo
> con permisos reales: cualquiera con la sesión abierta podría ver los datos técnicos
> desde las herramientas del navegador. Si en el futuro se quiere seguridad de verdad,
> habría que filtrar en el backend según el rol.

### 3.3 Gate de calidad de la foto ("Vía A")
Cuando la foto tiene **poca hoja / demasiado fondo**, el sistema **baja la confianza** y
muestra un aviso de **"repite la foto acercando la hoja sobre fondo neutro"** en vez de dar
un diagnóstico dudoso. **Por qué:** una foto mala produce un diagnóstico malo; es más
honesto pedir una mejor foto que fingir seguridad. **Ojo:** este gate quedó como red de
seguridad **parcial**; en la sección 5 se explica por qué la señal que usa (color) no es
un buen medidor de "cuánta hoja hay".

### 3.4 Export de reporte a PDF (offline)
Se reemplazó el `window.print()` del navegador por un **PDF generado en el backend** con
**fpdf2** (Python puro, **100 % offline**). Incluye el diagnóstico, las 3 imágenes, la
interpretación del LLM (solo si existe), la recomendación con sus fuentes, la trazabilidad
y el disclaimer. **Por qué:** `window.print()` depende del navegador y da resultados
inconsistentes; un PDF real y controlado sirve como constancia y se puede compartir.

### 3.5 Correcciones de textos
- **Descripción de la zona Grad-CAM:** el texto que describe dónde miró el modelo tenía
  errores de concordancia ("hacia la centro") y decía cosas sin sentido para hojas sanas
  ("manchas concentradas" cuando no hay manchas). Se reescribió para que sea correcto y,
  en hojas sanas, use un texto neutro ("el modelo distribuyó su atención sobre la parte
  central de la hoja, sin un foco asociado a enfermedad").
- **Frase duplicada:** en la interpretación del PDF aparecía "El modelo se fijó en el
  modelo distribuyó…" (sujeto repetido). Se corrigió.

**Por qué:** son textos que ve el usuario final; un diagnóstico serio no puede tener frases
mal redactadas o sin sentido, resta credibilidad a todo lo demás.

### 3.6 Filtro "no es una hoja" (implementado, **sin calibrar**)
Se agregó un intento de detectar cuando la imagen **claramente no es una hoja** (una
laptop, una pared, una persona) para mostrar **"La imagen no parece una hoja de papa"** en
vez de un diagnóstico falso. La lógica combina dos señales que ya existen: la **fracción
foliar** (cuánto verde/marrón hay) y la **dispersión de las probabilidades** (si el modelo
está indeciso). Cuando dispara, el caso **no se guarda** en el historial (no tiene sentido
un "laptop = hoja sana" en el registro).
**Por qué (y su límite):** el modelo solo conoce 3 clases de hoja, así que a cualquier cosa
le pone una de las tres. Este filtro es un parche barato **sin reentrenar**. Funciona con
objetos obvios pero **se le escapan muchos casos reales** — ver sección 5. **Quedó sin
calibrar**: los umbrales son valores iniciales que hay que ajustar con fotos reales.

---

## 4. Acceso desde el celular (un logro que costó bastante)

**El objetivo** era poder abrir la app **desde el celular** y **tomar fotos de las hojas
con la cámara** para analizarlas en el momento (lo natural en campo). Para eso se agregaron
botones separados de **"📷 Tomar foto"** (abre la cámara) y **"🖼️ Subir de galería"**.

Conseguir que esto funcionara costó más de lo esperado, por dos dificultades encadenadas:

### Dificultad 1 — la red local no colaboró
La idea obvia era entrar desde el celular por la **IP local** de la PC (algo como
`http://192.168.x.x:8000`). No cargaba. Al diagnosticar, se encontró una **suma de
obstáculos**:
- El **firewall de Windows** bloqueaba las conexiones entrantes al puerto 8000.
- El **perfil de red** estaba como "público" (más restrictivo) en vez de "privado".
- El antivirus **eScan** trae **su propio cortafuegos**, independiente del de Windows, que
  también bloqueaba.
- Posible **aislamiento de clientes** del router (una función que impide que los
  dispositivos del wifi se vean entre sí).

Entre todos, el acceso por IP local quedó **inestable y poco confiable** — a veces entraba,
a veces no — y depurar cada capa una por una habría llevado mucho tiempo sin garantía.

### Dificultad 2 — la cámara exige HTTPS
Aunque se lograra entrar por IP local, **los navegadores móviles bloquean el acceso a la
cámara si la página no es HTTPS**. Y la IP local es HTTP (sin certificado). Es decir:
incluso resolviendo el firewall, la función principal (tomar fotos) **no iba a funcionar**.

### La solución — un túnel HTTPS de Cloudflare
Se usó **cloudflared** para crear un **túnel** que expone la app con una **URL pública
HTTPS**. Esto resolvió **las dos cosas de una vez**:
1. **Evita el firewall / red local**: el celular no entra por la LAN, sino por la URL
   pública; ya no importan el firewall de Windows, eScan ni el aislamiento del router.
2. **Es HTTPS**: por lo tanto la **cámara del celular funciona**.

Muy importante: **la app sigue corriendo 100 % local** en la PC. El túnel es solo el
**puente** que lleva las peticiones desde afuera hasta `localhost:8000`. El procesamiento
(CNN, Grad-CAM, LLM) sigue ocurriendo en tu máquina; las imágenes no se procesan en la nube.

### Limitación
La URL del túnel **gratuito es temporal**: **cambia cada vez que reinicias cloudflared**.
Para un uso permanente con una dirección fija habría que configurar un **túnel con nombre**
(named tunnel), lo que requiere una cuenta de Cloudflare y, típicamente, un dominio. Para
demos y pruebas, la URL temporal es suficiente.

---

## 5. Lo que NO se pudo, y por qué (la parte más importante)

Aquí está el razonamiento que **no** conviene volver a descubrir desde cero. Los dos
problemas que quedaron abiertos comparten la misma raíz.

### 5.1 El problema del FONDO real
El modelo hace **enmascarado de fondo por color**: antes de clasificar, intenta quedarse
solo con la hoja usando segmentación por color en HSV (verde/amarillo ∪ marrón). La métrica
`foliar_fraction` mide **qué fracción de la imagen es de ese color** y se usa como proxy de
"cuánta hoja hay".

**El problema:** ese proxy **no distingue una hoja de un fondo natural**, porque el fondo
del mundo real (pasto, tierra, madera, plantas, incluso piel) **también es verde o marrón**
y cae en los mismos rangos de color. Peor aún: una hoja limpia bien encuadrada **no llena**
todo el cuadro, así que puntúa **bajo**, mientras que un fondo cargado de vegetación puntúa
**alto**. La métrica termina midiendo lo contrario de lo que uno querría.

Esto se **midió** (prueba del 2026-07-01, 5 fotos, script `scratchpad/diagnostico_roi.py`):

| Foto | foliar% (la métrica) | verde% | marrón% |
|---|---|---|---|
| Hoja limpia sobre fondo **blanco** (el caso ideal) | **45.7 %** | 45.7 % | 0.0 % |
| Campo + cielo | 63.7 % | 26.4 % | 35.2 % |
| Mano sobre verde | 76.6 % | 52.2 % | 16.1 % |
| Madera | 64.5 % | 29.4 % | 42.6 % |
| Tierra | 29.7 % | 30.9 % | 13.1 % |

Fíjate en la contradicción: **la hoja "perfecta" (45.7 %) puntúa MÁS BAJO** que fondos que
no son hoja (campo 63.7 %, mano/verde 76.6 %, madera 64.5 %). O sea, la métrica premia al
fondo equivocado. Por eso el gate de calidad (Vía A) solo atrapa fondos extremos (tierra de
color muy fuera del verde) y **no** sirve para separar hoja de fondo verde/marrón.

**La causa de raíz:** el modelo fue **entrenado con el dataset PlantVillage**, que son fotos
de hojas sobre **fondo de laboratorio limpio y uniforme**. El modelo nunca vio fondos de
campo reales, así que:
1. no aprendió a ignorar un fondo complejo, y
2. la segmentación por color, pensada para ese escenario limpio, se rompe con la variedad
   del mundo real.

Por eso funciona muy bien con fotos "de catálogo" y falla con fotos tomadas en el campo.

### 5.2 El filtro "NO ES HOJA" se queda corto
El filtro de la sección 3.6 atrapa objetos obvios (una pared blanca, el cielo, una laptop
gris con poco color), pero **se le escapan casos reales**. Dos ejemplos concretos que se
probaron:
- **Laptop sobre una mesa de madera:** el modelo la clasificó con **99.8 % de confianza** y
  la fracción foliar dio **19 %**. No se rechazó.
- **Foto de un edificio / calle:** **60.4 % de confianza**, foliar **19 %**. Tampoco.

**Por qué se escapan:**
1. **El foliar se infla:** el mundo real (madera, vegetación de fondo, cielo) mete
   suficiente verde/marrón como para que la fracción foliar (19 % en estos casos) quede por
   encima de los umbrales de rechazo. La misma debilidad de 5.1.
2. **La confianza altísima es inatrapable:** cuando el modelo dice "99.8 %", ninguna señal
   de "está indeciso" (entropía / confianza baja) sirve, porque **no** está indeciso: está
   **seguro y equivocado**. Con solo señales de color simples, un objeto que el modelo
   clasifica con altísima confianza **no se puede filtrar** sin arriesgarse a rechazar
   hojas reales buenas.

En resumen: el filtro es un parche razonable para lo obvio, pero **no** es una solución
robusta, y por diseño **no puede serlo** con las señales baratas disponibles.

### 5.3 La solución de fondo a AMBOS problemas: la "Vía B" (reentrenar)
Los dos problemas anteriores **no se arreglan ajustando umbrales**; se arreglan
**reentrenando el modelo** para que aprenda a lidiar con fondos reales. Eso implica:
- **Mejorar la segmentación de hoja** para que no dependa solo del color (por ejemplo:
  aceptar marrón solo si está junto a verde, elegir la región por forma/centralidad y no
  por área, rechazar tonos de piel, o usar una segmentación figura-fondo más lista).
- **Y/o añadir una clase nueva** tipo "otros / no es hoja / fondo real", para que el modelo
  aprenda explícitamente a rechazar lo que no es una hoja de papa.
- **Descargar el dataset completo** y, sobre todo, **armar un set de validación con fotos de
  fondo REAL** (campo, mano, tierra, objetos), porque el test actual (PlantVillage) tiene
  fondo limpio y **no mide** este problema — da métricas excelentes que no reflejan el
  comportamiento en campo.
- **Reentrenar** manteniendo la coherencia entre entrenamiento e inferencia.

Es un **trabajo grande** (datos + entrenamiento + validación nueva) y por eso **quedó
pendiente**. Es la pieza que convertiría a PapaScan de "excelente con fotos de catálogo" a
"confiable en el campo".

---

## 6. Pendientes concretos para retomar

1. **Calibrar el filtro "no es hoja"** (rápido, no requiere reentrenar): usar el script
   `scripts/calibracion_no_hoja.py` con **fotos reales**. Se arman dos carpetas — una con
   cosas que NO son hoja (laptop, edificio, pared, mano, otras plantas…) y otra con hojas de
   papa reales — y el script muestra, por foto, la fracción foliar, la entropía, la confianza
   y si se rechazaría, además de un resumen de aciertos/errores. Con esos datos se ajustan los
   umbrales (`NOLEAF_FOLIAR_HARD`, `NOLEAF_FOLIAR_SOFT`, `NOLEAF_ENTROPY` en `app/settings.py`).
   **Ojo:** por lo explicado en 5.2, la calibración **mejora** los casos fáciles pero **no**
   va a atrapar la laptop a 99.8 %; eso es límite del método, no de los umbrales.
2. **Vía B — reentrenar el modelo** (grande, es la solución de fondo a los dos problemas de
   la sección 5): mejorar la segmentación y/o agregar una clase "otros", armar un set de
   validación con fondo real y reentrenar. Sin esto, PapaScan seguirá siendo muy bueno con
   fotos limpias y frágil con fotos de campo.

### Scripts de calibración disponibles (en el repo, reutilizables)
Ambos están en la carpeta **`scripts/`** del repositorio (versionados, no se pierden):
- `scripts/sanidad_gate.py` — revisa el umbral del **gate de calidad** (Vía A) con fotos.
  Uso: `python scripts/sanidad_gate.py <carpeta_con_fotos>`.
- `scripts/calibracion_no_hoja.py` — calibra el **filtro "no es hoja"** (sección 6, punto 1).
  Uso: `python scripts/calibracion_no_hoja.py --no-hojas <carpeta> --hojas <carpeta>`.

> Cada script trae arriba un comentario explicando qué hace y cómo se usa. Calculan la raíz
> del proyecto solos (a partir de su ubicación), así que funcionan en cualquier equipo con el
> venv activado. Ninguno reentrena nada: solo consumen el modelo `.pt` y **no** necesitan Ollama.

---

*Fin de la bitácora. Para el estado técnico por secciones (archivos exactos, decisiones de
implementación, umbrales, tablas de resultados), ver `ESTADO_PROYECTO.md`.*
