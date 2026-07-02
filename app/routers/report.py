"""Router de exportación del reporte a PDF (descarga directa, sin guardar copia)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Case, User
from app.services import report

router = APIRouter(prefix="/api", tags=["report"])


@router.get("/report/{case_id}")
def report_pdf(case_id: int, db: Session = Depends(get_db),
               current: User = Depends(get_current_user)):
    case = db.query(Case).filter(Case.id == case_id,
                                 Case.user_id == current.id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Caso no encontrado.")

    rec = json.loads(case.recomendacion_json or "{}")
    explic = json.loads(case.explicacion_json or "{}")
    usuario = getattr(current, "username", "usuario")

    pdf_bytes = report.build_report_pdf(case, rec, explic, usuario=usuario)
    filename = f"reporte_papascan_{case.id}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
