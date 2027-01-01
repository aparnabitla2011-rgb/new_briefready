"""End-to-end verification tests for BriefReady (all 8 modules + PDF export)."""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
# End-to-end workflow tests exercise the deterministic engine; Gemini behavior is
# covered separately without requiring a real API key or network access.
client.put("/api/settings", json={"settings": {"llm_provider": "builtin"}})


def test_dashboard_and_seed_data():
    r = client.get("/api/dashboard")
    assert r.status_code == 200
    data = r.json()
    assert data["stats"]["total_projects"] >= 2
    assert data["stats"]["library_questions"] >= 10
    assert len(data["projects"]) >= 2


def test_pii_masking():
    r = client.post(
        "/api/preview-pii",
        json={"text": "Email me at client@acme.com or call +91 98765 43210, visit https://acme.com"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["count"] >= 3
    assert "client@acme.com" not in body["masked_text"]
    assert "[REDACTED_EMAIL]" in body["masked_text"]


def test_full_end_to_end_workflow():
    # 1. Create project from incomplete request
    create_res = client.post(
        "/api/projects",
        json={
            "title": "Pytest Demo Website",
            "client_name": "Jordan Lee",
            "raw_request": "I need a modern website for my business. Make it professional and deliver it next month. Reach me at jordan@demo.io.",
            "mask_pii": True,
            "save_as_draft": False,
            "auto_analyze": True,
        },
    )
    assert create_res.status_code == 200
    proj = create_res.json()
    pid = proj["id"]
    assert proj["pii_masked_count"] >= 1
    assert "jordan@demo.io" not in proj["masked_request"]
    assert len(proj["findings"]) >= 6
    assert len(proj["questions"]) >= 3

    # Verify trust labels & budget guard (no invented budget!)
    classes = {f["classification"] for f in proj["findings"]}
    assert "Missing" in classes or "Unclear" in classes
    latest_brief = proj["brief_versions"][0]
    assert "To be confirmed" in latest_brief["sections"]["Budget & Payment Terms"]
    assert latest_brief["approval_status"] == "Pending"

    # 2. Record a client response to a question
    q_id = proj["questions"][0]["id"]
    resp = client.post(
        f"/api/questions/{q_id}/respond",
        json={"client_response": "We need 5 pages: Home, About, Services, Pricing, Contact. Budget is $3,000.", "status": "answered"},
    )
    assert resp.status_code == 200
    updated = resp.json()
    answered = [q for q in updated["questions"] if q["id"] == q_id][0]
    assert answered["status"] == "answered"

    # 3. Re-analyze project
    re_res = client.post(f"/api/projects/{pid}/analyze")
    assert re_res.status_code == 200
    re_proj = re_res.json()
    assert re_proj["analysis_engine"] == "builtin-structured"

    # 4. Generate a new brief version & record manual approval
    gen_res = client.post(f"/api/projects/{pid}/brief/generate")
    assert gen_res.status_code == 200
    gen_proj = gen_res.json()
    bv2 = gen_proj["brief_versions"][0]
    assert bv2["version_number"] == 2
    assert bv2["approval_status"] == "Pending"

    app_res = client.post(
        f"/api/briefs/{bv2['id']}/approval",
        json={"approval_status": "Approved", "approved_by": "Jordan Lee", "approval_note": "Approved over email"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"

    # 5. Export valid PDF
    pdf_res = client.get(f"/api/projects/{pid}/brief/pdf?version=2")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-1.4")
    assert len(pdf_res.content) > 1200

    # 6. Scope change detection, comparison & impact analysis (Module 8)
    sc_res = client.post(
        f"/api/projects/{pid}/changes",
        json={"message_text": "Can we also add a multi-language blog and payment gateway with the same budget and finish next week?"},
    )
    assert sc_res.status_code == 200
    changes = sc_res.json()["scope_changes"]
    assert len(changes) == 1
    sc0 = changes[0]
    assert any(d["type"] == "Contradiction" for d in sc0["detected_items"])
    assert any(d["type"] == "Added work" for d in sc0["detected_items"])
    assert len(sc0["comparison_rows"]) >= 3
    assert sc0["severity"] in ("High", "Critical")
    assert sc0["impact_detail"]["est_hours"].startswith("+")
    assert len(sc0["impact_detail"]["recommended_options"]) >= 2

    # 7. Brief version comparison (v1 vs v2)
    cmp_res = client.get(f"/api/projects/{pid}/brief/compare?v1=1&v2=2")
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["total_sections"] >= 8
    assert cmp_data["v1"]["version_number"] == 1
    assert cmp_data["v2"]["version_number"] == 2

    # 8. Detailed stage readiness intelligence
    rd = sc_res.json()["readiness"]
    for stage_name in ("Quotation", "Design", "Development", "Launch"):
        info = rd["stages"][stage_name]
        assert "risk_level" in info
        assert "next_action" in info
        assert "weighted_score" in info

    # Cleanup test project
    del_res = client.delete(f"/api/projects/{pid}")
    assert del_res.status_code == 200


def test_shareable_client_link_flow():
    # Create a fresh project
    create_res = client.post(
        "/api/projects",
        json={
            "title": "Share Link Test Site",
            "client_name": "Meera Nair",
            "raw_request": "I need a modern website for my bakery and want it next month.",
            "mask_pii": True,
            "auto_analyze": True,
        },
    )
    assert create_res.status_code == 200
    proj = create_res.json()
    pid = proj["id"]

    # Generate share link
    link_res = client.post(f"/api/projects/{pid}/share-link")
    assert link_res.status_code == 200
    token = link_res.json()["share_token"]
    assert token

    # Public HTML page loads cleanly
    html_res = client.get(f"/respond/{token}")
    assert html_res.status_code == 200
    assert "Client Clarification Form" in html_res.text

    # Public API returns open questions without leaking internal masked/original request
    pub_res = client.get(f"/api/public/respond/{token}")
    assert pub_res.status_code == 200
    pub_data = pub_res.json()
    assert pub_data["project_title"] == "Share Link Test Site"
    assert "masked_request" not in pub_data
    assert "original_request" not in pub_data
    assert len(pub_data["questions"]) >= 2

    # Client submits answers directly through the public link
    first_q = pub_data["questions"][0]
    submit_res = client.post(
        f"/api/public/respond/{token}",
        json={
            "respondent_name": "Meera Nair",
            "answers": [
                {"question_id": first_q["id"], "answer": "5 pages: Home, Menu, Order, About, Contact."}
            ],
        },
    )
    assert submit_res.status_code == 200
    assert submit_res.json()["saved_count"] == 1

    # Verify freelancer sees the answer directly on the project & linked finding is Confirmed
    updated = client.get(f"/api/projects/{pid}").json()
    assert updated["share_submitted_at"] is not None
    matched_q = [q for q in updated["questions"] if q["id"] == first_q["id"]][0]
    assert matched_q["status"] == "answered"
    assert "5 pages" in matched_q["client_response"]
    if matched_q["finding_id"]:
        linked_f = [f for f in updated["findings"] if f["id"] == matched_q["finding_id"]][0]
        assert linked_f["classification"] == "Confirmed"

    # Revoke link and confirm access is blocked
    rev_res = client.delete(f"/api/projects/{pid}/share-link")
    assert rev_res.status_code == 200
    blocked_res = client.get(f"/api/public/respond/{token}")
    assert blocked_res.status_code == 404

    # Cleanup
    assert client.delete(f"/api/projects/{pid}").status_code == 200


def test_scope_change_syncs_across_all_features():
    create_res = client.post(
        "/api/projects",
        json={
            "title": "Sync Test Website",
            "client_name": "Kiran Patel",
            "raw_request": "I need a modern website with 4 pages and deliver it next month.",
            "mask_pii": True,
            "auto_analyze": True,
        },
    )
    assert create_res.status_code == 200
    proj = create_res.json()
    pid = proj["id"]
    orig_brief_v = proj["latest_brief_version"]
    orig_scope_included = len([s for s in proj["scope_items"] if s["category"] == "included"])

    # 1. Timeline extension ("extend the deadline by 2 days")
    ext_res = client.post(
        f"/api/projects/{pid}/changes",
        json={"message_text": "I want to extend the deadline by 2 days so our team can review properly."},
    )
    assert ext_res.status_code == 200
    ext_sc = ext_res.json()["scope_changes"][0]
    assert any("Timeline extension (+2 days)" in d["item"] for d in ext_sc["detected_items"])
    assert ext_sc["severity"] == "Low"

    # Accept & Sync timeline extension
    acc_ext = client.patch(
        f"/api/changes/{ext_sc['id']}",
        json={"status": "Accepted", "decision_note": "Approved +2 days buffer"},
    )
    assert acc_ext.status_code == 200
    after_ext = acc_ext.json()
    tl_finding = [f for f in after_ext["findings"] if f["dimension"] == "Timeline and Deadlines"][0]
    assert tl_finding["source_type"] == "scope_change"
    assert tl_finding["classification"] == "Confirmed"
    assert after_ext["latest_brief_version"] == orig_brief_v + 1
    assert after_ext["latest_approval_status"] == "Pending"
    # Pure timeline change does NOT add new deliverables to Scope Included Work
    assert len([s for s in after_ext["scope_items"] if s["category"] == "included"]) == orig_scope_included

    # Version comparison shows the timeline diff
    cmp_res = client.get(f"/api/projects/{pid}/brief/compare?v1={orig_brief_v}&v2={orig_brief_v + 1}")
    assert cmp_res.status_code == 200
    assert cmp_res.json()["changed_sections"] >= 1

    # 2. Added work change synced into Requirements, Checklist, Scope, DepMap & Brief
    add_res = client.post(
        f"/api/projects/{pid}/changes",
        json={"message_text": "Can we also add a blog and multi-language support?"},
    )
    assert add_res.status_code == 200
    add_sc = [c for c in add_res.json()["scope_changes"] if c["id"] != ext_sc["id"]][0]
    acc_add = client.patch(f"/api/changes/{add_sc['id']}", json={"status": "Accepted"})
    assert acc_add.status_code == 200
    after_add = acc_add.json()

    assert any(f["title"] == "Blog / CMS" and f["source_type"] == "scope_change" for f in after_add["findings"])
    assert any(c["title"] == "Blog / CMS" and c["origin"] == "Scope change" for c in after_add["checklist_items"])
    assert any(s["title"] == "Blog / CMS" and s["category"] == "included" for s in after_add["scope_items"])
    assert after_add["latest_brief_version"] == orig_brief_v + 2

    # 3. Rejected added work goes into Scope -> Excluded Work
    rej_res = client.post(
        f"/api/projects/{pid}/changes",
        json={"message_text": "Please also add an AI chatbot for free."},
    )
    assert rej_res.status_code == 200
    rej_sc = [c for c in rej_res.json()["scope_changes"] if c["id"] not in (ext_sc["id"], add_sc["id"])][0]
    dec_rej = client.patch(f"/api/changes/{rej_sc['id']}", json={"status": "Rejected", "decision_note": "Out of MVP scope"})
    assert dec_rej.status_code == 200
    assert any(s["title"] == "AI chatbot / Automation" and s["category"] == "excluded" for s in dec_rej.json()["scope_items"])

    # Cleanup
    assert client.delete(f"/api/projects/{pid}").status_code == 200


def test_gemini_selection_without_key_reports_configuration_error():
    from app.analyzer import analyze_request
    import pytest

    with pytest.raises(RuntimeError, match="no API key is saved"):
        analyze_request("Build a mobile banking app", settings={"llm_provider": "gemini"})


def test_gemini_key_is_not_returned_and_blank_save_preserves_it():
    dummy_key = "test-only-not-a-real-gemini-key"
    saved = client.put(
        "/api/settings",
        json={"settings": {"llm_provider": "gemini", "gemini_api_key": dummy_key}},
    )
    assert saved.status_code == 200
    settings = client.get("/api/settings").json()
    assert settings.get("gemini_api_key") is None
    assert settings.get("gemini_api_key_set") == "true"

    client.put("/api/settings", json={"settings": {"gemini_api_key": "", "llm_provider": "builtin"}})
    settings_after_blank_save = client.get("/api/settings").json()
    assert settings_after_blank_save.get("gemini_api_key") is None
    assert settings_after_blank_save.get("gemini_api_key_set") == "true"
