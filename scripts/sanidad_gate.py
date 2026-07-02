"""Sanidad del GATE DE CALIDAD (Vía A) — mide la fracción foliar de tus fotos.

QUÉ HACE: para cada foto imprime cuánta área es "hoja" según la segmentación por
color de roi.py y decide si el gate de calidad la marcaría para DERIVAR (repetir
foto). Sirve para ver dónde cae el corte (default 0.60) ANTES de fijarlo y para
detectar falsos positivos (hojas bien encuadradas que igual dispararían el gate).

CÓMO SE USA (con el venv del proyecto activado, desde la raíz del repo):
    python scripts/sanidad_gate.py <carpeta_con_fotos>
    python scripts/sanidad_gate.py <carpeta> --max 0.50   # probar otro umbral
    python scripts/sanidad_gate.py                         # usa .\fotos_prueba por defecto

Por cada imagen muestra:
  - fraccion_foliar (0..1): área "hoja" según la segmentación HSV de roi.py
  - no_foliar (1 - fraccion_foliar)
  - veredicto: DERIVAR (repetir foto) si no_foliar > MAX_NONFOLIAR_FRAC, si no OK

OJO: es el MISMO cálculo que usa el gate en producción (roi.foliar_fraction), así
que la tierra/madera marrón cuenta como "hoja" (límite conocido -> Vía B). No
reentrena nada y NO necesita Ollama.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# Raíz del proyecto = carpeta padre de scripts/ (portable en cualquier equipo).
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.data import roi  # noqa: E402

# Umbral por defecto: el mismo que app/settings.py (0.60). Se puede sobreescribir.
try:
    from app.settings import MAX_NONFOLIAR_FRAC as DEFAULT_MAX
except Exception:
    DEFAULT_MAX = 0.60

_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def fotos(carpeta: Path) -> list[Path]:
    return sorted(p for p in carpeta.rglob("*") if p.suffix.lower() in _EXTS)


def main() -> int:
    ap = argparse.ArgumentParser(description="Sanidad del gate de calidad (fraccion foliar).")
    ap.add_argument("carpeta", nargs="?", default="fotos_prueba",
                    help="Carpeta con las fotos a evaluar (default: .\\fotos_prueba).")
    ap.add_argument("--max", type=float, default=DEFAULT_MAX,
                    help=f"Umbral de no-foliar para DERIVAR (default: {DEFAULT_MAX}).")
    args = ap.parse_args()

    carpeta = Path(args.carpeta)
    if not carpeta.exists():
        print(f"ERROR: no existe la carpeta: {carpeta.resolve()}")
        print("Crea la carpeta y pon ahí tus fotos, o pasa una ruta como argumento.")
        return 2

    imgs = fotos(carpeta)
    if not imgs:
        print(f"No se encontraron imágenes en: {carpeta.resolve()}")
        return 1

    print(f"\nCarpeta : {carpeta.resolve()}")
    print(f"Umbral  : no_foliar > {args.max:.2f}  ->  DERIVAR (repetir foto)\n")
    print(f"{'archivo':<40} {'foliar':>8} {'no_foliar':>10}  veredicto")
    print("-" * 72)

    n_derivar = 0
    for p in imgs:
        try:
            pil = Image.open(p).convert("RGB")
            bgr = cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)
            frac = float(roi.foliar_fraction(bgr))
        except Exception as e:  # imagen corrupta u otro problema
            print(f"{p.name[:40]:<40} {'ERROR':>8}   {type(e).__name__}: {e}")
            continue

        no_foliar = 1.0 - frac
        derivar = no_foliar > args.max
        n_derivar += derivar
        estado = "DERIVAR (repetir foto)" if derivar else "OK"
        print(f"{p.name[:40]:<40} {frac*100:>7.1f}% {no_foliar*100:>9.1f}%  {estado}")

    print("-" * 72)
    print(f"Total: {len(imgs)} imágenes · {n_derivar} dispararían el gate · "
          f"{len(imgs) - n_derivar} pasarían.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
