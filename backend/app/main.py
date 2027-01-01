"""FastAPI backend for BriefReady — all 8 modules & PDF export."""

import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any

from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Query, Request

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from .database import Base, engine, get_db, SessionLocal
from .models import (
    Project,
    RequestRevision,
    Finding,
    Question,
    LibraryQuestion,
    ChecklistItem,
    ScopeItem,
    DependencyEdge,
    BriefVersion,
    ScopeChange,
    ActivityLog,
    AppSetting,
)
from .schemas import (
    ProjectCreate,
    ProjectUpdate,
    FindingCreate,
    FindingUpdate,
    QuestionCreate,
    QuestionResponseInput,
    QuestionUpdate,
    LibraryQuestionCreate,
    LibraryQuestionUpdate,
    ChecklistItemCreate,
    ChecklistItemUpdate,
    ScopeItemCreate,
    DependencyEdgeCreate,
    BriefVersionUpdate,
    ApprovalInput,
    ScopeChangeCreate,
    ScopeChangeUpdate,
    SettingsUpdate,
    PublicRespondSubmit,
)
from .analyzer import (
    DIMENSIONS,
    STAGES,
    mask_sensitive_info,
    analyze_request,
    suggest_library_questions,
    build_brief_sections,
    compute_readiness,
    build_default_dependencies,
    analyze_scope_change,
    llm_scope_change,
    compare_brief_versions,
)
from .pdf_generator import generate_brief_pdf
from .seed import seed_database
import os
from .llm import ask_json, resolve

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

Base.metadata.create_all(bind=engine)


def _ensure_share_columns():
    """Safely add share-link columns to existing SQLite DBs without losing data."""
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(projects)")).fetchall()}
        if "share_token" not in cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN share_token VARCHAR(64)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_projects_share_token ON projects (share_token)"))
        if "share_enabled" not in cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN share_enabled BOOLEAN NOT NULL DEFAULT 0"))
        if "share_submitted_at" not in cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN share_submitted_at DATETIME"))
        sc_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(scope_changes)")).fetchall()}
        if "comparison_rows" not in sc_cols:
            conn.execute(text("ALTER TABLE scope_changes ADD COLUMN comparison_rows JSON NOT NULL DEFAULT '[]'"))
        if "impact_detail" not in sc_cols:
            conn.execute(text("ALTER TABLE scope_changes ADD COLUMN impact_detail JSON NOT NULL DEFAULT '{}'"))
        if "severity" not in sc_cols:
            conn.execute(text("ALTER TABLE scope_changes ADD COLUMN severity VARCHAR(24) NOT NULL DEFAULT 'Medium'"))


if str(engine.url).startswith("sqlite"):
    _ensure_share_columns()

with SessionLocal() as _seed_db:
    seed_database(_seed_db)

app = FastAPI(title="BriefReady API", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _utcnow():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if dt else None


def _get_settings_dict(db: Session) -> Dict[str, str]:
    rows = db.query(AppSetting).all()
    return {r.key: r.value for r in rows}


def _log(db: Session, project_id: int, action: str, details: str = ""):
    db.add(ActivityLog(project_id=project_id, action=action, details=details))


def _serialize_project_summary(p: Project) -> Dict[str, Any]:
    counts = {"Confirmed": 0, "Unclear": 0, "Missing": 0, "Inferred": 0}
    for f in p.findings:
        counts[f.classification] = counts.get(f.classification, 0) + 1
    open_qs = sum(1 for q in p.questions if q.status == "open")
    open_blockers = sum(1 for q in p.questions if q.status == "open" and q.priority == "Blocker")
    latest_brief = p.brief_versions[0] if p.brief_versions else None
    readiness = compute_readiness(p.findings, p.questions)
    return {
        "id": p.id,
        "title": p.title,
        "client_name": p.client_name,
        "project_type": p.project_type,
        "status": p.status,
        "pii_masked_count": p.pii_masked_count,
        "analysis_engine": p.analysis_engine,
        "summary": p.summary,
        "counts": counts,
        "total_findings": len(p.findings),
        "open_questions": open_qs,
        "open_blockers": open_blockers,
        "readiness_percent": readiness["overall_percent"],
        "latest_brief_version": latest_brief.version_number if latest_brief else 0,
        "latest_approval_status": latest_brief.approval_status if latest_brief else "None",
        "created_at": _iso(p.created_at),
        "updated_at": _iso(p.updated_at),
    }


def _serialize_project_detail(p: Project, db: Session) -> Dict[str, Any]:
    summary = _serialize_project_summary(p)
    readiness = compute_readiness(p.findings, p.questions)
    lib_qs = db.query(LibraryQuestion).all()
    suggestions = suggest_library_questions(
        p.masked_request or p.original_request,
        p.findings,
        lib_qs,
        [q.text for q in p.questions],
    )

    summary.update({
        "original_request": p.original_request,
        "masked_request": p.masked_request,
        "pii_findings": p.pii_findings or [],
        "share_token": p.share_token if p.share_enabled else None,
        "share_enabled": bool(p.share_enabled),
        "share_submitted_at": _iso(p.share_submitted_at),
        "last_analyzed_at": _iso(p.last_analyzed_at),
        "readiness": readiness,
        "revisions": [
            {
                "id": r.id,
                "label": r.label,
                "raw_text": r.raw_text,
                "masked_text": r.masked_text,
                "is_original": r.is_original,
                "created_at": _iso(r.created_at),
            }
            for r in p.revisions
        ],
        "findings": [
            {
                "id": f.id,
                "dimension": f.dimension,
                "title": f.title,
                "description": f.description,
                "classification": f.classification,
                "source_excerpt": f.source_excerpt,
                "source_type": f.source_type,
                "conflict_note": f.conflict_note,
                "verified_by_human": f.verified_by_human,
                "stage": f.stage,
                "priority": f.priority,
                "updated_at": _iso(f.updated_at),
            }
            for f in p.findings
        ],
        "questions": [
            {
                "id": q.id,
                "finding_id": q.finding_id,
                "library_question_id": q.library_question_id,
                "dimension": q.dimension,
                "text": q.text,
                "priority": q.priority,
                "why_it_matters": q.why_it_matters,
                "status": q.status,
                "client_response": q.client_response,
                "responded_at": _iso(q.responded_at),
            }
            for q in p.questions
        ],
        "suggested_library_questions": [
            {
                "id": lq.id,
                "short_name": lq.short_name,
                "question_text": lq.question_text,
                "dimension": lq.dimension,
                "priority": lq.priority,
                "why_it_matters": lq.why_it_matters,
            }
            for lq in suggestions
        ],
        "checklist_items": [
            {
                "id": c.id,
                "finding_id": c.finding_id,
                "title": c.title,
                "dimension": c.dimension,
                "stage": c.stage,
                "origin": c.origin,
                "status_label": c.status_label,
                "is_blocker": c.is_blocker,
                "completed": c.completed,
                "notes": c.notes,
            }
            for c in p.checklist_items
        ],
        "scope_items": [
            {
                "id": s.id,
                "category": s.category,
                "title": s.title,
                "details": s.details,
                "source_label": s.source_label,
            }
            for s in p.scope_items
        ],
        "dependencies": [
            {
                "id": e.id,
                "source_finding_id": e.source_finding_id,
                "target_finding_id": e.target_finding_id,
                "reason": e.reason,
            }
            for e in p.dependencies
        ],
        "brief_versions": [
            {
                "id": b.id,
                "version_number": b.version_number,
                "title": b.title,
                "sections": b.sections or {},
                "outstanding_questions": b.outstanding_questions or [],
                "approval_status": b.approval_status,
                "approval_note": b.approval_note,
                "approved_by": b.approved_by,
                "approved_at": _iso(b.approved_at),
                "change_summary": b.change_summary,
                "created_at": _iso(b.created_at),
            }
            for b in p.brief_versions
        ],
        "scope_changes": [
            _serialize_scope_change(sc, p)
            for sc in p.scope_changes
        ],
        "activities": [
            {
                "id": a.id,
                "action": a.action,
                "details": a.details,
                "created_at": _iso(a.created_at),
            }
            for a in p.activities[:40]
        ],
    })
    return summary


def _run_analysis_into_project(db: Session, project: Project, is_reanalysis: bool = False):
    """Run AI/built-in analysis, refresh findings/questions/checklist/dependencies while preserving answered QA."""
    settings = _get_settings_dict(db)
    answered_qa = [
        {"question": q.text, "answer": q.client_response, "dimension": q.dimension}
        for q in project.questions
        if q.status == "answered" and q.client_response.strip()
    ]
    try:
        analysis = analyze_request(project.masked_request or project.original_request, answered_qa, settings)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    project.project_type = analysis.get("project_type", project.project_type)
    project.summary = analysis.get("summary", "")
    project.analysis_engine = analysis.get("engine", "builtin-structured")
    project.last_analyzed_at = _utcnow()

    # Preserve manually verified/created findings on reanalysis if marked verified_by_human
    preserved_titles = set()
    if is_reanalysis:
        for old_f in list(project.findings):
            if old_f.verified_by_human or old_f.source_type == "manual":
                preserved_titles.add(old_f.title.lower())
            else:
                db.delete(old_f)
        for old_c in list(project.checklist_items):
            if not old_c.completed and old_c.origin != "Manual":
                db.delete(old_c)
        for old_e in list(project.dependencies):
            db.delete(old_e)
        for old_q in list(project.questions):
            if old_q.status == "open":
                db.delete(old_q)
        db.flush()

    created_findings = list(project.findings)
    finding_by_title = {f.title: f for f in created_findings}

    for fdata in analysis.get("findings", []):
        if fdata["title"].lower() in preserved_titles:
            continue
        f = Finding(
            project_id=project.id,
            dimension=fdata["dimension"] if fdata["dimension"] in DIMENSIONS else DIMENSIONS[0],
            title=fdata["title"],
            description=fdata.get("description", ""),
            classification=fdata.get("classification", "Unclear"),
            source_excerpt=fdata.get("source_excerpt", ""),
            source_type=fdata.get("source_type", "original_request"),
            conflict_note=fdata.get("conflict_note", ""),
            verified_by_human=False,
            stage=fdata.get("stage", "Quotation") if fdata.get("stage") in STAGES else "Quotation",
            priority=fdata.get("priority", "Important"),
        )
        db.add(f)
        db.flush()
        created_findings.append(f)
        finding_by_title[f.title] = f

        origin = "Client confirmation" if f.source_type == "client_response" else ("Original request" if f.source_excerpt else "Analysis gap")
        db.add(
            ChecklistItem(
                project_id=project.id,
                finding_id=f.id,
                title=f.title,
                dimension=f.dimension,
                stage=f.stage,
                origin=origin,
                status_label=f.classification,
                is_blocker=(f.priority == "Blocker" and f.classification in ("Missing", "Unclear")),
                completed=False,
                notes=f.conflict_note or "",
            )
        )

    # Refresh scope items only on initial run
    if not is_reanalysis:
        for f in created_findings:
            if f.classification == "Confirmed":
                db.add(ScopeItem(project_id=project.id, category="included", title=f.title, details=f.description, source_label="Original request"))
            elif f.classification == "Inferred":
                db.add(ScopeItem(project_id=project.id, category="unapproved", title=f.title, details=f.description, source_label="AI inference (unconfirmed)"))

    for qdata in analysis.get("questions", []):
        linked = finding_by_title.get(qdata.get("finding_title", ""))
        db.add(
            Question(
                project_id=project.id,
                finding_id=linked.id if linked else None,
                dimension=qdata.get("dimension", "Scope and Deliverables"),
                text=qdata["text"],
                priority=qdata.get("priority", "Important"),
                why_it_matters=qdata.get("why_it_matters", ""),
                status="open",
            )
        )

    for edge in build_default_dependencies(created_findings):
        db.add(DependencyEdge(project_id=project.id, **edge))

    db.flush()
    db.refresh(project)

    # Auto-create a brief version if none exists yet
    if not project.brief_versions:
        sections = build_brief_sections(project, project.findings, project.questions)
        db.add(
            BriefVersion(
                project_id=project.id,
                version_number=1,
                title=f"{project.title} — Project Brief v1",
                sections=sections,
                outstanding_questions=[
                    {"priority": q.priority, "dimension": q.dimension, "text": q.text}
                    for q in project.questions
                    if q.status == "open"
                ],
                approval_status="Pending",
                change_summary="Initial generated brief",
            )
        )


def _serialize_scope_change(sc: ScopeChange, p: Project) -> Dict[str, Any]:
    """Serialize a scope change, enriching older seeded rows if needed."""
    comparison_rows = sc.comparison_rows or []
    impact_detail = sc.impact_detail or {}
    severity = sc.severity or "Medium"
    detected_items = sc.detected_items or []
    if not comparison_rows or not impact_detail:
        latest_brief = p.brief_versions[0] if p.brief_versions else None
        computed = analyze_scope_change(sc.message_text, p.findings, latest_brief.sections if latest_brief else {})
        if not comparison_rows:
            comparison_rows = computed["comparison_rows"]
        if not impact_detail:
            impact_detail = computed["impact_detail"]
        if not detected_items:
            detected_items = computed["detected_items"]
        severity = computed["severity"]
    return {
        "id": sc.id,
        "base_brief_version": sc.base_brief_version,
        "message_text": sc.message_text,
        "detected_items": detected_items,
        "comparison_rows": comparison_rows,
        "impact_detail": impact_detail,
        "severity": severity,
        "impact_cost": sc.impact_cost,
        "impact_timeline": sc.impact_timeline,
        "impact_deliverables": sc.impact_deliverables,
        "status": sc.status,
        "decision_note": sc.decision_note,
        "created_at": _iso(sc.created_at),
        "decided_at": _iso(sc.decided_at),
    }


def _get_project_or_404(db: Session, project_id: int) -> Project:
    p = db.query(Project).filter(Project.id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return p


# ---------------------------------------------------------------------------
# SPA & Health
# ---------------------------------------------------------------------------

@app.get("/legacy")
def serve_legacy_index():
    """Serve the preserved original workspace during the React UI transition."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/")
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/meta")
def get_meta():
    return {"dimensions": DIMENSIONS, "stages": STAGES}


@app.post("/api/preview-pii")
def preview_pii(payload: Dict[str, str]):
    text = payload.get("text", "")
    masked, count, items = mask_sensitive_info(text)
    return {"masked_text": masked, "count": count, "findings": items}


# ---------------------------------------------------------------------------
# Dashboard & Projects
# ---------------------------------------------------------------------------

@app.get("/api/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    projects = db.query(Project).order_by(Project.updated_at.desc()).all()
    summaries = [_serialize_project_summary(p) for p in projects]
    recent_activity = (
        db.query(ActivityLog)
        .order_by(ActivityLog.created_at.desc())
        .limit(12)
        .all()
    )
    proj_map = {p.id: p.title for p in projects}
    return {
        "stats": {
            "total_projects": len(projects),
            "active_projects": sum(1 for p in projects if p.status == "active"),
            "draft_projects": sum(1 for p in projects if p.status == "draft"),
            "approved_projects": sum(1 for p in projects if p.status == "approved"),
            "open_blockers": sum(s["open_blockers"] for s in summaries),
            "library_questions": db.query(LibraryQuestion).count(),
        },
        "projects": summaries,
        "recent_activity": [
            {
                "id": a.id,
                "project_id": a.project_id,
                "project_title": proj_map.get(a.project_id, "Workspace"),
                "action": a.action,
                "details": a.details,
                "created_at": _iso(a.created_at),
            }
            for a in recent_activity
        ],
    }


@app.get("/api/projects")
def list_projects(status: str = Query(default="all"), q: str = Query(default=""), db: Session = Depends(get_db)):
    query = db.query(Project).order_by(Project.updated_at.desc())
    if status != "all":
        query = query.filter(Project.status == status)
    projects = query.all()
    if q.strip():
        ql = q.lower()
        projects = [p for p in projects if ql in p.title.lower() or ql in (p.client_name or "").lower() or ql in p.project_type.lower()]
    return [_serialize_project_summary(p) for p in projects]


@app.post("/api/projects")
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    masked, count, pii_items = mask_sensitive_info(payload.raw_request) if payload.mask_pii else (payload.raw_request, 0, [])
    project = Project(
        title=payload.title.strip(),
        client_name=(payload.client_name or "").strip(),
        status="draft" if payload.save_as_draft else "active",
        original_request=payload.raw_request.strip(),
        masked_request=masked.strip(),
        pii_masked_count=count,
        pii_findings=pii_items,
    )
    db.add(project)
    db.flush()

    db.add(
        RequestRevision(
            project_id=project.id,
            label="Original client request",
            raw_text=payload.raw_request.strip(),
            masked_text=masked.strip(),
            is_original=True,
        )
    )

    if payload.auto_analyze:
        _run_analysis_into_project(db, project, is_reanalysis=False)
        _log(db, project.id, "Project created & analyzed", f"{len(project.findings)} findings extracted; {count} PII item(s) masked.")
    else:
        _log(db, project.id, "Draft saved", "Saved without running AI analysis yet.")

    db.commit()
    db.refresh(project)
    return _serialize_project_detail(project, db)


@app.get("/api/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    return _serialize_project_detail(p, db)


@app.patch("/api/projects/{project_id}")
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    if payload.title is not None:
        p.title = payload.title.strip()
    if payload.client_name is not None:
        p.client_name = payload.client_name.strip()
    if payload.project_type is not None:
        p.project_type = payload.project_type.strip()
    if payload.status is not None:
        p.status = payload.status
    if payload.raw_request is not None:
        masked, count, items = mask_sensitive_info(payload.raw_request) if payload.mask_pii else (payload.raw_request, 0, [])
        db.add(
            RequestRevision(
                project_id=p.id,
                label=payload.revision_label or "Added client info",
                raw_text=payload.raw_request.strip(),
                masked_text=masked.strip(),
                is_original=False,
            )
        )
        p.masked_request = (p.masked_request + "\n\n" + masked.strip()).strip()
        p.pii_masked_count += count
        p.pii_findings = (p.pii_findings or []) + items
        _log(db, p.id, "Request updated", f"Added revision '{payload.revision_label}' while preserving original request.")
    p.updated_at = _utcnow()
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    db.delete(p)
    db.commit()
    return {"deleted": True}


@app.post("/api/projects/{project_id}/analyze")
def reanalyze_project(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    is_re = len(p.findings) > 0
    _run_analysis_into_project(db, p, is_reanalysis=is_re)
    if p.status == "draft":
        p.status = "active"
    _log(
        db,
        p.id,
        "Project re-analyzed" if is_re else "Project analyzed",
        f"Updated using engine '{p.analysis_engine}'. {len(p.findings)} finding(s) active.",
    )
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


# ---------------------------------------------------------------------------
# Module 2: Findings
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/findings")
def add_finding(project_id: int, payload: FindingCreate, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    f = Finding(project_id=p.id, **payload.model_dump())
    db.add(f)
    db.flush()
    db.add(
        ChecklistItem(
            project_id=p.id,
            finding_id=f.id,
            title=f.title,
            dimension=f.dimension,
            stage=f.stage,
            origin="Manual",
            status_label=f.classification,
            is_blocker=(f.priority == "Blocker" and f.classification in ("Missing", "Unclear")),
        )
    )
    _log(db, p.id, "Finding added", f"Added '{f.title}' ({f.classification}) under {f.dimension}.")
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.patch("/api/findings/{finding_id}")
def update_finding(finding_id: int, payload: FindingUpdate, db: Session = Depends(get_db)):
    f = db.query(Finding).filter(Finding.id == finding_id).first()
    if not f:
        raise HTTPException(status_code=404, detail="Finding not found")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(f, k, v)
    f.updated_at = _utcnow()
    # Sync checklist status label if linked
    for ci in db.query(ChecklistItem).filter(ChecklistItem.finding_id == f.id).all():
        ci.status_label = f.classification
        ci.is_blocker = (f.priority == "Blocker" and f.classification in ("Missing", "Unclear"))
    _log(db, f.project_id, "Finding updated", f"'{f.title}' marked {f.classification}{' (Human Verified)' if f.verified_by_human else ''}.")
    db.commit()
    p = _get_project_or_404(db, f.project_id)
    return _serialize_project_detail(p, db)


@app.delete("/api/findings/{finding_id}")
def delete_finding(finding_id: int, db: Session = Depends(get_db)):
    f = db.query(Finding).filter(Finding.id == finding_id).first()
    if not f:
        raise HTTPException(status_code=404, detail="Finding not found")
    pid = f.project_id
    db.query(DependencyEdge).filter((DependencyEdge.source_finding_id == f.id) | (DependencyEdge.target_finding_id == f.id)).delete()
    db.delete(f)
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, pid), db)


# ---------------------------------------------------------------------------
# Module 3: Clarification Questions & Responses
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/questions")
def add_question(project_id: int, payload: QuestionCreate, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    q = Question(project_id=p.id, **payload.model_dump())
    db.add(q)
    if payload.library_question_id:
        lq = db.query(LibraryQuestion).filter(LibraryQuestion.id == payload.library_question_id).first()
        if lq:
            lq.usage_count += 1
    _log(db, p.id, "Question added", f"[{q.priority}] {q.text[:80]}")
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.patch("/api/questions/{question_id}")
def update_question(question_id: int, payload: QuestionUpdate, db: Session = Depends(get_db)):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(q, k, v)
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, q.project_id), db)


@app.post("/api/questions/{question_id}/respond")
def record_question_response(question_id: int, payload: QuestionResponseInput, db: Session = Depends(get_db)):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    q.client_response = payload.client_response.strip()
    q.status = payload.status
    q.responded_at = _utcnow()

    # Immediately map confirmation to the linked finding if present!
    if q.finding_id and q.client_response:
        f = db.query(Finding).filter(Finding.id == q.finding_id).first()
        if f:
            f.classification = "Confirmed"
            f.source_type = "client_response"
            f.source_excerpt = q.client_response[:260]
            f.description = f"{f.description} — Client confirmed: {q.client_response}"
            f.verified_by_human = True
            for ci in db.query(ChecklistItem).filter(ChecklistItem.finding_id == f.id).all():
                ci.status_label = "Confirmed"
                ci.origin = "Client confirmation"
                ci.is_blocker = False

    _log(db, q.project_id, "Client response recorded", f"Answer mapped for '{q.text[:60]}...'")
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, q.project_id), db)


@app.delete("/api/questions/{question_id}")
def delete_question(question_id: int, db: Session = Depends(get_db)):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    pid = q.project_id
    db.delete(q)
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, pid), db)


# ---------------------------------------------------------------------------
# Shareable Client Clarification Link (Public Client Form)
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/share-link")
def create_share_link(
    project_id: int,
    request: Request,
    regenerate: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    p = _get_project_or_404(db, project_id)
    if regenerate or not p.share_token:
        p.share_token = secrets.token_urlsafe(12)
    p.share_enabled = True
    _log(
        db,
        p.id,
        "Client share link generated" if not regenerate else "Client share link regenerated",
        "Created a direct link for the client to submit clarification answers.",
    )
    db.commit()
    db.refresh(p)
    base_url = str(request.base_url).rstrip("/")
    share_path = f"/respond/{p.share_token}"
    return {
        "share_token": p.share_token,
        "share_enabled": True,
        "share_path": share_path,
        "share_url": f"{base_url}{share_path}",
    }


@app.delete("/api/projects/{project_id}/share-link")
def revoke_share_link(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    p.share_enabled = False
    _log(db, p.id, "Client share link revoked", "Previous client questionnaire link has been disabled.")
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.get("/respond/{token}")
def serve_public_respond_page(token: str):
    return FileResponse(str(STATIC_DIR / "respond.html"))


def _get_shared_project_or_404(db: Session, token: str) -> Project:
    p = db.query(Project).filter(Project.share_token == token, Project.share_enabled == True).first()  # noqa: E712
    if not p:
        raise HTTPException(status_code=404, detail="This clarification link is invalid or has been revoked.")
    return p


@app.get("/api/public/respond/{token}")
def get_public_questionnaire(token: str, db: Session = Depends(get_db)):
    p = _get_shared_project_or_404(db, token)
    settings = _get_settings_dict(db)
    prio_rank = {"Blocker": 0, "Important": 1, "Optional": 2}
    questions = sorted(
        [q for q in p.questions if q.status != "skipped"],
        key=lambda x: (0 if x.status == "open" else 1, prio_rank.get(x.priority, 9), x.id),
    )
    return {
        "project_title": p.title,
        "project_type": p.project_type,
        "client_name": p.client_name or "",
        "freelancer_name": settings.get("freelancer_name", ""),
        "studio_name": settings.get("studio_name", ""),
        "submitted_at": _iso(p.share_submitted_at),
        "questions": [
            {
                "id": q.id,
                "dimension": q.dimension,
                "text": q.text,
                "priority": q.priority,
                "why_it_matters": q.why_it_matters,
                "status": q.status,
                "client_response": q.client_response or "",
            }
            for q in questions
        ],
    }


@app.post("/api/public/respond/{token}")
def submit_public_questionnaire(token: str, payload: PublicRespondSubmit, db: Session = Depends(get_db)):
    p = _get_shared_project_or_404(db, token)
    q_map = {q.id: q for q in p.questions}
    now = _utcnow()
    saved_count = 0

    for item in payload.answers:
        ans = item.answer.strip()
        q = q_map.get(item.question_id)
        if not q or not ans:
            continue
        q.client_response = ans
        q.status = "answered"
        q.responded_at = now
        saved_count += 1

        # Map client confirmation directly to the linked requirement finding
        if q.finding_id:
            f = db.query(Finding).filter(Finding.id == q.finding_id).first()
            if f:
                f.classification = "Confirmed"
                f.source_type = "client_response"
                f.source_excerpt = ans[:260]
                if f"Client confirmed: {ans}" not in (f.description or ""):
                    f.description = f"{f.description} — Client confirmed: {ans}"
                for ci in db.query(ChecklistItem).filter(ChecklistItem.finding_id == f.id).all():
                    ci.status_label = "Confirmed"
                    ci.origin = "Client confirmation"
                    ci.is_blocker = False

    if saved_count == 0:
        raise HTTPException(status_code=400, detail="Please answer at least one question before submitting.")

    p.share_submitted_at = now
    p.updated_at = now
    who = (payload.respondent_name or p.client_name or "Client").strip()
    _log(
        db,
        p.id,
        f"Client submitted {saved_count} answer(s) via share link",
        f"Submitted by {who}. Linked requirements updated to Confirmed (brief approval remains manual).",
    )
    db.commit()
    return {
        "ok": True,
        "saved_count": saved_count,
        "submitted_at": _iso(now),
        "message": "Thank you! Your responses have been sent directly to the freelancer.",
    }


# ---------------------------------------------------------------------------
# Module 4: Reusable Question Library
# ---------------------------------------------------------------------------

@app.get("/api/library")
def list_library(q: str = Query(default=""), db: Session = Depends(get_db)):
    items = db.query(LibraryQuestion).order_by(LibraryQuestion.usage_count.desc(), LibraryQuestion.id.asc()).all()
    if q.strip():
        ql = q.lower()
        items = [i for i in items if ql in i.short_name.lower() or ql in i.question_text.lower() or ql in (i.keywords or "").lower()]
    return [
        {
            "id": i.id,
            "short_name": i.short_name,
            "question_text": i.question_text,
            "dimension": i.dimension,
            "priority": i.priority,
            "keywords": i.keywords,
            "why_it_matters": i.why_it_matters,
            "usage_count": i.usage_count,
        }
        for i in items
    ]


@app.post("/api/library")
def create_library_question(payload: LibraryQuestionCreate, db: Session = Depends(get_db)):
    item = LibraryQuestion(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, **payload.model_dump(), "usage_count": item.usage_count}


@app.patch("/api/library/{item_id}")
def update_library_question(item_id: int, payload: LibraryQuestionUpdate, db: Session = Depends(get_db)):
    item = db.query(LibraryQuestion).filter(LibraryQuestion.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Library question not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    db.commit()
    return {"ok": True}


@app.delete("/api/library/{item_id}")
def delete_library_question(item_id: int, db: Session = Depends(get_db)):
    item = db.query(LibraryQuestion).filter(LibraryQuestion.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Library question not found")
    db.delete(item)
    db.commit()
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Module 5: Brief Generation, Versioning, Manual Approval & PDF Export
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/brief/generate")
def generate_new_brief_version(project_id: int, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    next_ver = (p.brief_versions[0].version_number + 1) if p.brief_versions else 1
    sections = build_brief_sections(p, p.findings, p.questions)
    bv = BriefVersion(
        project_id=p.id,
        version_number=next_ver,
        title=f"{p.title} — Project Brief v{next_ver}",
        sections=sections,
        outstanding_questions=[
            {"priority": q.priority, "dimension": q.dimension, "text": q.text}
            for q in p.questions
            if q.status == "open"
        ],
        approval_status="Pending",
        change_summary=f"Regenerated from verified requirements & responses (v{next_ver})",
    )
    db.add(bv)
    _log(db, p.id, f"Brief v{next_ver} generated", "Created a new structured brief snapshot. Approval reset to Pending.")
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.patch("/api/briefs/{brief_id}")
def update_brief(brief_id: int, payload: BriefVersionUpdate, db: Session = Depends(get_db)):
    bv = db.query(BriefVersion).filter(BriefVersion.id == brief_id).first()
    if not bv:
        raise HTTPException(status_code=404, detail="Brief version not found")
    if payload.title is not None:
        bv.title = payload.title
    if payload.sections is not None:
        bv.sections = payload.sections
    if payload.change_summary is not None:
        bv.change_summary = payload.change_summary
    _log(db, bv.project_id, f"Brief v{bv.version_number} edited", "Freelancer updated structured brief content.")
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, bv.project_id), db)


@app.post("/api/briefs/{brief_id}/approval")
def record_manual_approval(brief_id: int, payload: ApprovalInput, db: Session = Depends(get_db)):
    bv = db.query(BriefVersion).filter(BriefVersion.id == brief_id).first()
    if not bv:
        raise HTTPException(status_code=404, detail="Brief version not found")
    bv.approval_status = payload.approval_status
    bv.approval_note = payload.approval_note.strip()
    bv.approved_by = payload.approved_by.strip()
    bv.approved_at = _utcnow() if payload.approval_status in ("Approved", "Rejected") else None
    p = _get_project_or_404(db, bv.project_id)
    if payload.approval_status == "Approved":
        p.status = "approved"
    elif payload.approval_status == "Pending" and p.status == "approved":
        p.status = "active"
    _log(
        db,
        p.id,
        f"Brief v{bv.version_number} approval: {bv.approval_status}",
        f"Manually recorded by freelancer. {bv.approval_note}".strip(),
    )
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.get("/api/projects/{project_id}/brief/compare")
def compare_project_briefs(
    project_id: int,
    v1: int = Query(...),
    v2: int = Query(...),
    db: Session = Depends(get_db),
):
    p = _get_project_or_404(db, project_id)
    b1 = next((b for b in p.brief_versions if b.version_number == v1), None)
    b2 = next((b for b in p.brief_versions if b.version_number == v2), None)
    if not b1 or not b2:
        raise HTTPException(status_code=404, detail="Selected brief version not found.")
    return compare_brief_versions(b1, b2)


@app.get("/api/projects/{project_id}/brief/pdf")
def export_brief_pdf(project_id: int, version: int = Query(default=0), db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    if not p.brief_versions:
        raise HTTPException(status_code=400, detail="No brief version exists yet.")
    bv = next((b for b in p.brief_versions if b.version_number == version), p.brief_versions[0]) if version else p.brief_versions[0]
    pdf_bytes = generate_brief_pdf(p, bv, p.findings, p.questions)
    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in p.title.strip())[:48] or "project"
    _log(db, p.id, f"Brief v{bv.version_number} exported as PDF", "Note: Exporting or sending a PDF does not imply client approval.")
    db.commit()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="BriefReady_{safe_name}_v{bv.version_number}.pdf"'},
    )


# ---------------------------------------------------------------------------
# Module 6: Checklist & Scope Boundaries
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/checklist")
def add_checklist_item(project_id: int, payload: ChecklistItemCreate, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    db.add(ChecklistItem(project_id=p.id, **payload.model_dump()))
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.patch("/api/checklist/{item_id}")
def update_checklist_item(item_id: int, payload: ChecklistItemUpdate, db: Session = Depends(get_db)):
    ci = db.query(ChecklistItem).filter(ChecklistItem.id == item_id).first()
    if not ci:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(ci, k, v)
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, ci.project_id), db)


@app.delete("/api/checklist/{item_id}")
def delete_checklist_item(item_id: int, db: Session = Depends(get_db)):
    ci = db.query(ChecklistItem).filter(ChecklistItem.id == item_id).first()
    if not ci:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    pid = ci.project_id
    db.delete(ci)
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, pid), db)


@app.post("/api/projects/{project_id}/scope")
def add_scope_item(project_id: int, payload: ScopeItemCreate, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    db.add(ScopeItem(project_id=p.id, **payload.model_dump()))
    _log(db, p.id, "Scope boundary updated", f"Added '{payload.title}' as {payload.category}.")
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.delete("/api/scope/{item_id}")
def delete_scope_item(item_id: int, db: Session = Depends(get_db)):
    si = db.query(ScopeItem).filter(ScopeItem.id == item_id).first()
    if not si:
        raise HTTPException(status_code=404, detail="Scope item not found")
    pid = si.project_id
    db.delete(si)
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, pid), db)


# ---------------------------------------------------------------------------
# Module 7: Dependencies
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/dependencies")
def add_dependency(project_id: int, payload: DependencyEdgeCreate, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    if payload.source_finding_id == payload.target_finding_id:
        raise HTTPException(status_code=400, detail="Source and target cannot be the same requirement.")
    db.add(DependencyEdge(project_id=p.id, **payload.model_dump()))
    _log(db, p.id, "Dependency added", payload.reason or "Linked two requirements.")
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.delete("/api/dependencies/{edge_id}")
def delete_dependency(edge_id: int, db: Session = Depends(get_db)):
    edge = db.query(DependencyEdge).filter(DependencyEdge.id == edge_id).first()
    if not edge:
        raise HTTPException(status_code=404, detail="Dependency not found")
    pid = edge.project_id
    db.delete(edge)
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, pid), db)


# ---------------------------------------------------------------------------
# Module 8: Scope Change Detection & Decisions
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/changes")
def log_scope_change(project_id: int, payload: ScopeChangeCreate, db: Session = Depends(get_db)):
    p = _get_project_or_404(db, project_id)
    latest_brief = p.brief_versions[0] if p.brief_versions else None
    try:
        diff = llm_scope_change(payload.message_text, p.findings, latest_brief.sections if latest_brief else {}, _get_settings_dict(db))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    sc = ScopeChange(
        project_id=p.id,
        base_brief_version=latest_brief.version_number if latest_brief else 0,
        message_text=payload.message_text.strip(),
        detected_items=diff["detected_items"],
        comparison_rows=diff["comparison_rows"],
        impact_detail=diff["impact_detail"],
        severity=diff["severity"],
        impact_cost=diff["impact_cost"],
        impact_timeline=diff["impact_timeline"],
        impact_deliverables=diff["impact_deliverables"],
        status="Proposed",
    )
    db.add(sc)
    _log(db, p.id, "Scope change analyzed", f"Compared against Brief v{sc.base_brief_version}: {len(diff['detected_items'])} item(s) detected.")
    db.commit()
    db.refresh(p)
    return _serialize_project_detail(p, db)


@app.patch("/api/changes/{change_id}")
def decide_scope_change(change_id: int, payload: ScopeChangeUpdate, db: Session = Depends(get_db)):
    sc = db.query(ScopeChange).filter(ScopeChange.id == change_id).first()
    if not sc:
        raise HTTPException(status_code=404, detail="Scope change not found")

    prev_status = sc.status
    sc.status = payload.status
    sc.decision_note = payload.decision_note.strip()
    sc.decided_at = _utcnow() if payload.status in ("Accepted", "Rejected") else None

    p = _get_project_or_404(db, sc.project_id)
    synced_areas = []

    def _section_to_dimension(section_name: str) -> str:
        mapping = {
            "Scope & Deliverables": "Scope and Deliverables",
            "Objectives & Audience": "Business Goals and Audience",
            "Features & Functionality": "Features and Functionality",
            "Timeline & Deadlines": "Timeline and Deadlines",
            "Budget & Payment Terms": "Budget and Pricing",
            "Technology & Hosting": "Technology and Hosting",
            "Content & Assets": "Content and Assets",
            "Design & Appearance": "Design and Appearance",
        }
        return mapping.get(section_name, "Scope and Deliverables")

    def _ensure_items():
        if sc.detected_items:
            return sc.detected_items
        latest_b = p.brief_versions[0] if p.brief_versions else None
        return analyze_scope_change(sc.message_text, p.findings, latest_b.sections if latest_b else {})["detected_items"]

    # Auto-sync across Requirements, Checklist, Scope, Dependency Map, Brief & History on Accept
    if payload.status == "Accepted" and prev_status != "Accepted":
        items = _ensure_items()
        budget_finding = next((f for f in p.findings if f.dimension == "Budget and Pricing"), None)
        timeline_finding = next((f for f in p.findings if f.dimension == "Timeline and Deadlines"), None)

        touched_req = False
        touched_cl = False
        touched_scope = False
        touched_dep = False

        for d in items:
            dtype = d.get("type", "")
            title = d.get("item", "Scope update")
            sec = d.get("section", "Scope & Deliverables")
            dim = _section_to_dimension(sec)
            quote = (d.get("quote") or sc.message_text).strip()[:260]
            expl = d.get("explanation", "")

            if "Timeline" in title or dim == "Timeline and Deadlines":
                if timeline_finding:
                    note_add = f"Updated via accepted scope change ({title}): {quote}"
                    if note_add not in (timeline_finding.description or ""):
                        timeline_finding.description = f"{timeline_finding.description} | {note_add}"
                    timeline_finding.classification = "Confirmed"
                    timeline_finding.source_type = "scope_change"
                    timeline_finding.source_excerpt = quote
                    timeline_finding.verified_by_human = True
                    timeline_finding.updated_at = _utcnow()
                    touched_req = True
                    for ci in db.query(ChecklistItem).filter(ChecklistItem.finding_id == timeline_finding.id).all():
                        ci.status_label = "Confirmed"
                        ci.origin = "Scope change"
                        ci.notes = f"{title}: {quote}"[:200]
                        ci.is_blocker = False
                        touched_cl = True
                else:
                    nf = Finding(
                        project_id=p.id,
                        dimension="Timeline and Deadlines",
                        title=title,
                        description=expl or quote,
                        classification="Confirmed",
                        source_excerpt=quote,
                        source_type="scope_change",
                        verified_by_human=True,
                        stage="Launch",
                        priority="Important",
                    )
                    db.add(nf)
                    db.flush()
                    db.add(
                        ChecklistItem(
                            project_id=p.id,
                            finding_id=nf.id,
                            title=title,
                            dimension="Timeline and Deadlines",
                            stage="Launch",
                            origin="Scope change",
                            status_label="Confirmed",
                            notes=quote[:200],
                        )
                    )
                    touched_req = True
                    touched_cl = True

            elif dtype == "Added work":
                # Avoid duplicate finding with same title
                existing_f = next((f for f in p.findings if f.title.lower() == title.lower()), None)
                if not existing_f:
                    existing_f = Finding(
                        project_id=p.id,
                        dimension=dim,
                        title=title,
                        description=expl or f"Added from accepted scope change: {quote}",
                        classification="Confirmed",
                        source_excerpt=quote,
                        source_type="scope_change",
                        verified_by_human=True,
                        stage="Development",
                        priority="Important",
                    )
                    db.add(existing_f)
                    db.flush()
                    touched_req = True

                    db.add(
                        ChecklistItem(
                            project_id=p.id,
                            finding_id=existing_f.id,
                            title=title,
                            dimension=dim,
                            stage="Development",
                            origin="Scope change",
                            status_label="Confirmed",
                            notes=d.get("est_hours", ""),
                        )
                    )
                    touched_cl = True

                    # Link new requirement to Budget or Timeline in Dependency Map
                    target_f = budget_finding or timeline_finding
                    if target_f and target_f.id != existing_f.id:
                        db.add(
                            DependencyEdge(
                                project_id=p.id,
                                source_finding_id=existing_f.id,
                                target_finding_id=target_f.id,
                                reason=f"Accepted scope change '{title}' impacts {target_f.dimension.lower()}.",
                            )
                        )
                        touched_dep = True

                # Add to Scope -> Included Work
                if not any(s.title.lower() == title.lower() and s.category == "included" for s in p.scope_items):
                    db.add(
                        ScopeItem(
                            project_id=p.id,
                            category="included",
                            title=title,
                            details=expl or quote,
                            source_label="Accepted scope change",
                        )
                    )
                    touched_scope = True

            elif dtype == "Removed / deferred":
                if not any(s.title.lower() == title.lower() and s.category == "excluded" for s in p.scope_items):
                    db.add(
                        ScopeItem(
                            project_id=p.id,
                            category="excluded",
                            title=title,
                            details=expl or quote,
                            source_label="Accepted scope change (deferred)",
                        )
                    )
                    touched_scope = True

            elif dtype == "Contradiction" and dim == "Budget and Pricing" and budget_finding:
                budget_finding.conflict_note = f"Accepted change conflict note: {quote}"
                budget_finding.updated_at = _utcnow()
                touched_req = True

            else:
                # General changed requirement
                target = next((f for f in p.findings if f.dimension == dim), None)
                if target:
                    target.description = f"{target.description} | Accepted change: {quote}"
                    target.source_type = "scope_change"
                    target.updated_at = _utcnow()
                    touched_req = True

        if touched_req:
            synced_areas.append("Requirements")
        if touched_cl:
            synced_areas.append("Checklist")
        if touched_scope:
            synced_areas.append("Scope")
        if touched_dep:
            synced_areas.append("Dependency Map")

        # Refresh findings & create a new Brief version so History Comparison shows the diff immediately!
        db.flush()
        db.refresh(p)
        next_ver = (p.brief_versions[0].version_number + 1) if p.brief_versions else 1
        sections = build_brief_sections(p, p.findings, p.questions)
        db.add(
            BriefVersion(
                project_id=p.id,
                version_number=next_ver,
                title=f"{p.title} — Project Brief v{next_ver}",
                sections=sections,
                outstanding_questions=[
                    {"priority": q.priority, "dimension": q.dimension, "text": q.text}
                    for q in p.questions
                    if q.status == "open"
                ],
                approval_status="Pending",
                change_summary=f"Auto-generated from accepted scope change: {sc.impact_deliverables[:120]}",
            )
        )
        synced_areas.append(f"Brief v{next_ver}")
        if p.status == "approved":
            p.status = "active"  # Revised brief requires fresh manual approval

        _log(
            db,
            p.id,
            f"Scope change Accepted & synced ({', '.join(synced_areas)})",
            f"{sc.impact_deliverables[:140]}. Brief v{next_ver} approval reset to Pending.",
        )

    elif payload.status == "Rejected" and prev_status != "Rejected":
        items = _ensure_items()
        added_excl = False
        for d in items:
            if d.get("type") == "Added work":
                title = d.get("item", "Rejected addition")
                if not any(s.title.lower() == title.lower() and s.category == "excluded" for s in p.scope_items):
                    db.add(
                        ScopeItem(
                            project_id=p.id,
                            category="excluded",
                            title=title,
                            details=f"Rejected scope change: {sc.decision_note or d.get('explanation', '')}",
                            source_label="Rejected scope change",
                        )
                    )
                    added_excl = True
        if added_excl:
            synced_areas.append("Scope (Excluded)")
        _log(
            db,
            p.id,
            "Scope change Rejected",
            f"{sc.impact_deliverables[:120]}{' · Added to Scope Excluded Work.' if added_excl else ''}",
        )
    else:
        _log(db, p.id, f"Scope change {sc.status}", sc.impact_deliverables[:120])

    p.updated_at = _utcnow()
    db.commit()
    return _serialize_project_detail(_get_project_or_404(db, p.id), db)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    raw = _get_settings_dict(db)
    # Mask API keys when returning to UI
    safe = {}
    for k, v in raw.items():
        if "api_key" in k:
            safe[f"{k}_set"] = "true" if v else "false"
            safe[f"{k}_hint"] = f"••••{v[-4:]}" if v else ""
        else:
            safe[k] = v
    # Show what is really in use, including keys set on the hosting server.
    safe["llm_provider"] = resolve(raw)[0]
    for name in ("gemini", "groq", "openai"):
        if not raw.get(f"{name}_api_key") and os.getenv(f"{name.upper()}_API_KEY"):
            safe[f"{name}_api_key_set"] = "true"
            safe[f"{name}_api_key_hint"] = "(on server)"
    return safe


@app.post("/api/settings/test")
def test_llm(db: Session = Depends(get_db)):
    try:
        _, engine = ask_json('Reply with JSON {"ok": true}', _get_settings_dict(db))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"engine": engine}


@app.put("/api/settings")
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)):
    if os.getenv("DEMO_MODE") == "1":
        raise HTTPException(status_code=403, detail="Settings are locked in this public demo. AI is already set up.")
    for k, v in payload.settings.items():
        # Blank key inputs mean "keep the existing key"; never overwrite a saved secret accidentally.
        if "api_key" in k and not v.strip():
            continue
        row = db.query(AppSetting).filter(AppSetting.key == k).first()
        if row:
            row.value = v
        else:
            db.add(AppSetting(key=k, value=v))
    db.commit()
    return get_settings(db)
