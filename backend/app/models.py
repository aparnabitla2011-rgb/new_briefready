"""SQLAlchemy ORM models for all 8 BriefReady modules."""

from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
)
from sqlalchemy.orm import relationship
from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    client_name = Column(String(120), nullable=True, default="")
    project_type = Column(String(80), nullable=False, default="Web Application")
    status = Column(String(40), nullable=False, default="draft")  # draft, active, approved, archived
    original_request = Column(Text, nullable=False, default="")
    masked_request = Column(Text, nullable=False, default="")
    pii_masked_count = Column(Integer, nullable=False, default=0)
    pii_findings = Column(JSON, nullable=False, default=list)
    analysis_engine = Column(String(60), nullable=False, default="builtin-structured")
    summary = Column(Text, nullable=False, default="")
    share_token = Column(String(64), unique=True, index=True, nullable=True)
    share_enabled = Column(Boolean, nullable=False, default=False)
    share_submitted_at = Column(DateTime, nullable=True)
    last_analyzed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    revisions = relationship("RequestRevision", back_populates="project", cascade="all, delete-orphan", order_by="RequestRevision.created_at.desc()")
    findings = relationship("Finding", back_populates="project", cascade="all, delete-orphan", order_by="Finding.id.asc()")
    questions = relationship("Question", back_populates="project", cascade="all, delete-orphan", order_by="Question.id.asc()")
    checklist_items = relationship("ChecklistItem", back_populates="project", cascade="all, delete-orphan", order_by="ChecklistItem.id.asc()")
    scope_items = relationship("ScopeItem", back_populates="project", cascade="all, delete-orphan", order_by="ScopeItem.id.asc()")
    dependencies = relationship("DependencyEdge", back_populates="project", cascade="all, delete-orphan", order_by="DependencyEdge.id.asc()")
    brief_versions = relationship("BriefVersion", back_populates="project", cascade="all, delete-orphan", order_by="BriefVersion.version_number.desc()")
    scope_changes = relationship("ScopeChange", back_populates="project", cascade="all, delete-orphan", order_by="ScopeChange.created_at.desc()")
    activities = relationship("ActivityLog", back_populates="project", cascade="all, delete-orphan", order_by="ActivityLog.created_at.desc()")


class RequestRevision(Base):
    """Preserves original request and any subsequent edits or appended client notes."""
    __tablename__ = "request_revisions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    label = Column(String(120), nullable=False, default="Original request")
    raw_text = Column(Text, nullable=False)
    masked_text = Column(Text, nullable=False, default="")
    is_original = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)

    project = relationship("Project", back_populates="revisions")


class Finding(Base):
    """Evidence-backed requirement finding across the 8 dimensions."""
    __tablename__ = "findings"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    dimension = Column(String(80), nullable=False)
    title = Column(String(220), nullable=False)
    description = Column(Text, nullable=False, default="")
    classification = Column(String(24), nullable=False, default="Unclear")  # Confirmed, Unclear, Missing, Inferred
    source_excerpt = Column(Text, nullable=False, default="")
    source_type = Column(String(40), nullable=False, default="original_request")  # original_request, client_response, manual
    conflict_note = Column(Text, nullable=False, default="")
    verified_by_human = Column(Boolean, default=False)
    stage = Column(String(40), nullable=False, default="Quotation")  # Quotation, Design, Development, Launch
    priority = Column(String(20), nullable=False, default="Important")  # Blocker, Important, Optional
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    project = relationship("Project", back_populates="findings")


class Question(Base):
    """Clarification question linked to a finding (and optionally a reusable library item)."""
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    finding_id = Column(Integer, ForeignKey("findings.id"), nullable=True)
    library_question_id = Column(Integer, nullable=True)
    dimension = Column(String(80), nullable=False, default="Scope and Deliverables")
    text = Column(Text, nullable=False)
    priority = Column(String(20), nullable=False, default="Important")  # Blocker, Important, Optional
    why_it_matters = Column(Text, nullable=False, default="")
    status = Column(String(24), nullable=False, default="open")  # open, answered, skipped
    client_response = Column(Text, nullable=False, default="")
    responded_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    project = relationship("Project", back_populates="questions")


class LibraryQuestion(Base):
    """Module 4: Reusable Question Library across projects."""
    __tablename__ = "library_questions"

    id = Column(Integer, primary_key=True, index=True)
    short_name = Column(String(120), nullable=False)
    question_text = Column(Text, nullable=False)
    dimension = Column(String(80), nullable=False, default="Scope and Deliverables")
    priority = Column(String(20), nullable=False, default="Important")  # Blocker, Important, Optional
    keywords = Column(String(300), nullable=False, default="")  # comma-separated keywords
    why_it_matters = Column(Text, nullable=False, default="")
    usage_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class ChecklistItem(Base):
    """Module 6: Deliverable checklist linked to requirements."""
    __tablename__ = "checklist_items"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    finding_id = Column(Integer, ForeignKey("findings.id"), nullable=True)
    title = Column(String(240), nullable=False)
    dimension = Column(String(80), nullable=False, default="Scope and Deliverables")
    stage = Column(String(40), nullable=False, default="Development")  # Quotation, Design, Development, Launch
    origin = Column(String(40), nullable=False, default="Original request")  # Original request, Client confirmation, Manual
    status_label = Column(String(24), nullable=False, default="Unclear")  # Confirmed, Unclear, Missing, Inferred
    is_blocker = Column(Boolean, default=False)
    completed = Column(Boolean, default=False)
    notes = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=utcnow)

    project = relationship("Project", back_populates="checklist_items")


class ScopeItem(Base):
    """Module 6: Included vs Excluded vs Unapproved scope boundaries."""
    __tablename__ = "scope_items"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    category = Column(String(24), nullable=False, default="included")  # included, excluded, unapproved
    title = Column(String(240), nullable=False)
    details = Column(Text, nullable=False, default="")
    source_label = Column(String(40), nullable=False, default="Original request")
    created_at = Column(DateTime, default=utcnow)

    project = relationship("Project", back_populates="scope_items")


class DependencyEdge(Base):
    """Module 7: Dependency relationships between requirements/decisions."""
    __tablename__ = "dependency_edges"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    source_finding_id = Column(Integer, ForeignKey("findings.id"), nullable=False)
    target_finding_id = Column(Integer, ForeignKey("findings.id"), nullable=False)
    reason = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=utcnow)

    project = relationship("Project", back_populates="dependencies")


class BriefVersion(Base):
    """Module 5 & 8: Versioned, editable structured project briefs with manual approval status."""
    __tablename__ = "brief_versions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    version_number = Column(Integer, nullable=False, default=1)
    title = Column(String(200), nullable=False)
    sections = Column(JSON, nullable=False, default=dict)
    outstanding_questions = Column(JSON, nullable=False, default=list)
    approval_status = Column(String(24), nullable=False, default="Pending")  # Pending, Approved, Rejected
    approval_note = Column(Text, nullable=False, default="")
    approved_by = Column(String(120), nullable=False, default="")
    approved_at = Column(DateTime, nullable=True)
    change_summary = Column(Text, nullable=False, default="Initial generated brief")
    created_at = Column(DateTime, default=utcnow)

    project = relationship("Project", back_populates="brief_versions")


class ScopeChange(Base):
    """Module 8: New client messages compared against the agreed brief."""
    __tablename__ = "scope_changes"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    base_brief_version = Column(Integer, nullable=False, default=1)
    message_text = Column(Text, nullable=False)
    detected_items = Column(JSON, nullable=False, default=list)
    comparison_rows = Column(JSON, nullable=False, default=list)
    impact_detail = Column(JSON, nullable=False, default=dict)
    severity = Column(String(24), nullable=False, default="Medium")  # Low, Medium, High, Critical
    impact_cost = Column(String(200), nullable=False, default="To be assessed")
    impact_timeline = Column(String(200), nullable=False, default="To be assessed")
    impact_deliverables = Column(Text, nullable=False, default="")
    status = Column(String(24), nullable=False, default="Proposed")  # Proposed, Pending, Accepted, Rejected
    decision_note = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=utcnow)
    decided_at = Column(DateTime, nullable=True)

    project = relationship("Project", back_populates="scope_changes")


class ActivityLog(Base):
    """Continuous project record / audit trail."""
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    action = Column(String(120), nullable=False)
    details = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=utcnow)

    project = relationship("Project", back_populates="activities")


class AppSetting(Base):
    """Key-value application settings (LLM provider, freelancer profile, etc.)."""
    __tablename__ = "app_settings"

    key = Column(String(80), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
