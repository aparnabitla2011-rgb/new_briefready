"""Seed realistic reusable questions and hackathon demo projects on first launch."""

import os
from sqlalchemy.orm import Session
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
from .analyzer import (
    mask_sensitive_info,
    analyze_request,
    build_brief_sections,
    build_default_dependencies,
)


LIBRARY_PRESETS = [
    {
        "short_name": "Payment Terms",
        "question_text": "What payment milestone structure works best for you (e.g., 40% kickoff, 30% design approval, 30% launch)?",
        "dimension": "Budget and Pricing",
        "priority": "Blocker",
        "keywords": "budget, payment, price, quote, cost, milestone",
        "why_it_matters": "Clear payment milestones protect cash flow and align both sides on delivery checkpoints.",
    },
    {
        "short_name": "Revision Rounds",
        "question_text": "How many rounds of design and development revisions should be included in this quote?",
        "dimension": "Scope and Deliverables",
        "priority": "Important",
        "keywords": "website, app, design, revision, mockup, feedback, redesign",
        "why_it_matters": "Explicit revision limits prevent endless tweaks and scope creep.",
    },
    {
        "short_name": "Content Ownership",
        "question_text": "Will your team supply all final copy, images, and logo files before design begins, or should I include content creation?",
        "dimension": "Content and Assets",
        "priority": "Blocker",
        "keywords": "website, content, copy, images, logo, photos, landing page",
        "why_it_matters": "Late client content is the most common cause of missed launch deadlines.",
    },
    {
        "short_name": "Domain & Hosting",
        "question_text": "Do you already have a domain name and hosting provider, or should I set them up under your account?",
        "dimension": "Technology and Hosting",
        "priority": "Important",
        "keywords": "website, hosting, domain, deploy, server, live, wordpress, webflow",
        "why_it_matters": "Account ownership affects deployment timeline, security, and recurring costs.",
    },
    {
        "short_name": "Post-Launch Support",
        "question_text": "Do you need ongoing maintenance, bug fixes, or content updates after launch, or a one-time handoff?",
        "dimension": "Technology and Hosting",
        "priority": "Optional",
        "keywords": "maintenance, support, updates, handoff, launch, website, app",
        "why_it_matters": "Prevents ambiguity about free support vs paid retainer work after delivery.",
    },
    {
        "short_name": "Final Approver",
        "question_text": "Who is the single point of contact authorized to approve milestones and scope changes?",
        "dimension": "Scope and Deliverables",
        "priority": "Important",
        "keywords": "approval, sign-off, stakeholder, team, review, feedback",
        "why_it_matters": "Single-point sign-off avoids conflicting feedback from multiple stakeholders.",
    },
    {
        "short_name": "Analytics & SEO",
        "question_text": "Should we set up Google Analytics, basic on-page SEO metadata, and cookie consent banners?",
        "dimension": "Features and Functionality",
        "priority": "Optional",
        "keywords": "seo, analytics, tracking, website, marketing, landing page, traffic",
        "why_it_matters": "Helps quantify ROI post-launch without assuming extra marketing setup.",
    },
    {
        "short_name": "Reference Sites",
        "question_text": "Could you share 2–3 websites or apps whose visual style feels closest to what you have in mind?",
        "dimension": "Design and Appearance",
        "priority": "Important",
        "keywords": "modern, clean, professional, design, style, brand, look, ui",
        "why_it_matters": "Turns subjective words like 'modern' into concrete visual benchmarks.",
    },
    {
        "short_name": "Third-Party Accounts",
        "question_text": "Which third-party tools need to connect (CRM, payment gateway, email marketing, WhatsApp, calendar)?",
        "dimension": "Features and Functionality",
        "priority": "Blocker",
        "keywords": "integration, api, crm, payment, stripe, razorpay, booking, email, whatsapp",
        "why_it_matters": "External API access and account approvals can add days to development.",
    },
    {
        "short_name": "App Store Accounts",
        "question_text": "Do you already have Apple Developer and Google Play Console accounts ready for publishing?",
        "dimension": "Technology and Hosting",
        "priority": "Blocker",
        "keywords": "mobile app, ios, android, app store, play store, flutter, react native",
        "why_it_matters": "Store verification can take 1–2 weeks and blocks mobile app launch.",
    },
]


def seed_database(db: Session):
    # Ensure default settings exist
    default_settings = {
        "freelancer_name": "Aparna Narendra Bitla",
        "studio_name": "CodeOne Studio",
        "openai_model": "gpt-4o-mini",
        "gemini_model": "gemini-3.8-flash",
        "ollama_url": "http://localhost:11434",
        "ollama_model": "llama3.2",
        "auto_mask_pii": "true",
    }
    for k, v in default_settings.items():
        if not db.query(AppSetting).filter(AppSetting.key == k).first():
            db.add(AppSetting(key=k, value=v))

    # Seed Question Library if empty
    if db.query(LibraryQuestion).count() == 0:
        for preset in LIBRARY_PRESETS:
            db.add(LibraryQuestion(**preset))
        db.commit()

    # Seed demo projects if empty
    db.commit()
    # Demo projects use offline rules, so only automated tests create them.
    if os.getenv("ALLOW_BUILTIN") != "1" or db.query(Project).count() > 0:
        return

    # Demo Project 1: Exact example from BriefReady proposal PDF!
    raw_1 = (
        "Hi! I need a modern website for my business. Make it professional and deliver it next month. "
        "Please reach me at rahul.mehta@brightcraft.in or +91 98765 43210 if you need anything."
    )
    _create_seeded_project(
        db=db,
        title="BrightCraft Business Website",
        client_name="Rahul Mehta",
        raw_request=raw_1,
        status="active",
        extra_scope_exclusions=[
            ("excluded", "Ongoing monthly SEO & blog writing", "Not included unless added as a separate retainer."),
            ("unapproved", "AI live chat widget", "Discussed informally — awaiting written client approval."),
        ],
    )

    # Demo Project 2: Mobile Booking App (further along with a recorded response & scope change)
    raw_2 = (
        "We want a mobile app for our clinic on Android and iOS so patients can book appointments and pay online. "
        "We have 6 main screens (Home, Doctors, Booking, Payment, My Appointments, Profile). "
        "Budget is around $4,500 and we want to launch in a few weeks. We will provide logo and doctor photos."
    )
    p2 = _create_seeded_project(
        db=db,
        title="CarePulse Clinic Booking App",
        client_name="Dr. Ananya Rao",
        raw_request=raw_2,
        status="active",
        extra_scope_exclusions=[
            ("excluded", "Doctor video consultation module", "Deferred to Phase 2 after MVP launch."),
        ],
    )
    # Add a realistic Scope Change proposal to showcase Module 8
    db.add(
        ScopeChange(
            project_id=p2.id,
            base_brief_version=1,
            message_text="Hey, can we also add multi-language support (English & Hindi) and an admin dashboard for receptionists? Also hoping to launch next week if possible with the same budget.",
            detected_items=[
                {
                    "type": "Added work",
                    "item": "Multi-language support",
                    "explanation": "Introduces new work not covered in the agreed brief (Multi-language support).",
                },
                {
                    "type": "Added work",
                    "item": "Admin dashboard",
                    "explanation": "Introduces new work not covered in the agreed brief (Admin dashboard).",
                },
                {
                    "type": "Contradiction",
                    "item": "Accelerated timeline request",
                    "explanation": "New message asks for a faster or earlier delivery than previously discussed.",
                },
                {
                    "type": "Contradiction",
                    "item": "Budget freeze with scope shift",
                    "explanation": "Client requests changes without increasing budget. Clarify trade-offs or items to defer.",
                },
            ],
            impact_cost="High impact — likely requires a revised quote or phased v2 estimate",
            impact_timeline="High impact — expect +2 to 3 weeks depending on integration complexity",
            impact_deliverables="Multi-language support; Admin dashboard; Accelerated timeline request; Budget freeze with scope shift",
            status="Pending",
            decision_note="",
        )
    )
    db.add(
        ActivityLog(
            project_id=p2.id,
            action="Scope change logged",
            details="Detected 2 added work items and 2 contradictions against Brief v1.",
        )
    )
    db.commit()


def _create_seeded_project(db: Session, title: str, client_name: str, raw_request: str, status: str, extra_scope_exclusions=None):
    masked, count, pii_findings = mask_sensitive_info(raw_request)
    analysis = analyze_request(masked, settings={"llm_provider": "builtin"})

    project = Project(
        title=title,
        client_name=client_name,
        project_type=analysis["project_type"],
        status=status,
        original_request=raw_request,
        masked_request=masked,
        pii_masked_count=count,
        pii_findings=pii_findings,
        analysis_engine=analysis["engine"],
        summary=analysis["summary"],
    )
    db.add(project)
    db.flush()

    db.add(
        RequestRevision(
            project_id=project.id,
            label="Original client request",
            raw_text=raw_request,
            masked_text=masked,
            is_original=True,
        )
    )

    finding_by_title = {}
    created_findings = []
    for fdata in analysis["findings"]:
        f = Finding(
            project_id=project.id,
            dimension=fdata["dimension"],
            title=fdata["title"],
            description=fdata["description"],
            classification=fdata["classification"],
            source_excerpt=fdata.get("source_excerpt", ""),
            source_type=fdata.get("source_type", "original_request"),
            conflict_note=fdata.get("conflict_note", ""),
            verified_by_human=False,
            stage=fdata.get("stage", "Quotation"),
            priority=fdata.get("priority", "Important"),
        )
        db.add(f)
        db.flush()
        created_findings.append(f)
        finding_by_title[f.title] = f

        # Checklist item
        db.add(
            ChecklistItem(
                project_id=project.id,
                finding_id=f.id,
                title=f.title,
                dimension=f.dimension,
                stage=f.stage,
                origin="Original request" if f.source_excerpt else "Analysis gap",
                status_label=f.classification,
                is_blocker=(f.priority == "Blocker" and f.classification in ("Missing", "Unclear")),
                completed=False,
                notes=f.conflict_note or "",
            )
        )

        # Scope item
        if f.classification == "Confirmed":
            db.add(
                ScopeItem(
                    project_id=project.id,
                    category="included",
                    title=f.title,
                    details=f.description,
                    source_label="Original request",
                )
            )
        elif f.classification == "Inferred":
            db.add(
                ScopeItem(
                    project_id=project.id,
                    category="unapproved",
                    title=f.title,
                    details=f.description,
                    source_label="AI inference (unconfirmed)",
                )
            )

    if extra_scope_exclusions:
        for cat, stitle, sdetails in extra_scope_exclusions:
            db.add(
                ScopeItem(
                    project_id=project.id,
                    category=cat,
                    title=stitle,
                    details=sdetails,
                    source_label="Freelancer boundary",
                )
            )

    created_questions = []
    for qdata in analysis["questions"]:
        linked = finding_by_title.get(qdata.get("finding_title", ""))
        q = Question(
            project_id=project.id,
            finding_id=linked.id if linked else None,
            dimension=qdata["dimension"],
            text=qdata["text"],
            priority=qdata["priority"],
            why_it_matters=qdata.get("why_it_matters", ""),
            status="open",
        )
        db.add(q)
        db.flush()
        created_questions.append(q)

    for edge in build_default_dependencies(created_findings):
        db.add(DependencyEdge(project_id=project.id, **edge))

    brief_sections = build_brief_sections(project, created_findings, created_questions)
    db.add(
        BriefVersion(
            project_id=project.id,
            version_number=1,
            title=f"{project.title} — Project Brief v1",
            sections=brief_sections,
            outstanding_questions=[
                {"priority": q.priority, "dimension": q.dimension, "text": q.text}
                for q in created_questions
                if q.status == "open"
            ],
            approval_status="Pending",
            change_summary="Initial generated brief from client request analysis",
        )
    )

    db.add(
        ActivityLog(
            project_id=project.id,
            action="Project analyzed",
            details=f"Extracted {len(created_findings)} findings and {len(created_questions)} clarification questions ({count} PII item(s) masked).",
        )
    )
    db.commit()
    return project
