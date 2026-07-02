r"""Calibración del filtro "NO ES UNA HOJA" (OOD) — al estilo de sanidad_gate.py.

QUÉ HACE: corre la CNN sobre dos carpetas de fotos reales y muestra, por imagen,
las señales que usa el filtro (fracción foliar, entropía normalizada, confianza) y
si la lógica actual la RECHAZARÍA. Al final resume aciertos/errores para ayudarte a
mover los umbrales (NOLEAF_FOLIAR_HARD / NOLEAF_FOLIAR_SOFT / NOLEAF_ENTROPY en
app/settings.py) con datos y no adivinando.

CÓMO SE USA (con el venv del proyecto activado, desde la raíz del repo):
    python scripts/calibracion_no_hoja.py --no-hojas "C:\ruta\fotos_no_hoja" --hojas "C:\ruta\fotos_hoja"

  - --no-hojas : carpeta con fotos que NO son hoja (laptop, pared, cielo, mano...).
                 Aciertos = cuántas se RECHAZAN (queremos alto).
  - --hojas    : carpeta con hojas de papa reales (idealmente variadas).
                 Errores = cuántas se rechazan por equivocación (queremos 0).
  Cualquiera de las dos es opcional. Puedes probar cortes SIN editar settings:
    --foliar-hard 0.03 --foliar-soft 0.20 --entropia 0.85 --low-conf 0.60

No reentrena nada; solo consume el modelo .pt. NO necesita Ollama (eso es el LLM).
Límite conocido: piel/madera (marrón) y otras plantas verdes NO se distinguen por
color, y un objeto clasificado con confianza altísima es inatrapable con estas
señales (ver BITACORA_PROYECTO.md, sección 5).
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# Raíz del proyecto = carpeta padre de scripts/ (portable en cualquier equipo).
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import diagnosis          # noqa: E402  (CNN + Grad-CAM)
from app.settings import (LOW_CONFIDENCE_THRESHOLD, NOLEAF_ENTROPY,      # noqa: E402
                          NOLEAF_FOLIAR_HARD, NOLEAF_FOLIAR_SOFT)
from src.data import roi                    # noqa: E402

_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def normalized_entropy(probs) -> float:
    ps = [p for p in probs if p > 0]
    if len(ps) <= 1:
        return 0.0
    return -sum(p * math.log(p) for p in ps) / math.log(len(probs))


def señales(pil: Image.Image):
    pred = diagnosis.diagnose(pil)
    probs = list(pred["probabilidades"].values())
    bgr = cv2.cvtColor(np.asarray(pil.convert("RGB")), cv2.COLOR_RGB2BGR)
    foliar = float(roi.foliar_fraction(bgr))
    return foliar, normalized_entropy(probs), float(pred["confianza"]), pred["clase_predicha"]


def rechaza(foliar, entropia, conf, hard, soft, ent, low):
    return foliar < hard or (foliar < soft and (entropia > ent or conf < low))


def procesar(carpeta: Path, th, esperado_rechazo: bool):
    """esperado_rechazo=True para la carpeta 'no-hojas' (deben rechazarse)."""
    imgs = sorted(p for p in carpeta.iterdir() if p.suffix.lower() in _EXTS)
    if not imgs:
        print(f"  (sin imágenes en {carpeta})")
        return 0, 0
    aciertos = 0
    print(f"  {'archivo':<34} {'foliar%':>8} {'entrop':>7} {'conf%':>6} {'clase':<14} {'¿rechaza?':>10}")
    print("  " + "-" * 86)
    for p in imgs:
        try:
            f, e, c, clase = señales(Image.open(p))
        except Exception as ex:  # imagen ilegible u otro fallo
            print(f"  {p.name[:34]:<34}  ERROR: {ex}")
            continue
        r = rechaza(f, e, c, *th)
        ok = (r == esperado_rechazo)
        aciertos += int(ok)
        marca = "RECHAZA" if r else "pasa"
        flag = "" if ok else "  <-- ERROR"
        print(f"  {p.name[:34]:<34} {f*100:8.1f} {e:7.2f} {c*100:6.0f} {clase:<14} {marca:>10}{flag}")
    return aciertos, len(imgs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-hojas", type=Path, help="carpeta de fotos que NO son hoja")
    ap.add_argument("--hojas", type=Path, help="carpeta de hojas de papa reales")
    ap.add_argument("--foliar-hard", type=float, default=NOLEAF_FOLIAR_HARD)
    ap.add_argument("--foliar-soft", type=float, default=NOLEAF_FOLIAR_SOFT)
    ap.add_argument("--entropia", type=float, default=NOLEAF_ENTROPY)
    ap.add_argument("--low-conf", type=float, default=LOW_CONFIDENCE_THRESHOLD)
    args = ap.parse_args()

    th = (args.foliar_hard, args.foliar_soft, args.entropia, args.low_conf)
    print("\n== Calibración filtro 'no es una hoja' ==")
    print(f"Umbrales: foliar_hard<{th[0]}  |  foliar_soft<{th[1]} Y (entropia>{th[2]} O conf<{th[3]})\n")

    if args.no_hojas:
        print(f"[NO-HOJAS] {args.no_hojas}  (aciertos = rechazadas)")
        a, n = procesar(args.no_hojas, th, esperado_rechazo=True)
        print(f"  -> rechazadas {a}/{n}" + (f"  ({a/n*100:.0f} % atrapadas)" if n else "") + "\n")

    if args.hojas:
        print(f"[HOJAS reales] {args.hojas}  (errores = rechazadas por equivocación)")
        a, n = procesar(args.hojas, th, esperado_rechazo=False)
        falsos = n - a
        print(f"  -> falsos rechazos {falsos}/{n}" + (f"  ({falsos/n*100:.0f} % de hojas perdidas)" if n else "") + "\n")

    if not args.no_hojas and not args.hojas:
        print("Nada que hacer: pasa --no-hojas y/o --hojas con carpetas de fotos.")
    print("Sugerencia: si se te escapan objetos no-hoja, sube foliar_soft o baja entropia;")
    print("si rechazas hojas buenas, baja foliar_soft. Recuerda: piel/madera (marrón) y otras")
    print("plantas verdes NO se distinguen por color (límite conocido, requiere Vía B / OOD).")


if __name__ == "__main__":
    main()
