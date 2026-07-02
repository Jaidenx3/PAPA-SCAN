"""Configuración de la aplicación PapaScan (capa de explicación + API).

Lee de variables de entorno con valores por defecto razonables para el
despliegue local offline. Nada de esto debe apuntar a servicios en la nube.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent

# --------------------------------------------------------------------------- #
# Base de datos (PostgreSQL local)
# --------------------------------------------------------------------------- #
DB_USER = os.getenv("PAPASCAN_DB_USER", "postgres")
DB_PASSWORD = os.getenv("PAPASCAN_DB_PASSWORD", "postgres")
DB_HOST = os.getenv("PAPASCAN_DB_HOST", "127.0.0.1")  # IPv4 directo (ver nota OLLAMA_HOST)
DB_PORT = os.getenv("PAPASCAN_DB_PORT", "5432")
DB_NAME = os.getenv("PAPASCAN_DB_NAME", "papascan")
DATABASE_URL = os.getenv(
    "PAPASCAN_DATABASE_URL",
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}",
)

# --------------------------------------------------------------------------- #
# Autenticación (JWT)
# --------------------------------------------------------------------------- #
# En producción real, fijar PAPASCAN_SECRET_KEY por entorno (no usar el default).
SECRET_KEY = os.getenv("PAPASCAN_SECRET_KEY", "cambia-esta-clave-en-produccion-32+chars")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("PAPASCAN_TOKEN_MINUTES", "720"))  # 12 h

# --------------------------------------------------------------------------- #
# LLM local (Ollama, VLM multimodal)
# --------------------------------------------------------------------------- #
# 127.0.0.1 (IPv4) en vez de "localhost": en Windows "localhost" resuelve primero
# a IPv6 (::1), donde Ollama NO escucha, lo que añade ~2 s de rodeo con red y FALLA
# al desconectar la red (la pila IPv6 deja de rechazar limpio). 127.0.0.1 es loopback
# IPv4 directo: instantáneo y 100 % offline.
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
LLM_MODEL = os.getenv("PAPASCAN_LLM_MODEL", "qwen3-vl:2b")
LLM_TEMPERATURE = float(os.getenv("PAPASCAN_LLM_TEMPERATURE", "0.2"))
LLM_TIMEOUT_S = float(os.getenv("PAPASCAN_LLM_TIMEOUT", "120"))
# Ventana de contexto del LLM. La explicación envía DOS imágenes (foto + heatmap)
# que se expanden a ~5 k tokens; el default de Ollama (4096) se queda corto y la
# llamada falla con 400 (exceed_context_size) cayendo al respaldo. 8192 las cubre.
LLM_NUM_CTX = int(os.getenv("PAPASCAN_LLM_NUM_CTX", "8192"))

# --------------------------------------------------------------------------- #
# Almacenamiento local de archivos (imágenes, mapas de calor, reportes)
# --------------------------------------------------------------------------- #
STORAGE_DIR = Path(os.getenv("PAPASCAN_STORAGE", str(ROOT_DIR / "storage")))
UPLOADS_DIR = STORAGE_DIR / "uploads"
HEATMAPS_DIR = STORAGE_DIR / "heatmaps"
REPORTS_DIR = STORAGE_DIR / "reports"

# Umbral de confianza por debajo del cual se exige derivar a un técnico (brief).
LOW_CONFIDENCE_THRESHOLD = float(os.getenv("PAPASCAN_LOW_CONF", "0.60"))

# Gate de calidad (Vía A): si el área NO-foliar supera esta fracción, se considera
# que hay poca hoja / demasiado fondo -> se degrada la confianza y se pide repetir
# la foto (ver ValidatorAgent). Mismo criterio que la auditoría del dataset
# (config.ROI_MAX_NONFOLIAR_FRAC / src/data/inspection.py).
# NOTA: la segmentación HSV cuenta la tierra marrón como hoja, así que este gate es
# fuerte para fondos no-verdes/no-marrones (cielo, pared, mesa) y débil para SUELO.
# El caso de suelo marrón queda pendiente para la Vía B (mejorar src/data/roi.py).
MAX_NONFOLIAR_FRAC = float(os.getenv("PAPASCAN_MAX_NONFOLIAR", "0.60"))

# --- Rechazo "no es una hoja" (OOD barato, sin reentrenar) ---------------------
# El modelo solo conoce 3 clases de hoja, así que a una laptop/pared/cielo le pone
# una clase igual. Se rechaza combinando dos señales YA disponibles: la fracción
# foliar (verde/marrón por color) y la dispersión de las probabilidades (entropía).
# Dos niveles (ver ValidatorAgent._precheck):
#   1) DURO:      fraccion_foliar < NOLEAF_FOLIAR_HARD  -> no es hoja (sin mirar conf).
#   2) COMBINADO: fraccion_foliar < NOLEAF_FOLIAR_SOFT  Y  (entropía_norm > NOLEAF_ENTROPY
#                 O confianza < LOW_CONFIDENCE_THRESHOLD) -> no es hoja.
# El "Y" del nivel 2 protege a las hojas reales: una hoja limpia sobre fondo blanco
# da fraccion_foliar ~0.46 (>> SOFT), así que no se rechaza aunque su confianza baje.
# Umbrales iniciales; calibrar con scratchpad/calibracion_no_hoja.py y fotos reales.
NOLEAF_FOLIAR_HARD = float(os.getenv("PAPASCAN_NOLEAF_FOLIAR_HARD", "0.03"))
NOLEAF_FOLIAR_SOFT = float(os.getenv("PAPASCAN_NOLEAF_FOLIAR_SOFT", "0.15"))
NOLEAF_ENTROPY = float(os.getenv("PAPASCAN_NOLEAF_ENTROPY", "0.90"))  # entropía normalizada [0,1]

for _d in (STORAGE_DIR, UPLOADS_DIR, HEATMAPS_DIR, REPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
