import io

import pytest
from docx import Document
from sqlalchemy import select

from app.core.config import PROJECT_DIR, get_settings
from app.database.models import Contract, PlaybookEmbedding
from app.database.session import SessionLocal
from app.services.llm import LLMError

pytestmark = pytest.mark.integration

PDF = (PROJECT_DIR / "sample_data" / "northwind_vendor_contract.pdf").read_bytes()


def upload(client, data=PDF, name="contract.pdf", mime="application/pdf"):
    return client.post("/api/contracts/upload", files={"file": (name, data, mime)})


def analyse(client):
    """TestClient runs background tasks before returning."""
    contract_id = upload(client).json()["id"]
    assert client.post(f"/api/contracts/{contract_id}/analyse").status_code == 202
    return client.get(f"/api/contracts/{contract_id}").json()


def findings(client, contract_id):
    items = client.get(f"/api/contracts/{contract_id}/findings").json()
    return {f"{f['clause']['clause_ref']}-{f['rule']['rule_id'] if f['rule'] else 'OBS'}": f for f in items}


def test_playbook_is_embedded(client):
    with SessionLocal() as db:
        rows = db.scalars(select(PlaybookEmbedding)).all()
    assert len(rows) == 7 and all(len(r.embedding) == 384 for r in rows)
    assert len(client.get("/api/playbook").json()) == 7


@pytest.mark.parametrize(
    ("data", "name", "mime", "code"),
    [
        (PDF, "contract.txt", "text/plain", 415),
        (PDF, "contract.pdf", "text/plain", 415),
        (b"%PDF-broken", "contract.pdf", "application/pdf", 422),
        (b"", "contract.pdf", "application/pdf", 422),
        (b"%PDF-" + b"0" * (10 * 1024 * 1024), "contract.pdf", "application/pdf", 413),
    ],
)
def test_upload_validation(client, data, name, mime, code):
    response = upload(client, data, name, mime)
    assert response.status_code == code and response.json()["detail"]
    assert client.get("/api/contracts").json() == []


def test_full_workflow(client, fake_llm):
    contract = analyse(client)
    assert contract["status"] == "analysed", contract["error"]
    assert contract["summary"] == {
        "clauses": 8, "violations": 5, "review_required": 1, "compliant": 1, "observations": 1,
        "pending_reviews": 6, "decided": 0}
    assert contract["warnings"] == []

    result = findings(client, contract["id"])
    violations = {k for k, f in result.items() if f["status"] == "non_compliant"}
    assert violations == {"C1-R2", "C1-R3", "C2-R6", "C4-R5", "C5-R4"}
    assert result["C3-R1"]["status"] == "compliant"
    assert "consequential" in result["C3-OBS"]["evidence"]
    assert result["C3-OBS"]["review_status"] == "not_required"
    assert result["C6-R7"]["status"] == "indeterminate" and result["C6-R7"]["redline"] is None
    for key in violations:
        f = result[key]
        assert f["review_status"] == "pending_approval"
        assert f["evidence"] in f["clause"]["text"]
        assert f["redline"]["validations"][-1]["status"] == "passed"
    assert result["C2-R6"]["risk"]["route"] == "redline_mandatory_review"
    assert len(client.get(f"/api/contracts/{contract['id']}/redlines").json()) == 5


def test_failed_validation_retries_once_then_goes_to_a_human(client, fake_llm):
    fake_llm.reject = lambda item: item["id"] == "C1-R2"
    contract = analyse(client)
    f = findings(client, contract["id"])["C1-R2"]
    assert fake_llm.calls.count("DraftOutput") == 2
    assert [v["status"] for v in f["redline"]["validations"]] == ["failed", "failed"]
    assert f["redline"]["retry_count"] == 1
    assert f["review_status"] == "needs_human_review"

    url = f"/api/redlines/{f['redline']['id']}/decision"
    assert client.patch(url, json={"decision": "accept"}).status_code == 422  # needs a reason
    assert client.patch(url, json={"decision": "accept", "reason": "Checked."}).status_code == 200


def test_rule_check_fails_a_redline_the_llm_approves(client, fake_llm):
    fake_llm.redlines["R6"] = "Customer shall pay each invoice within twenty (20) days of receipt."
    f = findings(client, analyse(client)["id"])["C2-R6"]
    checks = f["redline"]["validations"][-1]["checks"]
    assert checks["satisfies_rule"] and not checks["rule_check"] and not checks["no_new_numbers"]
    assert f["review_status"] == "needs_human_review"


def test_repeated_subclause_number_is_removed(client, fake_llm):
    fake_llm.redlines["R5"] = f"4.1 {fake_llm.redlines['R5']}"
    f = findings(client, analyse(client)["id"])["C4-R5"]
    assert f["redline"]["proposed_text"].startswith("Each party shall indemnify")


def test_llm_failure_during_analysis_is_reported(client, fake_llm):
    fake_llm.fail["ComplianceOutput"] = LLMError("The Groq rate limit was reached. Wait and try again.")
    contract = analyse(client)
    assert contract["status"] == "failed" and "rate limit" in contract["error"]
    assert client.get(f"/api/contracts/{contract['id']}/findings").status_code == 409

    fake_llm.fail.clear()
    client.post(f"/api/contracts/{contract['id']}/analyse")
    assert client.get(f"/api/contracts/{contract['id']}").json()["status"] == "analysed"


def test_redline_and_validation_failures_keep_the_findings(client, fake_llm):
    fake_llm.fail["DraftOutput"] = LLMError("down")
    contract = analyse(client)
    f = findings(client, contract["id"])["C1-R2"]
    assert f["redline"] is None and f["review_status"] == "needs_human_review"
    assert any("Redline generation failed" in w for w in contract["warnings"])

    fake_llm.fail = {"ReviewOutput": LLMError("down")}
    f = findings(client, analyse(client)["id"])["C1-R2"]
    assert f["redline"]["validations"][-1]["status"] == "inconclusive"
    assert f["review_status"] == "needs_human_review"


def test_missing_api_key(client, monkeypatch):
    contract_id = upload(client).json()["id"]
    monkeypatch.setattr(get_settings(), "groq_api_key", None)
    response = client.post(f"/api/contracts/{contract_id}/analyse")
    assert response.status_code == 503 and "GROQ_API_KEY" in response.json()["detail"]
    assert client.get(f"/api/contracts/{contract_id}").json()["status"] == "uploaded"


def test_only_one_run_at_a_time(client):
    contract_id = upload(client).json()["id"]
    with SessionLocal.begin() as db:
        db.get(Contract, contract_id).status = "analysing"
    assert client.post(f"/api/contracts/{contract_id}/analyse").status_code == 409


def test_decisions_history_and_export(client, fake_llm):
    contract_id = analyse(client)["id"]
    result = findings(client, contract_id)

    def decide(key, **body):
        f = result[key]
        url = f"/api/redlines/{f['redline']['id']}" if f["redline"] else f"/api/findings/{f['id']}"
        return client.patch(f"{url}/decision", json=body)

    edited = "Customer shall pay each invoice within forty-five (45) days of receipt (Net 45)."
    assert decide("C1-R2", decision="accept", reviewer="Asha").json()["review_status"] == "accepted"
    assert decide("C1-R3", decision="reject", reason="Keep as is").json()["review_status"] == "rejected"
    assert decide("C5-R4", decision="escalate").json()["review_status"] == "escalated"
    assert decide("C2-R6", decision="modify").status_code == 422
    assert decide("C6-R7", decision="modify", modified_text="x").status_code == 422
    assert decide("C6-R7", decision="accept").status_code == 422
    assert decide("C6-R7", decision="escalate", reason="Unknown HQ").json()["review_status"] == "escalated"
    assert decide("C3-R1", decision="escalate").status_code == 422

    modified = decide("C2-R6", decision="modify", modified_text=edited).json()
    assert modified["redline"]["reviewer_text"] == edited
    assert modified["redline"]["proposed_text"] == fake_llm.redlines["R6"]  # AI text is preserved
    assert modified["redline"]["validations"][-1]["source"] == "reviewer"
    assert modified["redline"]["validations"][-1]["status"] == "passed"  # 45 is the reviewer's choice

    # Changing a decision adds to the history.
    assert len(decide("C1-R3", decision="escalate").json()["decisions"]) == 2
    history = client.get("/api/review-history").json()
    assert len(history) == 6 and history[0]["decision"] == "escalate"
    assert client.post(f"/api/contracts/{contract_id}/analyse").status_code == 409

    response = client.get(f"/api/contracts/{contract_id}/export")
    assert response.status_code == 200
    doc = Document(io.BytesIO(response.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "DRAFT: 1 item(s) still need a decision" in text
    revised = [doc.paragraphs[i + 1].text for i, p in enumerate(doc.paragraphs)
               if p.text == "Clause with approved changes"]
    assert len(revised) == 2  # C1 accepted, C2 modified
    assert "thirty (30) days' prior written notice" in revised[0] and "ten (10) days" in revised[0]
    assert edited in revised[1]
    assert len(doc.tables[0].rows) == 7


def test_dashboard_counts(client, fake_llm):
    assert client.get("/api/dashboard").json()["total_contracts"] == 0
    analyse(client)
    data = client.get("/api/dashboard").json()
    assert (data["total_contracts"], data["analysed_contracts"], data["pending_reviews"],
            data["high_risk_findings"]) == (1, 1, 6, 2)


def test_unknown_ids(client):
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/contracts/{missing}").status_code == 404
    assert client.patch(f"/api/redlines/{missing}/decision", json={"decision": "accept"}).status_code == 404
    assert client.get("/api/contracts/not-a-uuid").status_code == 422
