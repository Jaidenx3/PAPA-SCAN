"""Genera el PDF del reporte de un caso (offline, con fpdf2).

Reconstruye el reporte desde los datos ya persistidos (tabla Case + KB) y las
imágenes en disco. No depende del DOM ni de internet. Usa la fuente core
(Helvetica, latin-1), que cubre el español; se sanean los caracteres fuera de
latin-1 (—, ·, ⚠, →, ≥, emojis) para no tener que embeber un .ttf.
"""
from __future__ import annotations

import json
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

_LABELS = {"sana": "Sana", "tizon_tardio": "Tizon tardio",
           "tizon_temprano": "Tizon temprano"}
_SCI = {"tizon_tardio": "Late Blight - Phytophthora infestans",
        "tizon_temprano": "Early Blight - Alternaria solani", "sana": "Healthy"}

# Reemplazos de caracteres fuera de latin-1 antes de escribir.
_SUBS = {"—": "-", "–": "-", "·": "-", "•": "-", "…": "...", "→": "->",
         "≥": ">=", "≤": "<=", "±": "+/-", "“": '"', "”": '"', "‘": "'",
         "’": "'", "⚠": "", "✓": "", "🥔": "", "🔬": ""}


def _t(txt) -> str:
    """Texto seguro para la fuente core (latin-1)."""
    s = "" if txt is None else str(txt)
    for a, b in _SUBS.items():
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


class _Report(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 8, "PapaScan - Reporte de diagnostico", ln=1)
        self.set_draw_color(200, 200, 200)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(130, 130, 130)
        self.cell(0, 8, f"Pagina {self.page_no()}", align="C")

    # -- helpers de contenido -------------------------------------------- #
    def h2(self, txt):
        self.ln(2)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(20, 20, 20)
        self._line(7, _t(txt))
        self.ln(1)

    def _line(self, h, txt):
        """multi_cell determinístico: X al margen izq., ancho efectivo, salto de línea."""
        self.set_x(self.l_margin)
        self.multi_cell(self.epw, h, txt, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def kv(self, k, v):
        # Fijar X al margen izq. y dar ancho explícito evita que el cursor derive
        # de fila en fila (si no, multi_cell arranca pegado al margen derecho y se
        # queda sin ancho -> "Not enough horizontal space").
        self.set_x(self.l_margin)
        self.set_font("Helvetica", "B", 10)
        self.cell(45, 6, _t(k), new_x=XPos.RIGHT, new_y=YPos.TOP)
        self.set_font("Helvetica", "", 10)
        ancho_valor = self.w - self.r_margin - (self.l_margin + 45)
        self.multi_cell(ancho_valor, 6, _t(v), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def para(self, txt):
        self.set_font("Helvetica", "", 10)
        self.set_text_color(40, 40, 40)
        self._line(5.5, _t(txt))
        self.ln(1)


def _add_images(pdf: _Report, paths: list[tuple[str, str]]) -> None:
    """Coloca las imágenes existentes en fila (título + imagen)."""
    disponibles = [(lbl, p) for lbl, p in paths if p and Path(p).exists()]
    if not disponibles:
        return
    w = (pdf.w - pdf.l_margin - pdf.r_margin - 6 * (len(disponibles) - 1)) / len(disponibles)
    x0, y0 = pdf.l_margin, pdf.get_y()
    pdf.set_font("Helvetica", "B", 8)
    for i, (lbl, _) in enumerate(disponibles):
        pdf.set_xy(x0 + i * (w + 6), y0)
        pdf.cell(w, 5, _t(lbl), align="C")
    y_img = y0 + 6
    for i, (_, p) in enumerate(disponibles):
        pdf.image(p, x=x0 + i * (w + 6), y=y_img, w=w)
    pdf.set_y(y_img + w + 4)   # avanza (imágenes ~cuadradas 224x224)


def build_report_pdf(case, rec: dict, explic: dict, usuario: str = "usuario") -> bytes:
    """Arma el PDF del caso y devuelve los bytes. `explic` puede venir vacío."""
    pdf = _Report(unit="mm", format="A4")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()

    # Metadatos
    fecha = case.created_at.strftime("%Y-%m-%d %H:%M") if case.created_at else "-"
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(110, 110, 110)
    pdf._line(5, _t(f"Caso #{case.id}  -  {fecha}  -  Usuario: {usuario}  "
                    f"-  Modelo: {case.version_modelo}"))
    pdf.ln(1)

    # Diagnóstico
    pdf.h2("Diagnostico")
    clase = case.diagnostico or ""
    pdf.kv("Clase", f"{_LABELS.get(clase, clase)}  ({_SCI.get(clase, '')})")
    pdf.kv("Confianza", f"{(case.confianza or 0) * 100:.1f} %  ({case.estado_confianza})")
    pdf.kv("Severidad", case.severidad or "-")
    pdf.kv("Atencion del modelo", case.zona_gradcam or "-")

    probs = json.loads(case.probabilidades_json or "{}")
    if probs:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(45, 6, "Probabilidades", new_x=XPos.RIGHT, new_y=YPos.TOP)
        pdf.set_font("Helvetica", "", 10)
        ancho_valor = pdf.w - pdf.r_margin - (pdf.l_margin + 45)
        pdf.multi_cell(ancho_valor, 6, _t("   ".join(
            f"{_LABELS.get(k, k)}: {v * 100:.1f}%" for k, v in probs.items())),
            new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)

    # Imágenes (original / enmascarada / Grad-CAM)
    _add_images(pdf, [("Original", case.imagen_path),
                      ("Enmascarada", case.masked_path),
                      ("Grad-CAM", case.overlay_path)])

    # Interpretación del LLM — SOLO si existe algo
    if explic and any((explic or {}).values()):
        pdf.h2("Interpretacion")
        etiquetas = {
            "resumen": "Resumen",
            "que_observo_el_modelo": "Que observo el modelo",
            "nivel_confianza": "Nivel de confianza",
            "que_hacer": "Que hacer",
            "alerta": "Alerta",
            "siguiente_paso": "Siguiente paso",
        }
        for campo, etiqueta in etiquetas.items():
            val = explic.get(campo, "")
            if val:
                pdf.para(f"{etiqueta}: {val}")

    # Recomendación
    pdf.h2("Recomendacion terapeutica")
    pdf.kv("Enfermedad", rec.get("enfermedad", "-"))
    pdf.kv("Severidad estimada", rec.get("severidad", "-"))
    pdf.kv("Estadio fenologico", rec.get("estadio_fenologico") or "-")
    pdf.kv("Region", rec.get("region") or "-")
    pdf.ln(1)
    for c in rec.get("controles", []):
        pdf.set_font("Helvetica", "B", 10)
        pdf._line(6, _t(c.get("titulo", "")))
        pdf.para(c.get("contenido", ""))
        if c.get("fuente"):
            pdf.set_font("Helvetica", "I", 8)
            pdf.set_text_color(120, 120, 120)
            pdf._line(5, _t("Fuente: " + c["fuente"]))
        pdf.ln(1)
    if rec.get("trazabilidad"):
        pdf.h2("Trazabilidad")
        pdf.para(rec["trazabilidad"])

    # Disclaimer
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(150, 60, 60)
    pdf._line(5, _t(
        "Uso responsable: PapaScan es una herramienta de apoyo y no reemplaza el "
        "criterio de un profesional. Las recomendaciones provienen de una base de "
        "conocimiento de referencia; ante dudas o antes de aplicar agroquimicos, "
        "consulta a un tecnico agronomo o a SENASA."))

    return bytes(pdf.output())
