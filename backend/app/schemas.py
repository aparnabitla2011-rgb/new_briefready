"""Pydantic schemas for BriefReady API."""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    client_name: Optional[str] = ""
    raw_request: str = Field(..., min_length=5)
    mask_pii: bool = True
    save_as_draft: bool = False
    auto_analyze: bool = True


class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    client_name: Optional[str] = None
    project_type: Optional[str] = None
    status: Optional[str] = None
    raw_request: Optional[str] = None
    revision_label: Optional[str] = "Updated request notes"
    mask_pii: bool = True


class FindingCreate(BaseModel):
    dimension: str
    title: str
    description: str = ""
    classification: str = "Unclear"
    source_excerpt: str = ""
    source_type: str = "manual"
    conflict_note: str = ""
    verified_by_human: bool = False
    stage: str = "Quotation"
    priority: str = "Important"


class FindingUpdate(BaseModel):
    dimension: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    classification: Optional[str] = None
    source_excerpt: Optional[str] = None
    conflict_note: Optional[str] = None
    verified_by_human: Optional[bool] = None
    stage: Optional[str] = None
    priority: Optional[str] = None


class QuestionCreate(BaseModel):
    finding_id: Optional[int] = None
    library_question_id: Optional[int] = None
    dimension: str = "Scope and Deliverables"
    text: str
    priority: str = "Important"
    why_it_matters: str = ""


class QuestionResponseInput(BaseModel):
    client_response: str
    status: str = "answered"


class QuestionUpdate(BaseModel):
    text: Optional[str] = None
    priority: Optional[str] = None
    dimension: Optional[str] = None
    why_it_matters: Optional[str] = None
    status: Optional[str] = None
    client_response: Optional[str] = None


class LibraryQuestionCreate(BaseModel):
    short_name: str
    question_text: str
    dimension: str = "Scope and Deliverables"
    priority: str = "Important"
    keywords: str = ""
    why_it_matters: str = ""


class LibraryQuestionUpdate(BaseModel):
    short_name: Optional[str] = None
    question_text: Optional[str] = None
    dimension: Optional[str] = None
    priority: Optional[str] = None
    keywords: Optional[str] = None
    why_it_matters: Optional[str] = None


class ChecklistItemCreate(BaseModel):
    title: str
    dimension: str = "Scope and Deliverables"
    stage: str = "Development"
    origin: str = "Manual"
    status_label: str = "Confirmed"
    is_blocker: bool = False
    notes: str = ""


class ChecklistItemUpdate(BaseModel):
    title: Optional[str] = None
    stage: Optional[str] = None
    status_label: Optional[str] = None
    is_blocker: Optional[bool] = None
    completed: Optional[bool] = None
    notes: Optional[str] = None


class ScopeItemCreate(BaseModel):
    category: str  # included, excluded, unapproved
    title: str
    details: str = ""
    source_label: str = "Manual"


class DependencyEdgeCreate(BaseModel):
    source_finding_id: int
    target_finding_id: int
    reason: str = ""


class BriefVersionUpdate(BaseModel):
    title: Optional[str] = None
    sections: Optional[Dict[str, str]] = None
    change_summary: Optional[str] = None


class ApprovalInput(BaseModel):
    approval_status: str  # Pending, Approved, Rejected
    approval_note: str = ""
    approved_by: str = ""


class ScopeChangeCreate(BaseModel):
    message_text: str = Field(..., min_length=3)


class ScopeChangeUpdate(BaseModel):
    status: str  # Proposed, Pending, Accepted, Rejected
    decision_note: str = ""


class SettingsUpdate(BaseModel):
    settings: Dict[str, str]


class PublicAnswerItem(BaseModel):
    question_id: int
    answer: str


class PublicRespondSubmit(BaseModel):
    respondent_name: Optional[str] = ""
    answers: List[PublicAnswerItem]
