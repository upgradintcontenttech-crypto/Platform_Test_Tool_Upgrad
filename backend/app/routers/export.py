"""POST /api/export/docx"""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import Response

from ..models import ExportRequest
from ..services.docx_export import build_docx, safe_filename

router = APIRouter(prefix="/api/export", tags=["export"])

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.post("/docx")
async def export_docx(payload: ExportRequest) -> Response:
    data = build_docx(payload.content, payload.options, payload.include_source_line)
    name = safe_filename(payload.filename or payload.options.video_title)
    return Response(
        content=data,
        media_type=DOCX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}",
            "Content-Length": str(len(data)),
        },
    )
