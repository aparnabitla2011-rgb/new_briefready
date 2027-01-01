"""BriefReady AI Requirement Analysis Engine.

Supports:
1. Sensitive contact information masking (PII redaction) before AI processing.
2. Project type detection.
3. Structured 8-dimension requirement extraction with Confirmed / Unclear / Missing / Inferred labels
   and verbatim source excerpts.
4. Prioritized clarification question generation (Blocker / Important / Optional) + why it matters.
5. Re-analysis incorporating manually recorded client responses.
6. Scope-change detection comparing new client messages with an agreed brief.
7. Optional live LLM integration (OpenAI / Gemini / Ollama) with automatic deterministic fallback.
"""

import json
import os
import re
from typing import Dict, List, Tuple, Any, Optional, Literal
import httpx
from pydantic import BaseModel, Field


# Pydantic schema enforcing formal LLM structured outputs
from .llm import ask_json


class StructuredFinding(BaseModel):
    dimension: str
    title: str
    description: str = ""
    classification: Literal["Confirmed", "Unclear", "Missing", "Inferred"] = "Unclear"
    source_excerpt: str = ""
    source_type: Literal["original_request", "client_response", "manual", "scope_change"] = "original_request"
    stage: Literal["Quotation", "Design", "Development", "Launch"] = "Quotation"
    priority: Literal["Blocker", "Important", "Optional"] = "Important"
    conflict_note: str = ""


class StructuredQuestion(BaseModel):
    dimension: str = "Scope and Deliverables"
    text: str
    priority: Literal["Blocker", "Important", "Optional"] = "Important"
    why_it_matters: str = ""
    finding_title: str = ""


class StructuredAnalysisOutput(BaseModel):
    project_type: str = "Digital Project"
    summary: str = ""
    findings: List[StructuredFinding] = Field(default_factory=list)
    questions: List[StructuredQuestion] = Field(default_factory=list)

DIMENSIONS = [
    "Scope and Deliverables",
    "Business Goals and Audience",
    "Features and Functionality",
    "Timeline and Deadlines",
    "Budget and Pricing",
    "Technology and Hosting",
    "Content and Assets",
    "Design and Appearance",
]

STAGES = ["Quotation", "Design", "Development", "Launch"]

CLASSIFICATIONS = ["Confirmed", "Unclear", "Missing", "Inferred"]

PRIORITIES = ["Blocker", "Important", "Optional"]


# ---------------------------------------------------------------------------
# 1. PII Masking
# ---------------------------------------------------------------------------

def mask_sensitive_info(text: str) -> Tuple[str, int, List[Dict[str, str]]]:
    """Mask emails, phone numbers, URLs, social handles, and card/ID-like digits."""
    if not text:
        return "", 0, []

    masked = text
    findings: List[Dict[str, str]] = []

    patterns = [
        ("EMAIL", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[REDACTED_EMAIL]"),
        ("CARD", r"\b(?:\d{4}[-\s]?){3}\d{4}\b", "[REDACTED_CARD]"),
        ("PHONE", r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|\d{5}[\s.-]?\d{5})(?!\w)", "[REDACTED_PHONE]"),
        ("URL", r"https?://[^\s,;)>\]]+", "[REDACTED_URL]"),
        ("HANDLE", r"(?<!\w)@[A-Za-z0-9_]{3,30}\b", "[REDACTED_HANDLE]"),
    ]

    for label, pattern, replacement in patterns:
        matches = list(re.finditer(pattern, masked))
        for m in matches:
            findings.append({"type": label, "preview": _safe_preview(m.group(0))})
        masked = re.sub(pattern, replacement, masked)

    return masked, len(findings), findings


def _safe_preview(value: str) -> str:
    if len(value) <= 4:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


# ---------------------------------------------------------------------------
# 2. Project Type Detection
# ---------------------------------------------------------------------------

def detect_project_type(text: str) -> str:
    t = text.lower()
    scores = {
        "Mobile App": sum(1 for k in ["mobile app", "ios", "android", "flutter", "react native", "app store", "play store", "push notification"] if k in t),
        "E-Commerce Store": sum(1 for k in ["ecommerce", "e-commerce", "online store", "shop", "cart", "checkout", "shopify", "woocommerce", "inventory", "product catalog", "payment gateway", "stripe", "razorpay"] if k in t),
        "Web Application / SaaS": sum(1 for k in ["saas", "web app", "dashboard", "portal", "login", "authentication", "subscription", "admin panel", "api", "analytics", "crm", "booking system"] if k in t),
        "Business Website": sum(1 for k in ["website", "landing page", "portfolio", "company site", "business site", "homepage", "redesign", "webflow", "wordpress"] if k in t),
        "Branding & UI/UX Design": sum(1 for k in ["logo", "brand identity", "branding", "figma", "wireframe", "ui/ux", "design system", "style guide", "mockup"] if k in t),
        "Marketing & SEO Campaign": sum(1 for k in ["seo", "marketing", "campaign", "social media", "ads", "google ads", "content strategy", "funnel", "conversion", "newsletter"] if k in t),
        "Consulting / Strategy": sum(1 for k in ["audit", "consulting", "strategy", "advisory", "workshop", "roadmap", "architecture review"] if k in t),
    }
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "Digital Project"


# ---------------------------------------------------------------------------
# 3. Built-in Intelligent Structured Analyzer
# ---------------------------------------------------------------------------

def _split_sentences(text: str) -> List[str]:
    raw = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [s.strip() for s in raw if s.strip()]


def _find_sentence(sentences: List[str], keywords: List[str]) -> str:
    for s in sentences:
        low = s.lower()
        if any(k in low for k in keywords):
            return s[:260]
    return ""


def _has_any(text: str, keywords: List[str]) -> bool:
    low = text.lower()
    return any(k in low for k in keywords)


def _builtin_analyze(
    request_text: str,
    answered_qa: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Deterministic, evidence-backed 8-dimension requirement analysis."""
    answered_qa = answered_qa or []
    combined_responses = "\n".join(
        f"Client answer to '{qa.get('question', '')}': {qa.get('answer', '')}"
        for qa in answered_qa
        if qa.get("answer", "").strip()
    )
    full_text = request_text.strip()
    if combined_responses:
        full_text = f"{full_text}\n{combined_responses}"

    sentences = _split_sentences(request_text)
    resp_sentences = _split_sentences(combined_responses) if combined_responses else []
    all_sentences = sentences + resp_sentences
    low = full_text.lower()

    project_type = detect_project_type(full_text)
    findings: List[Dict[str, Any]] = []
    questions: List[Dict[str, Any]] = []

    def add_finding(
        dimension: str,
        title: str,
        description: str,
        classification: str,
        excerpt: str = "",
        source_type: str = "original_request",
        stage: str = "Quotation",
        priority: str = "Important",
        conflict_note: str = "",
    ):
        findings.append({
            "dimension": dimension,
            "title": title,
            "description": description,
            "classification": classification,
            "source_excerpt": excerpt,
            "source_type": source_type,
            "stage": stage,
            "priority": priority,
            "conflict_note": conflict_note,
        })

    def add_question(
        dimension: str,
        text: str,
        priority: str,
        why: str,
        finding_title: str = "",
    ):
        # Skip if already answered cleanly
        for qa in answered_qa:
            if qa.get("answer", "").strip() and qa.get("dimension") == dimension:
                if _token_overlap(qa.get("question", ""), text) > 0.45:
                    return
        questions.append({
            "dimension": dimension,
            "text": text,
            "priority": priority,
            "why_it_matters": why,
            "finding_title": finding_title,
        })

    def source_meta(excerpt: str) -> str:
        if not excerpt:
            return "original_request"
        if excerpt in combined_responses:
            return "client_response"
        return "original_request"

    # ---- Dimension 1: Scope and Deliverables ----
    page_match = re.findall(r"\b(\d+)\s*(?:pages?|screens?|sections?|views?)\b", low)
    named_pages = [
        p for p in ["home", "homepage", "about", "services", "pricing", "contact", "blog", "portfolio", "faq", "dashboard", "checkout", "product page", "landing page", "admin"]
        if p in low
    ]
    if page_match or len(named_pages) >= 2:
        ex = _find_sentence(all_sentences, ["page", "screen", "section", "home", "about", "contact", "dashboard", "landing"])
        detail = []
        if page_match:
            detail.append(f"Approx. {page_match[0]} pages/screens mentioned.")
        if named_pages:
            detail.append("Mentioned sections: " + ", ".join(p.title() for p in named_pages[:8]) + ".")
        add_finding(
            "Scope and Deliverables",
            "Core pages / deliverable structure",
            " ".join(detail) or "Client described specific pages or deliverables.",
            "Confirmed",
            ex,
            source_meta(ex),
            stage="Quotation",
            priority="Blocker",
        )
    else:
        ex = _find_sentence(all_sentences, ["website", "app", "store", "platform", "redesign", "project", "need a", "build"])
        add_finding(
            "Scope and Deliverables",
            "Exact pages, screens, and deliverables",
            "The high-level project type is mentioned, but the exact number of pages, screens, and final deliverables is not defined.",
            "Unclear" if ex else "Missing",
            ex,
            source_meta(ex),
            stage="Quotation",
            priority="Blocker",
        )
        add_question(
            "Scope and Deliverables",
            "Which exact pages, screens, or deliverables must be included in version 1 (and what should wait for later)?",
            "Blocker",
            "Without a bounded deliverable list, it is impossible to quote accurately or prevent scope creep.",
            "Exact pages, screens, and deliverables",
        )

    rev_match = re.search(r"(\d+)\s*(?:rounds? of )?revisions?", low)
    if rev_match or "revision" in low:
        ex = _find_sentence(all_sentences, ["revision"])
        add_finding(
            "Scope and Deliverables",
            "Revision rounds included",
            f"Revision expectation noted ({rev_match.group(1)} rounds)." if rev_match else "Revisions mentioned, exact number needs confirmation.",
            "Confirmed" if rev_match else "Unclear",
            ex,
            source_meta(ex),
            stage="Quotation",
            priority="Important",
        )
    else:
        add_finding(
            "Scope and Deliverables",
            "Revision rounds & acceptance criteria",
            "The number of included revision rounds and the sign-off process are not stated.",
            "Missing",
            "",
            stage="Quotation",
            priority="Important",
        )
        add_question(
            "Scope and Deliverables",
            "How many rounds of revisions should be included, and who gives final sign-off for each milestone?",
            "Important",
            "Undefined revision limits frequently cause unpaid rework and delayed launches.",
            "Revision rounds & acceptance criteria",
        )

    # ---- Dimension 2: Business Goals and Audience ----
    goal_kw = ["increase", "leads", "sales", "conversion", "customers", "users", "bookings", "brand awareness", "trust", "showcase", "goal", "objective", "target audience", "audience", "b2b", "b2c", "students", "patients", "clients"]
    goal_ex = _find_sentence(all_sentences, goal_kw)
    if goal_ex:
        add_finding(
            "Business Goals and Audience",
            "Target audience & primary business goal",
            "The request references a goal or target audience. Verify measurable success criteria.",
            "Confirmed" if _has_any(goal_ex, ["target", "audience", "b2b", "b2c", "increase", "leads", "sales", "bookings", "goal"]) else "Unclear",
            goal_ex,
            source_meta(goal_ex),
            stage="Design",
            priority="Important",
        )
    else:
        add_finding(
            "Business Goals and Audience",
            "Business objective & target audience",
            "No measurable business outcome (e.g., leads, bookings, sales) or target audience profile was provided.",
            "Missing",
            "",
            stage="Design",
            priority="Important",
        )
        add_question(
            "Business Goals and Audience",
            "Who is the primary target audience, and what main action should visitors take (e.g., book a call, buy, request a quote)?",
            "Important",
            "Design hierarchy, copy tone, and conversion flows depend directly on the business goal and audience.",
            "Business objective & target audience",
        )

    # ---- Dimension 3: Features and Functionality ----
    feature_map = {
        "Authentication / User accounts": ["login", "signup", "sign up", "auth", "user account", "profile", "role"],
        "Payments & checkout": ["payment", "stripe", "razorpay", "paypal", "checkout", "billing", "subscription"],
        "Contact / Lead form": ["contact form", "inquiry form", "lead form", "newsletter", "signup form"],
        "Booking / Scheduling": ["booking", "calendar", "appointment", "schedule"],
        "Search & filtering": ["search", "filter", "sort", "category"],
        "Notifications / Email": ["email", "notification", "sms", "whatsapp", "alert", "push"],
        "CMS / Easy content editing": ["cms", "blog", "edit content", "update myself", "wordpress", "strapi"],
        "Analytics / Tracking": ["analytics", "tracking", "ga4", "pixel", "report"],
        "Multi-language support": ["multi-language", "multilingual", "translation", "hindi", "spanish", "french"],
        "Admin dashboard": ["admin", "back office", "manage users", "manage orders"],
    }
    matched_features = []
    for feat, kws in feature_map.items():
        if _has_any(full_text, kws):
            matched_features.append((feat, _find_sentence(all_sentences, kws)))

    if matched_features:
        for feat, ex in matched_features[:5]:
            add_finding(
                "Features and Functionality",
                feat,
                f"Detected requirement for {feat.lower()}. Confirm edge cases and integration details.",
                "Confirmed",
                ex,
                source_meta(ex),
                stage="Development",
                priority="Blocker" if feat in ["Payments & checkout", "Authentication / User accounts", "Booking / Scheduling"] else "Important",
            )
    else:
        add_finding(
            "Features and Functionality",
            "Required features & third-party integrations",
            "No specific interactive features (forms, payments, login, CMS, booking, integrations) were explicitly listed.",
            "Missing",
            "",
            stage="Development",
            priority="Blocker",
        )
        add_question(
            "Features and Functionality",
            "Which interactive features or integrations are required (e.g., contact forms, payments, booking, login, CRM, WhatsApp button)?",
            "Blocker",
            "Feature complexity is the single biggest driver of development hours and cost.",
            "Required features & third-party integrations",
        )

    # Inferred admin panel if ecommerce / app / booking without explicit admin mention
    if any(k in low for k in ["ecommerce", "e-commerce", "online store", "booking", "mobile app", "saas"]) and not _has_any(low, ["admin", "back office", "manage orders"]):
        add_finding(
            "Features and Functionality",
            "Possible need for an admin dashboard",
            "Inferred from project type: managing products, bookings, or users typically requires a lightweight admin view. Do not assume included until confirmed.",
            "Inferred",
            "",
            stage="Development",
            priority="Important",
        )
        add_question(
            "Features and Functionality",
            "Do you need an admin dashboard to manage content, orders, users, or bookings yourself?",
            "Important",
            "An admin panel significantly adds to scope; AI only inferred this possibility so it must be verified.",
            "Possible need for an admin dashboard",
        )

    # Platform check for mobile apps
    if project_type == "Mobile App":
        has_ios = "ios" in low or "iphone" in low
        has_android = "android" in low
        if has_ios and has_android:
            ex = _find_sentence(all_sentences, ["ios", "android"])
            add_finding(
                "Features and Functionality",
                "Target mobile platforms (iOS & Android)",
                "Client specified both iOS and Android support.",
                "Confirmed",
                ex,
                source_meta(ex),
                stage="Development",
                priority="Blocker",
            )
        elif has_ios or has_android:
            plat = "iOS" if has_ios else "Android"
            ex = _find_sentence(all_sentences, ["ios", "android"])
            add_finding(
                "Features and Functionality",
                f"Target mobile platform ({plat} only?)",
                f"Only {plat} was mentioned. Confirm whether the other platform is needed later or out of scope.",
                "Unclear",
                ex,
                source_meta(ex),
                stage="Development",
                priority="Blocker",
            )
        else:
            add_finding(
                "Features and Functionality",
                "Target mobile platforms (iOS / Android)",
                "Mobile app requested without specifying iOS, Android, or both.",
                "Missing",
                "",
                stage="Development",
                priority="Blocker",
            )
            add_question(
                "Features and Functionality",
                "Should the mobile app launch on iOS, Android, or both platforms simultaneously?",
                "Blocker",
                "Platform choice determines framework selection, testing effort, and store submission steps.",
                "Target mobile platforms (iOS / Android)",
            )

    # ---- Dimension 4: Timeline and Deadlines ----
    exact_date = re.search(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,?\s+\d{4})?)\b", low)
    vague_time = re.search(r"\b(next month|next week|few weeks|couple of weeks|asap|urgent|soon|end of (?:the )?(?:month|quarter|year)|in \d+\s*(?:days?|weeks?|months?))\b", low)
    time_ex = _find_sentence(all_sentences, ["deadline", "launch", "deliver", "next month", "next week", "asap", "urgent", "soon", "weeks", "days", "months", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])

    if exact_date:
        add_finding(
            "Timeline and Deadlines",
            "Target delivery date",
            f"Specific date referenced: {exact_date.group(0)}. Confirm milestone checkpoints and approval turnaround.",
            "Confirmed",
            time_ex,
            source_meta(time_ex),
            stage="Quotation",
            priority="Blocker",
        )
    elif vague_time:
        conflict = ""
        if "asap" in low and ("no rush" in low or "flexible" in low):
            conflict = "Message mentions both urgency ('ASAP') and schedule flexibility — clarify real hard deadline."
        add_finding(
            "Timeline and Deadlines",
            "Ambiguous delivery timeframe",
            f"Client mentioned '{vague_time.group(0)}', which does not specify an exact calendar date or key milestone deadlines.",
            "Unclear",
            time_ex,
            source_meta(time_ex),
            stage="Quotation",
            priority="Blocker",
            conflict_note=conflict,
        )
        add_question(
            "Timeline and Deadlines",
            f"What exact calendar date do you mean by \"{vague_time.group(0)}\", and is it tied to a fixed event or launch?",
            "Blocker",
            "Scheduling, staffing, and rush pricing depend on a firm target date and client review windows.",
            "Ambiguous delivery timeframe",
        )
    else:
        add_finding(
            "Timeline and Deadlines",
            "Project start & launch deadline",
            "No delivery date, launch window, or milestone schedule was mentioned.",
            "Missing",
            "",
            stage="Quotation",
            priority="Blocker",
        )
        add_question(
            "Timeline and Deadlines",
            "What is your ideal launch date, and when can we kick off the project?",
            "Blocker",
            "Timeline expectations affect feasibility, sprint planning, and whether a phased launch is required.",
            "Project start & launch deadline",
        )

    # ---- Dimension 5: Budget and Pricing ----
    budget_match = re.search(r"(?:[\$₹€£]\s?[\d,]+(?:\s?[kKmM])?|\b\d{1,3}(?:,\d{3})+\s*(?:usd|inr|eur|gbp|dollars|rupees)?\b|\b\d+\s?[kK]\s*(?:usd|inr|budget|dollars)?\b)", full_text)
    budget_ex = _find_sentence(all_sentences, ["budget", "price", "cost", "pay", "payment", "$", "₹", "€", "£", "usd", "inr", "milestone", "affordable", "cheap"])
    if budget_match:
        conflict = ""
        if any(w in low for w in ["cheap", "low budget", "minimal", "small budget"]) and len(matched_features) >= 3:
            conflict = "Low/tight budget wording conflicts with the number of requested features — recommend phased MVP scoping."
        add_finding(
            "Budget and Pricing",
            "Supplied budget range",
            f"Budget reference found: {budget_match.group(0).strip()}. Confirm whether this includes hosting, third-party licenses, and tax.",
            "Confirmed",
            budget_ex,
            source_meta(budget_ex),
            stage="Quotation",
            priority="Blocker",
            conflict_note=conflict,
        )
    elif budget_ex:
        add_finding(
            "Budget and Pricing",
            "Unclear budget & payment structure",
            "Budget or affordability was mentioned, but no numeric range or payment schedule was provided.",
            "Unclear",
            budget_ex,
            source_meta(budget_ex),
            stage="Quotation",
            priority="Blocker",
        )
        add_question(
            "Budget and Pricing",
            "What is your target budget range and preferred payment structure (e.g., 50% upfront / 50% on launch)?",
            "Blocker",
            "Knowing the budget early prevents proposing solutions that are over-engineered or misaligned.",
            "Unclear budget & payment structure",
        )
    else:
        add_finding(
            "Budget and Pricing",
            "Budget range & payment terms",
            "No budget, pricing expectation, or payment milestone structure was supplied. Do not include invented numbers in the brief.",
            "Missing",
            "",
            stage="Quotation",
            priority="Blocker",
        )
        add_question(
            "Budget and Pricing",
            "Do you have a target budget range allocated for this project, and how do you prefer to handle milestone payments?",
            "Blocker",
            "Budget clarity determines scope trade-offs and avoids wasted quotation cycles.",
            "Budget range & payment terms",
        )

    # ---- Dimension 6: Technology and Hosting ----
    tech_kws = ["wordpress", "webflow", "shopify", "react", "next.js", "nextjs", "flutter", "react native", "python", "fastapi", "node", "laravel", "django", "aws", "vercel", "netlify", "firebase", "supabase", "hosting", "domain", "maintenance", "ssl", "database", "mysql", "postgres"]
    tech_ex = _find_sentence(all_sentences, tech_kws)
    if tech_ex:
        has_hosting = _has_any(full_text, ["hosting", "domain", "aws", "vercel", "netlify", "server", "go live", "maintenance"])
        add_finding(
            "Technology and Hosting",
            "Technology stack & hosting preferences",
            "Technology or platform preference mentioned. " + ("Hosting/domain ownership noted." if has_hosting else "Domain, hosting, and ongoing maintenance ownership still need confirmation."),
            "Confirmed" if has_hosting else "Unclear",
            tech_ex,
            source_meta(tech_ex),
            stage="Launch",
            priority="Important",
        )
        if not has_hosting:
            add_question(
                "Technology and Hosting",
                "Do you already own the domain and hosting account, and will you need ongoing maintenance after launch?",
                "Important",
                "Deployment access and post-launch maintenance are frequent hidden costs during handoff.",
                "Technology stack & hosting preferences",
            )
    else:
        add_finding(
            "Technology and Hosting",
            "Domain, hosting, tech stack & maintenance",
            "No technology stack preference, domain/hosting ownership, or post-launch maintenance plan was specified.",
            "Missing",
            "",
            stage="Launch",
            priority="Important",
        )
        add_question(
            "Technology and Hosting",
            "Who will handle the domain, hosting, and ongoing updates after launch, and do you have a preferred tech platform?",
            "Important",
            "Determines deployment workflow, recurring third-party costs, and handoff responsibilities.",
            "Domain, hosting, tech stack & maintenance",
        )

    # ---- Dimension 7: Content and Assets ----
    content_kws = ["content", "copywriting", "copy", "images", "photos", "videos", "logo", "brand guidelines", "assets", "icons", "fonts", "pdf", "text"]
    content_ex = _find_sentence(all_sentences, content_kws)
    if content_ex:
        add_finding(
            "Content and Assets",
            "Content, imagery & brand assets ownership",
            "Content or assets were referenced. Confirm exact readiness date and who writes/sources missing items.",
            "Confirmed" if _has_any(content_ex, ["we will provide", "i have", "already have", "client will supply", "ready"]) else "Unclear",
            content_ex,
            source_meta(content_ex),
            stage="Design",
            priority="Important",
        )
    else:
        add_finding(
            "Content and Assets",
            "Who provides copy, images & branding assets",
            "It is not specified whether the client or freelancer provides written copy, photography, logo files, and brand guidelines.",
            "Missing",
            "",
            stage="Design",
            priority="Blocker",
        )
        add_question(
            "Content and Assets",
            "Will you provide the written copy, photos, logo, and branding assets, or should content creation be quoted separately?",
            "Blocker",
            "Missing client content is the #1 cause of stalled design and launch delays.",
            "Who provides copy, images & branding assets",
        )

    # ---- Dimension 8: Design and Appearance ----
    design_kws = ["modern", "clean", "minimal", "professional", "bold", "luxury", "playful", "colorful", "dark mode", "light mode", "responsive", "mobile-friendly", "mobile friendly", "accessibility", "inspiration", "reference", "style", "aesthetic", "look and feel", "figma"]
    design_ex = _find_sentence(all_sentences, design_kws)
    if design_ex:
        is_vague_design = _has_any(design_ex, ["modern", "clean", "professional", "nice", "good looking", "sleek"]) and not _has_any(design_ex, ["figma", "brand guide", "color palette", "reference", "example", "like "])
        add_finding(
            "Design and Appearance",
            "Visual style & look-and-feel direction",
            "Subjective design adjectives mentioned without reference websites, color palette, or brand guide." if is_vague_design else "Design preferences or references were provided.",
            "Unclear" if is_vague_design else "Confirmed",
            design_ex,
            source_meta(design_ex),
            stage="Design",
            priority="Optional" if not is_vague_design else "Important",
        )
        if is_vague_design:
            add_question(
                "Design and Appearance",
                "Could you share 2–3 reference websites/apps whose style you like (and any colors or styles to avoid)?",
                "Important",
                "Terms like \"modern\" and \"professional\" mean very different things to different clients.",
                "Visual style & look-and-feel direction",
            )
    else:
        add_finding(
            "Design and Appearance",
            "Visual direction & responsive requirements",
            "No brand colors, reference examples, or UI style preferences were specified.",
            "Missing",
            "",
            stage="Design",
            priority="Optional",
        )
        add_question(
            "Design and Appearance",
            "Do you have existing brand guidelines or 2–3 reference sites that reflect the visual direction you want?",
            "Optional",
            "Early visual alignment reduces design iterations and speeds up mockup approval.",
            "Visual direction & responsive requirements",
        )

    # Extra inferred finding for SEO/analytics/mobile responsiveness on websites
    if project_type in ("Business Website", "E-Commerce Store", "Web Application / SaaS") and not _has_any(low, ["responsive", "mobile-friendly", "mobile friendly", "seo"]):
        add_finding(
            "Design and Appearance",
            "Mobile responsiveness & basic SEO setup",
            "Inferred standard expectation for modern web builds. Confirm whether mobile-first QA and basic on-page SEO metadata are in scope.",
            "Inferred",
            "",
            stage="Launch",
            priority="Optional",
        )

    # Summary paragraph
    counts = _count_classifications(findings)
    summary = (
        f"Detected likely project type: {project_type}. "
        f"Extracted {len(findings)} requirement findings across 8 dimensions: "
        f"{counts['Confirmed']} confirmed, {counts['Unclear']} unclear, "
        f"{counts['Missing']} missing, and {counts['Inferred']} inferred. "
        f"Generated {len(questions)} prioritized clarification question(s)."
    )

    return {
        "project_type": project_type,
        "summary": summary,
        "findings": findings,
        "questions": questions,
        "engine": "builtin-structured",
    }


def _token_overlap(a: str, b: str) -> float:
    ta = set(re.findall(r"[a-z]{3,}", a.lower()))
    tb = set(re.findall(r"[a-z]{3,}", b.lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(len(ta), len(tb))


def _count_classifications(findings: List[Dict[str, Any]]) -> Dict[str, int]:
    c = {"Confirmed": 0, "Unclear": 0, "Missing": 0, "Inferred": 0}
    for f in findings:
        cls = f.get("classification", "Unclear")
        if cls in c:
            c[cls] += 1
    return c


# ---------------------------------------------------------------------------
# 4. Optional Live LLM Provider (OpenAI / Gemini / Ollama) with safe fallback
# ---------------------------------------------------------------------------

def _llm_prompt(masked_text: str, answered_qa: List[Dict[str, str]]) -> str:
    qa_block = ""
    if answered_qa:
        lines = [f"- Q: {x.get('question')}\n  A: {x.get('answer')}" for x in answered_qa if x.get("answer")]
        if lines:
            qa_block = "\n\nRecorded client answers:\n" + "\n".join(lines)

    return f"""You are BriefReady, an evidence-backed requirement verification assistant for freelancers.
Analyze the following (already PII-masked) client request and return ONLY valid JSON matching this schema:
{{
  "project_type": "string",
  "summary": "string",
  "findings": [
    {{
      "dimension": "one of: {', '.join(DIMENSIONS)}",
      "title": "short title",
      "description": "explanation",
      "classification": "Confirmed | Unclear | Missing | Inferred",
      "source_excerpt": "exact quote from client text or empty string if missing/inferred",
      "source_type": "original_request | client_response",
      "stage": "Quotation | Design | Development | Launch",
      "priority": "Blocker | Important | Optional",
      "conflict_note": "optional conflict warning or empty string"
    }}
  ],
  "questions": [
    {{
      "dimension": "one of the 8 dimensions",
      "text": "clear client-facing question",
      "priority": "Blocker | Important | Optional",
      "why_it_matters": "one sentence explaining why this matters",
      "finding_title": "matching finding title"
    }}
  ]
}}
Rules:
- Never invent budget numbers, dates, or deliverables. Mark unstated details as Missing.
- Mark vague wording (like "modern", "next month") as Unclear.
- Mark AI assumptions as Inferred.
- Preserve exact source wording in source_excerpt whenever possible.

Client request:
\"\"\"{masked_text}\"\"\"{qa_block}"""


def analyze_request(
    masked_text: str,
    answered_qa: Optional[List[Dict[str, str]]] = None,
    settings: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Analyze with the selected LLM. There is no silent rule-based fallback."""
    answered_qa = answered_qa or []
    # Offline rules exist only for the automated tests.
    if os.getenv("ALLOW_BUILTIN") == "1" and (settings or {}).get("llm_provider") == "builtin":
        return _builtin_analyze(masked_text, answered_qa)
    raw, engine = ask_json(_llm_prompt(masked_text, answered_qa), settings or {})
    result = _validate_structured_output(raw, engine)
    if result is None:
        raise RuntimeError("The AI answer did not match the expected format. Please try again.")
    return result


def _validate_structured_output(raw_json: Dict[str, Any], engine: str) -> Optional[Dict[str, Any]]:
    """Validate LLM JSON, repairing small enum mistakes instead of rejecting everything."""
    try:
        allowed = {"classification": CLASSIFICATIONS, "priority": PRIORITIES, "stage": STAGES,
                   "source_type": ["original_request", "client_response"]}
        for item in raw_json.get("findings", []) + raw_json.get("questions", []):
            for key, values in allowed.items():
                if key in item and item[key] not in values:
                    del item[key]
            for key in [k for k, v in item.items() if v is None]:
                del item[key]
        data = StructuredAnalysisOutput.model_validate(raw_json).model_dump()
        if not data["findings"]:
            return None
        data["engine"] = engine
        return data
    except Exception:
        return None


def llm_scope_change(message_text: str, findings: List[Any], brief_sections: Dict[str, str], settings: Dict[str, str]) -> Dict[str, Any]:
    """Compare a new client message with the agreed brief using the LLM."""
    known = "\n".join(f"- [{f.classification}] {f.title}: {f.description}" for f in findings)
    brief = "\n".join(f"{k}: {v}" for k, v in (brief_sections or {}).items())
    raw, _ = ask_json(f"""You assess scope changes for a freelancer. Compare the new client message with the agreed brief.
Judge only what this message says. Never invent agreed terms. Estimates are rough and depend on this specific request.
Return ONLY JSON: {{"severity":"Low|Medium|High","risk_score":0-100,"est_hours":"","est_cost_range":"","est_schedule":"",
"impact_cost":"one sentence","impact_timeline":"one sentence","recommended_options":["","",""],
"items":[{{"type":"Added requirement|Changed requirement|Removed / deferred|Contradiction","item":"","section":"",
"risk":"Low|Medium|High","quote":"exact words from message","est_hours":"","explanation":"","agreed_brief":"what the brief says now"}}]}}

FINDINGS:
{known}

BRIEF:
{brief}

NEW MESSAGE:
{message_text}""", settings)
    text = lambda d, k, v="": str(d.get(k) or v)
    items = [{k: text(i, k) for k in ("type", "item", "section", "risk", "quote", "est_hours", "explanation", "agreed_brief")}
             for i in raw.get("items", []) if isinstance(i, dict)]
    rows = [{"section": i["section"], "agreed_brief": i.pop("agreed_brief"), "new_request": i["quote"],
             "delta_type": i["type"], "risk": i["risk"]} for i in items]
    severity = raw.get("severity") if raw.get("severity") in ("Low", "Medium", "High") else "Medium"
    names = [i["item"] for i in items]
    return {
        "detected_items": items, "comparison_rows": rows, "severity": severity,
        "impact_cost": text(raw, "impact_cost", "To be assessed"),
        "impact_timeline": text(raw, "impact_timeline", "To be assessed"),
        "impact_deliverables": "; ".join(names),
        "impact_detail": {
            "severity": severity, "risk_score": raw.get("risk_score", 0),
            "est_hours": text(raw, "est_hours", "To be assessed"),
            "est_cost_range": text(raw, "est_cost_range", "Confirm before quoting"),
            "est_schedule": text(raw, "est_schedule", "To be assessed"),
            "added_count": sum(i["type"].startswith("Added") for i in items),
            "contradiction_count": sum(i["type"] == "Contradiction" for i in items),
            "affected_deliverables": names,
            "recommended_options": [str(x) for x in raw.get("recommended_options", [])],
        },
    }


# ---------------------------------------------------------------------------
# 5. Library Question Keyword Matcher
# ---------------------------------------------------------------------------

def suggest_library_questions(
    request_text: str,
    findings: List[Any],
    library_questions: List[Any],
    existing_texts: List[str],
) -> List[Any]:
    """Return saved library questions relevant to this project that aren't already added."""
    haystack = request_text.lower()
    for f in findings:
        title = f.title if hasattr(f, "title") else f.get("title", "")
        dim = f.dimension if hasattr(f, "dimension") else f.get("dimension", "")
        haystack += f" {title.lower()} {dim.lower()}"

    existing_low = {t.strip().lower() for t in existing_texts}
    scored = []
    for lq in library_questions:
        if lq.question_text.strip().lower() in existing_low:
            continue
        kws = [k.strip().lower() for k in (lq.keywords or "").split(",") if k.strip()]
        hits = sum(1 for k in kws if k in haystack)
        # Also boost if dimension has missing/unclear items
        dim_missing = any(
            (getattr(f, "dimension", "") == lq.dimension)
            and (getattr(f, "classification", "") in ("Missing", "Unclear"))
            for f in findings
        )
        score = hits * 2 + (1 if dim_missing else 0)
        if score > 0:
            scored.append((score, lq))

    scored.sort(key=lambda x: (-x[0], x[1].id))
    return [item[1] for item in scored[:6]]


# ---------------------------------------------------------------------------
# 6. Structured Brief Generation (NEVER invents budget or unconfirmed facts!)
# ---------------------------------------------------------------------------

def build_brief_sections(project: Any, findings: List[Any], questions: List[Any]) -> Dict[str, str]:
    def by_dim(dim: str):
        return [f for f in findings if f.dimension == dim]

    def format_findings(dim: str, budget_guard: bool = False) -> str:
        items = by_dim(dim)
        if not items:
            return "To be confirmed."
        lines = []
        for f in items:
            if budget_guard and f.classification in ("Missing", "Unclear", "Inferred"):
                lines.append(f"- [To be confirmed] {f.title}: {f.description}")
            elif f.classification == "Confirmed":
                src = f' (Source: "{f.source_excerpt[:100]}")' if f.source_excerpt else ""
                lines.append(f"- [Confirmed] {f.title}: {f.description}{src}")
            elif f.classification == "Unclear":
                lines.append(f"- [To be confirmed — Unclear] {f.title}: {f.description}")
            elif f.classification == "Missing":
                lines.append(f"- [To be confirmed — Missing] {f.title}: {f.description}")
            else:
                lines.append(f"- [Assumption — Inferred, needs client confirmation] {f.title}: {f.description}")
        return "\n".join(lines)

    confirmed_count = sum(1 for f in findings if f.classification == "Confirmed")
    open_q_count = sum(1 for q in questions if q.status == "open")

    budget_items = by_dim("Budget and Pricing")
    has_confirmed_budget = any(f.classification == "Confirmed" for f in budget_items)
    if has_confirmed_budget:
        budget_text = format_findings("Budget and Pricing", budget_guard=True)
    else:
        budget_text = "To be confirmed — no budget or pricing information has been supplied or confirmed by the client."

    return {
        "Overview": (
            f"Project: {project.title}\n"
            f"Project Type: {project.project_type}\n"
            f"Client: {project.client_name or 'To be confirmed'}\n"
            f"Status: {confirmed_count}/{len(findings)} requirements confirmed; {open_q_count} clarification question(s) open.\n"
            f"Policy: Only confirmed facts are treated as agreed scope. All unresolved details are explicitly marked \"To be confirmed\"."
        ),
        "Objectives & Audience": format_findings("Business Goals and Audience"),
        "Scope & Deliverables": format_findings("Scope and Deliverables"),
        "Features & Functionality": format_findings("Features and Functionality"),
        "Timeline & Deadlines": format_findings("Timeline and Deadlines"),
        "Budget & Payment Terms": budget_text,
        "Technology & Hosting": format_findings("Technology and Hosting"),
        "Content & Assets": format_findings("Content and Assets"),
        "Design & Appearance": format_findings("Design and Appearance"),
        "Assumptions & Open Items": (
            "Items marked [Inferred] are AI suggestions that have NOT been approved by the client.\n"
            "Items marked [To be confirmed] must be resolved before treating them as binding commitments."
        ),
    }


# ---------------------------------------------------------------------------
# 7. Readiness Calculation for Quotation / Design / Development / Launch
# ---------------------------------------------------------------------------

def compute_readiness(findings: List[Any], questions: List[Any]) -> Dict[str, Any]:
    """Detailed weighted project-stage readiness intelligence."""
    weight_map = {"Blocker": 3, "Important": 2, "Optional": 1}
    stages = {}
    stage_order_index = {s: i for i, s in enumerate(STAGES)}

    for stage in STAGES:
        stage_findings = [f for f in findings if f.stage == stage]
        stage_idx = stage_order_index[stage]

        # Upstream blockers from earlier stages that cascade forward
        upstream_blockers = [
            f.title for f in findings
            if stage_order_index.get(f.stage, 0) < stage_idx
            and f.priority == "Blocker"
            and f.classification in ("Missing", "Unclear")
        ]

        if not stage_findings:
            stages[stage] = {
                "score": 100 if not upstream_blockers else 75,
                "weighted_score": 100 if not upstream_blockers else 75,
                "status": "Ready" if not upstream_blockers else "At Risk",
                "risk_level": "Low" if not upstream_blockers else "Moderate",
                "blockers": [],
                "upstream_blockers": upstream_blockers[:3],
                "confirmed": 0,
                "human_verified": 0,
                "inferred_count": 0,
                "missing_count": 0,
                "unclear_count": 0,
                "total": 0,
                "reason": "No stage-specific requirements flagged." if not upstream_blockers else f"Waiting on upstream blocker(s): {', '.join(upstream_blockers[:2])}.",
                "next_action": "Ready to proceed." if not upstream_blockers else "Resolve earlier stage blockers first.",
            }
            continue

        confirmed = sum(1 for f in stage_findings if f.classification == "Confirmed")
        human_verified = sum(1 for f in stage_findings if getattr(f, "verified_by_human", False))
        missing_count = sum(1 for f in stage_findings if f.classification == "Missing")
        unclear_count = sum(1 for f in stage_findings if f.classification == "Unclear")
        inferred_count = sum(1 for f in stage_findings if f.classification == "Inferred")

        total_w = sum(weight_map.get(f.priority, 1) for f in stage_findings) or 1
        confirmed_w = sum(
            weight_map.get(f.priority, 1) for f in stage_findings if f.classification == "Confirmed"
        )
        weighted_score = int(round((confirmed_w / total_w) * 100))

        blockers = [
            f.title for f in stage_findings
            if f.classification in ("Missing", "Unclear") and f.priority == "Blocker"
        ]
        unresolved_non_blockers = [
            f.title for f in stage_findings
            if f.classification in ("Missing", "Unclear", "Inferred") and f.priority != "Blocker"
        ]

        if blockers:
            status = "Blocked"
            risk_level = "High"
            reason = f"Blocked by {len(blockers)} critical decision(s): {', '.join(blockers[:2])}."
            next_action = f"Get client confirmation on '{blockers[0]}' before starting {stage.lower()}."
        elif upstream_blockers and weighted_score < 85:
            status = "At Risk"
            risk_level = "Moderate"
            reason = f"Earlier stage blocker(s) still open ({len(upstream_blockers)}): {', '.join(upstream_blockers[:2])}."
            next_action = f"Close upstream blocker '{upstream_blockers[0]}' to unlock {stage.lower()}."
        elif weighted_score >= 80 and missing_count == 0:
            status = "Ready"
            risk_level = "Low"
            reason = "All critical decisions for this stage are confirmed."
            next_action = f"Proceed with {stage.lower()} using the verified brief."
        else:
            status = "At Risk"
            risk_level = "Moderate"
            reason = f"{len(unresolved_non_blockers)} detail(s) still unclear, missing, or AI-inferred."
            next_action = (
                f"Review and confirm '{unresolved_non_blockers[0]}'."
                if unresolved_non_blockers
                else f"Complete remaining verifications for {stage.lower()}."
            )

        stages[stage] = {
            "score": weighted_score,
            "weighted_score": weighted_score,
            "status": status,
            "risk_level": risk_level,
            "blockers": blockers,
            "upstream_blockers": upstream_blockers[:3],
            "confirmed": confirmed,
            "human_verified": human_verified,
            "inferred_count": inferred_count,
            "missing_count": missing_count,
            "unclear_count": unclear_count,
            "total": len(stage_findings),
            "reason": reason,
            "next_action": next_action,
        }

    total_w_all = sum(weight_map.get(f.priority, 1) for f in findings) or 1
    confirmed_w_all = sum(
        weight_map.get(f.priority, 1) for f in findings if f.classification == "Confirmed"
    )
    overall_pct = int(round((confirmed_w_all / total_w_all) * 100)) if findings else 0
    open_blockers = sum(1 for q in questions if q.status == "open" and q.priority == "Blocker")
    human_verified_all = sum(1 for f in findings if getattr(f, "verified_by_human", False))

    return {
        "overall_percent": overall_pct,
        "open_blockers": open_blockers,
        "human_verified": human_verified_all,
        "total_findings": len(findings),
        "stages": stages,
    }


# ---------------------------------------------------------------------------
# 8. Default Dependency Edges Generator
# ---------------------------------------------------------------------------

def build_default_dependencies(findings: List[Any]) -> List[Dict[str, Any]]:
    """Create sensible dependency relationships linking foundational findings to downstream stages."""
    edges = []
    if len(findings) < 2:
        return edges

    by_dim: Dict[str, Any] = {}
    for f in findings:
        if f.dimension not in by_dim:
            by_dim[f.dimension] = f

    rules = [
        ("Scope and Deliverables", "Budget and Pricing", "Final quotation depends on confirming the exact deliverables and page count."),
        ("Scope and Deliverables", "Timeline and Deadlines", "Realistic delivery schedule requires knowing the bounded scope."),
        ("Features and Functionality", "Budget and Pricing", "Development pricing depends on interactive feature complexity."),
        ("Features and Functionality", "Timeline and Deadlines", "Feature integrations directly determine build duration."),
        ("Content and Assets", "Design and Appearance", "Final UI layout and mockups depend on receiving copy, images, and brand assets."),
        ("Business Goals and Audience", "Design and Appearance", "Visual hierarchy and CTAs should align with the primary business goal."),
        ("Features and Functionality", "Technology and Hosting", "Tech stack and hosting sizing depend on required features and scale."),
        ("Budget and Pricing", "Scope and Deliverables", "Budget constraints may require phasing optional deliverables into v2."),
    ]
    seen = set()
    for src_dim, tgt_dim, reason in rules:
        s = by_dim.get(src_dim)
        t = by_dim.get(tgt_dim)
        if s and t and s.id != t.id and (s.id, t.id) not in seen:
            seen.add((s.id, t.id))
            edges.append({"source_finding_id": s.id, "target_finding_id": t.id, "reason": reason})
    return edges


# ---------------------------------------------------------------------------
# 9. Advanced Scope Change Detection, Comparison & Impact Analysis (Module 8)
# ---------------------------------------------------------------------------

def analyze_scope_change(message_text: str, findings: List[Any], brief_sections: Dict[str, str]) -> Dict[str, Any]:
    """Deeply compare a new client message against the agreed brief & findings."""
    low = message_text.lower()
    sentences = _split_sentences(message_text)
    sections = brief_sections or {}
    existing_text = " ".join(
        f"{f.title} {f.source_excerpt}"
        for f in findings
        if f.classification in ("Confirmed", "Unclear")
    ).lower()
    existing_text += " " + " ".join(
        line.lower()
        for v in sections.values()
        for line in str(v).splitlines()
        if "[Confirmed]" in line
    )

    def _brief_excerpt(section_name: str, keywords: List[str]) -> str:
        body = str(sections.get(section_name, "")).strip()
        if not body:
            return "Not specified in current brief."
        for line in body.splitlines():
            if any(k in line.lower() for k in keywords):
                return line.strip()[:180]
        return body.splitlines()[0][:180] if body.splitlines() else "Not specified in current brief."

    detected = []
    comparison_rows = []
    total_hours_low = 0
    total_hours_high = 0
    total_days_low = 0
    total_days_high = 0

    feature_probes = [
        ("Multi-language support", "Features & Functionality", ["multi-language", "multilingual", "hindi", "spanish", "french", "translation", "two languages"], 10, 20, 3, 6),
        ("Mobile app (iOS / Android)", "Scope & Deliverables", ["mobile app", "ios app", "android app", "play store", "app store"], 40, 90, 14, 28),
        ("Payment gateway / Checkout", "Features & Functionality", ["payment", "stripe", "razorpay", "paypal", "checkout", "subscription", "online pay"], 12, 24, 3, 7),
        ("Admin dashboard", "Features & Functionality", ["admin dashboard", "admin panel", "back office", "receptionist", "manage orders", "manage users"], 16, 36, 5, 10),
        ("Booking / Calendar system", "Features & Functionality", ["booking", "appointment", "calendar", "scheduling"], 14, 28, 4, 8),
        ("Blog / CMS", "Scope & Deliverables", ["blog", "cms", "article", "news section"], 8, 16, 2, 5),
        ("AI chatbot / Automation", "Features & Functionality", ["chatbot", "ai assistant", "automation", "whatsapp bot", "live chat"], 12, 28, 4, 8),
        ("Analytics / Reporting", "Features & Functionality", ["analytics", "reporting", "dashboard report", "export csv", "metrics"], 6, 14, 2, 4),
        ("Custom animations / 3D / Video", "Design & Appearance", ["animation", "3d", "video background", "motion", "parallax"], 8, 18, 2, 5),
        ("User authentication / Roles", "Features & Functionality", ["login", "user account", "roles", "signup", "permissions"], 10, 22, 3, 6),
        ("Third-party CRM / API integration", "Technology & Hosting", ["crm", "hubspot", "salesforce", "zapier", "webhook", "api integration", "erp"], 8, 20, 2, 6),
        ("Email / SMS / WhatsApp alerts", "Features & Functionality", ["sms", "email alert", "notification", "whatsapp notification", "otp"], 6, 12, 2, 4),
    ]

    for label, section_name, kws, h_lo, h_hi, d_lo, d_hi in feature_probes:
        if any(k in low for k in kws):
            quote = _find_sentence(sentences, kws) or label
            already_in = any(k in existing_text for k in kws)
            delta_type = "Changed requirement" if already_in else "Added work"
            risk = "Medium" if already_in else ("High" if h_hi >= 24 else "Medium")
            explanation = (
                f"Modifies an area already covered in {section_name} ({label}). Re-check edge cases and effort."
                if already_in
                else f"Introduces new deliverable outside the agreed brief ({label}). Requires scope approval before work."
            )
            detected.append({
                "type": delta_type,
                "item": label,
                "section": section_name,
                "risk": risk,
                "quote": quote[:200],
                "est_hours": f"+{h_lo // 2 if already_in else h_lo}–{h_hi // 2 if already_in else h_hi} hrs",
                "explanation": explanation,
            })
            comparison_rows.append({
                "section": section_name,
                "agreed_brief": _brief_excerpt(section_name, kws) if already_in else "Not included in current agreed brief.",
                "new_request": quote[:180],
                "delta_type": delta_type,
                "risk": risk,
            })
            factor = 0.5 if already_in else 1.0
            total_hours_low += int(round(h_lo * factor))
            total_hours_high += int(round(h_hi * factor))
            total_days_low += int(round(d_lo * factor))
            total_days_high += int(round(d_hi * factor))

    # Detect explicit removals / deferrals
    if any(k in low for k in ["remove", "drop", "skip", "don't need", "do not need", "hold off", "phase 2"]):
        quote = _find_sentence(sentences, ["remove", "drop", "skip", "don't need", "do not need", "hold off", "phase 2"])
        detected.append({
            "type": "Removed / deferred",
            "item": "Scope reduction or Phase 2 deferral",
            "section": "Scope & Deliverables",
            "risk": "Low",
            "quote": quote[:200],
            "est_hours": "Potential reduction",
            "explanation": "Client suggests removing or deferring an item. Confirm updated deliverables and pricing impact.",
        })
        comparison_rows.append({
            "section": "Scope & Deliverables",
            "agreed_brief": _brief_excerpt("Scope & Deliverables", ["page", "scope", "deliverable"]),
            "new_request": quote[:180],
            "delta_type": "Removed / deferred",
            "risk": "Low",
        })

    # Detect timeline extensions / postponements (e.g. "extend deadline by 2 days", "push back 1 week")
    ext_match = re.search(
        r"\b(?:extend|push back|postpone|delay|shift|move|extra|add)\b[^.?!\n]{0,40}?\b(\d+)\s*(days?|weeks?|months?)\b",
        low,
    )
    has_ext_phrase = bool(ext_match) or any(
        k in low for k in ["extend the deadline", "extend deadline", "push back the deadline", "delay the launch", "more time", "later date", "extra time"]
    )
    if has_ext_phrase:
        quote = _find_sentence(sentences, ["extend", "push back", "postpone", "delay", "shift", "deadline", "extra", "later", "more time"]) or message_text.strip()
        shift_label = f"+{ext_match.group(1)} {ext_match.group(2)}" if ext_match else "extended schedule"
        detected.append({
            "type": "Changed requirement",
            "item": f"Timeline extension ({shift_label})",
            "section": "Timeline & Deadlines",
            "risk": "Low",
            "quote": quote[:200],
            "est_hours": "No added build hours",
            "explanation": f"Client requested a schedule extension ({shift_label}). Deliverables stay the same; update target launch date and verify milestone alignment.",
        })
        comparison_rows.append({
            "section": "Timeline & Deadlines",
            "agreed_brief": _brief_excerpt("Timeline & Deadlines", ["deadline", "launch", "deliver", "week", "month", "date"]),
            "new_request": quote[:180],
            "delta_type": "Changed requirement",
            "risk": "Low",
        })

    # Detect timeline contradictions (accelerated / rushed deadlines)
    if any(k in low for k in ["earlier", "sooner", "faster", "next week", "asap", "move up", "urgent", "rush", "tomorrow", "this week"]):
        quote = _find_sentence(sentences, ["earlier", "sooner", "faster", "next week", "asap", "move up", "urgent", "rush", "tomorrow", "this week"])
        detected.append({
            "type": "Contradiction",
            "item": "Accelerated timeline request",
            "section": "Timeline & Deadlines",
            "risk": "High",
            "quote": quote[:200],
            "est_hours": "Schedule compression",
            "explanation": "New message asks for a faster or earlier delivery than previously discussed. Review schedule feasibility and rush fees.",
        })
        comparison_rows.append({
            "section": "Timeline & Deadlines",
            "agreed_brief": _brief_excerpt("Timeline & Deadlines", ["deadline", "launch", "deliver", "week", "month", "date"]),
            "new_request": quote[:180],
            "delta_type": "Contradiction",
            "risk": "High",
        })

    # Detect budget contradictions
    if any(k in low for k in ["same budget", "no extra cost", "included for free", "keep the price", "without extra", "same price", "free of cost"]):
        quote = _find_sentence(sentences, ["same budget", "no extra cost", "included for free", "keep the price", "without extra", "same price", "free"])
        detected.append({
            "type": "Contradiction",
            "item": "Budget freeze with scope shift",
            "section": "Budget & Payment Terms",
            "risk": "Critical",
            "quote": quote[:200],
            "est_hours": "Commercial conflict",
            "explanation": "Client requests changes without increasing budget. Recommend a trade-off, scope swap, or Phase 2 deferral.",
        })
        comparison_rows.append({
            "section": "Budget & Payment Terms",
            "agreed_brief": _brief_excerpt("Budget & Payment Terms", ["budget", "price", "cost", "$", "₹", "confirm"]),
            "new_request": quote[:180],
            "delta_type": "Contradiction",
            "risk": "Critical",
        })

    if not detected:
        detected.append({
            "type": "Changed requirement",
            "item": "Unclassified change request",
            "section": "Scope & Deliverables",
            "risk": "Low",
            "quote": message_text.strip()[:200],
            "est_hours": "To be assessed",
            "explanation": "Review this message manually against the current brief version to confirm whether it changes deliverables.",
        })
        comparison_rows.append({
            "section": "Scope & Deliverables",
            "agreed_brief": _brief_excerpt("Scope & Deliverables", ["page", "scope"]),
            "new_request": message_text.strip()[:180],
            "delta_type": "Changed requirement",
            "risk": "Low",
        })

    added_count = sum(1 for d in detected if d["type"] == "Added work")
    contra_count = sum(1 for d in detected if d["type"] == "Contradiction")
    has_critical = any(d.get("risk") == "Critical" for d in detected)

    if has_critical or (contra_count >= 1 and added_count >= 1):
        severity = "Critical"
        risk_score = 90
    elif contra_count >= 1 or added_count >= 2 or total_hours_high >= 32:
        severity = "High"
        risk_score = 72
    elif added_count == 1 or total_hours_high >= 10:
        severity = "Medium"
        risk_score = 48
    else:
        severity = "Low"
        risk_score = 22

    # Convert hours to percentage estimate guidance (based on ~60-hr baseline project)
    pct_lo = max(5, int(round((total_hours_low / 60.0) * 100))) if total_hours_low else 0
    pct_hi = max(pct_lo + 5, int(round((total_hours_high / 60.0) * 100))) if total_hours_high else 0

    if total_hours_high > 0:
        est_hours_str = f"+{total_hours_low}–{total_hours_high} hrs"
        est_cost_pct = f"+{pct_lo}%–{pct_hi}% est. quote adjustment"
        impact_cost = f"{severity} impact — {est_hours_str} ({est_cost_pct}); issue a change order before starting"
    else:
        est_hours_str = "To be assessed"
        est_cost_pct = "Confirm effort before quoting"
        impact_cost = f"{severity} impact — confirm commercial terms before approving"

    has_extension_only = any(d["item"].startswith("Timeline extension") for d in detected) and added_count == 0 and contra_count == 0
    if total_days_high > 0:
        est_schedule = f"+{total_days_low}–{total_days_high} working days"
        impact_timeline = f"{severity} impact — expect {est_schedule} shift unless scope is swapped"
    elif has_extension_only:
        ext_item = next(d["item"] for d in detected if d["item"].startswith("Timeline extension"))
        est_schedule = ext_item.replace("Timeline extension ", "")
        impact_timeline = f"Low risk — schedule relaxed {est_schedule}; update delivery milestones in next Brief version"
    elif contra_count >= 1:
        est_schedule = "Timeline conflict detected"
        impact_timeline = f"{severity} impact — accelerated deadline conflicts with current workload/scope"
    else:
        est_schedule = "0–2 days buffer review"
        impact_timeline = "Low / To be assessed — confirm milestone buffer"

    recommended_options = [
        "Issue a paid Change Order with revised hours & launch date" if added_count else "Document the adjustment in the next Brief version",
        "Defer newly requested items to Phase 2 so the original deadline stays safe",
        "Swap an equal-effort existing deliverable out of Version 1 to keep budget flat" if contra_count else "Confirm written client approval before starting work",
    ]

    impact_detail = {
        "severity": severity,
        "risk_score": risk_score,
        "est_hours": est_hours_str,
        "est_cost_range": est_cost_pct,
        "est_schedule": est_schedule,
        "added_count": added_count,
        "contradiction_count": contra_count,
        "affected_deliverables": [d["item"] for d in detected],
        "recommended_options": recommended_options,
    }

    return {
        "detected_items": detected,
        "comparison_rows": comparison_rows,
        "impact_detail": impact_detail,
        "severity": severity,
        "impact_cost": impact_cost,
        "impact_timeline": impact_timeline,
        "impact_deliverables": "; ".join(d["item"] for d in detected),
    }


# ---------------------------------------------------------------------------
# 10. Brief Version Diff Comparison Engine
# ---------------------------------------------------------------------------

def compare_brief_versions(v_old: Any, v_new: Any) -> Dict[str, Any]:
    """Compare two BriefVersion snapshots section-by-section with line-level diffs."""
    s_old = v_old.sections or {}
    s_new = v_new.sections or {}
    all_keys = list(dict.fromkeys(list(s_old.keys()) + list(s_new.keys())))

    sections_diff = []
    changed_count = 0

    for key in all_keys:
        old_val = str(s_old.get(key, "") or "").strip()
        new_val = str(s_new.get(key, "") or "").strip()
        if old_val == new_val:
            sections_diff.append({
                "section": key,
                "status": "unchanged",
                "added_lines": [],
                "removed_lines": [],
                "old_text": old_val,
                "new_text": new_val,
            })
            continue

        changed_count += 1
        old_lines = [l.strip() for l in old_val.splitlines() if l.strip()]
        new_lines = [l.strip() for l in new_val.splitlines() if l.strip()]
        old_set = set(old_lines)
        new_set = set(new_lines)
        added = [l for l in new_lines if l not in old_set]
        removed = [l for l in old_lines if l not in new_set]
        status = "added" if not old_val else ("removed" if not new_val else "modified")
        sections_diff.append({
            "section": key,
            "status": status,
            "added_lines": added,
            "removed_lines": removed,
            "old_text": old_val,
            "new_text": new_val,
        })

    return {
        "v1": {
            "version_number": v_old.version_number,
            "title": v_old.title,
            "approval_status": v_old.approval_status,
            "approved_by": v_old.approved_by,
        },
        "v2": {
            "version_number": v_new.version_number,
            "title": v_new.title,
            "approval_status": v_new.approval_status,
            "approved_by": v_new.approved_by,
        },
        "changed_sections": changed_count,
        "total_sections": len(all_keys),
        "sections": sections_diff,
    }
