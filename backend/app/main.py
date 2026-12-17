import os
from contextlib import asynccontextmanager
from io import BytesIO
from typing import List, Literal

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.auth import router as auth_router
from app.core.limiter import limiter
from app.database import get_db, initialize_database
from app.models.persistence import AnalysisRecord, LeadRecord, User
from app.models.schemas import AnalysisPage, AnalysisSummary, LeadRequest
from app.services.analyzer import analyze_text
from app.services.auth import get_current_user
from app.services.document_parser import UnsupportedDocumentError, extract_text
from app.services.report import build_pdf


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="SSR Readiness Score API",
    version="0.1.0",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

DEFAULT_FRONTEND_ORIGINS = ",".join(
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in range(3000, 3006)
)
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", DEFAULT_FRONTEND_ORIGINS).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def validate_request_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and origin
        and origin not in FRONTEND_ORIGINS
    ):
        return JSONResponse(
            status_code=403, content={"detail": "Request origin is not allowed."}
        )
    return await call_next(request)


app.include_router(auth_router)

MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "20")) * 1024 * 1024


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


# ── Document analysis ─────────────────────────────────────────────────────────

@app.post("/api/v1/analyze")
@limiter.limit("10/minute")
async def analyze(
    request: Request,
    file: UploadFile = File(...),
    profile_file: UploadFile | None = File(default=None),
    evidence_files: list[UploadFile] | None = File(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    uploads = [(file, True)]
    if profile_file is not None:
        uploads.append((profile_file, False))
    uploads.extend((ev, False) for ev in evidence_files or [])

    documents: list[tuple[str, bytes]] = []
    total_bytes = 0
    for upload, required in uploads:
        filename = upload.filename or "upload"
        if not filename.lower().endswith((".pdf", ".docx")):
            raise HTTPException(415, "Upload PDF or DOCX documents only.")
        content = await upload.read()
        if not content:
            label = "The SSR file" if required else f"Optional file {filename!r}"
            raise HTTPException(400, f"{label} is empty.")
        total_bytes += len(content)
        if total_bytes > MAX_BYTES:
            raise HTTPException(
                413,
                f"Combined upload exceeds the {MAX_BYTES // (1024 * 1024)} MB limit.",
            )
        documents.append((filename, content))

    main_filename, main_content = documents[0]
    profile_document = documents[1] if profile_file is not None else None
    evidence_uploads = documents[2:] if profile_file is not None else documents[1:]

    try:
        text = extract_text(main_filename, main_content)
        evidence_documents = [
            (name, extract_text(name, ev_content))
            for name, ev_content in evidence_uploads
        ]
        profile_text = (
            extract_text(*profile_document) if profile_document is not None else None
        )
    except UnsupportedDocumentError as exc:
        raise HTTPException(415, str(exc))
    except Exception:
        raise HTTPException(
            400, "Could not read this document. Check that it is a valid PDF or DOCX."
        )

    if not text.strip():
        raise HTTPException(
            422,
            "No readable text found. This may be a scanned PDF; OCR is not enabled.",
        )

    result = analyze_text(
        text,
        main_filename,
        profile_text=profile_text,
        profile_filename=profile_document[0] if profile_document else None,
        evidence_documents=evidence_documents,
    ).model_copy(update={"institution_name": user.institution_name})

    result_data = result.model_dump(mode="json")
    db.add(
        AnalysisRecord(
            analysis_id=result.analysis_id,
            institution_name=user.institution_name,
            filename=result.filename,
            overall_score=result.overall_score,
            readiness_level=result.readiness_level,
            result=result_data,
        )
    )
    db.commit()
    return result_data


# ── PDF report ────────────────────────────────────────────────────────────────

class ReportRequest(BaseModel):
    result: dict


@app.post("/api/v1/report")
def report(body: ReportRequest, _: User = Depends(get_current_user)):
    pdf = build_pdf(body.result)
    return StreamingResponse(
        BytesIO(pdf),
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="ssr-readiness-report.pdf"'
        },
    )


# ── Analysis history ──────────────────────────────────────────────────────────

@app.get("/api/v1/analyses", response_model=AnalysisPage)
def list_analyses(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort: Literal["newest", "oldest", "score_desc", "score_asc"] = Query(default="newest"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Return a paginated list of analyses for the authenticated user's institution.

    Access rule: a user may only retrieve analyses whose institution_name
    matches their own institution_name as stored on the User record.  This
    means two users who registered under the same institution share history,
    and no user can retrieve another institution's analyses.
    """
    base = select(AnalysisRecord).where(
        AnalysisRecord.institution_name == user.institution_name
    )

    order_col = {
        "newest":     AnalysisRecord.created_at.desc(),
        "oldest":     AnalysisRecord.created_at.asc(),
        "score_desc": AnalysisRecord.overall_score.desc(),
        "score_asc":  AnalysisRecord.overall_score.asc(),
    }[sort]

    total: int = db.scalar(
        select(func.count()).select_from(AnalysisRecord).where(
            AnalysisRecord.institution_name == user.institution_name
        )
    ) or 0

    rows = db.execute(
        base.order_by(order_col).limit(limit).offset(offset)
    ).scalars().all()

    items = [
        AnalysisSummary(
            analysis_id=r.analysis_id,
            institution_name=r.institution_name,
            filename=r.filename,
            overall_score=r.overall_score,
            readiness_level=r.readiness_level,
            created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]

    return AnalysisPage(items=items, total=total, limit=limit, offset=offset)


@app.get("/api/v1/analyses/{analysis_id}")
def get_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Return the full result blob for one analysis.

    Returns 404 (not 403) when the record exists but belongs to a different
    institution, to avoid leaking that the analysis ID exists.
    """
    record = db.get(AnalysisRecord, analysis_id)
    if record is None or record.institution_name != user.institution_name:
        raise HTTPException(404, "Analysis not found.")
    # Return the stored result dict directly — it never contains uploaded source docs.
    return record.result


# ── Lead capture ──────────────────────────────────────────────────────────────

@app.post("/api/v1/leads", status_code=201)
def create_lead(
    body: LeadRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """
    Persist a consent-based contact request.

    Duplicate emails are accepted — a user may re-submit with an updated
    designation or institution without being blocked.
    """
    if not body.consent:
        raise HTTPException(400, "Consent is required to submit this form.")
    db.add(
        LeadRecord(
            name=body.name,
            official_email=body.official_email,  # already normalised by validator
            institution=body.institution,
            designation=body.designation,
            consent=body.consent,
        )
    )
    db.commit()
    return {"status": "received"}
