import pytest

from app.agents import compliance, risk
from app.agents.compliance import Assessment
from app.database.playbook import PLAYBOOK_RULES
from app.schemas.workflow import Clause, RetrievedRule
from app.services.rule_evaluator import evaluate, numbers_in

RULES = {r["rule_id"]: r for r in PLAYBOOK_RULES}

CASES = [
    ("R1", "Vendor's aggregate liability shall not exceed the fees paid in the three (3) months before the claim.", "compliant"),
    ("R1", "Liability is capped at fees paid in the preceding twelve (12) months.", "compliant"),
    ("R1", "Liability shall not exceed fees paid in the prior two (2) years.", "non_compliant"),
    ("R1", "Liability shall not exceed USD 50,000.", None),
    ("R2", "Either party may terminate for convenience upon seven (7) days' prior written notice.", "non_compliant"),
    ("R2", "Either party may terminate for convenience upon at least thirty (30) days' prior written notice.", "compliant"),
    ("R2", "Either party may terminate for convenience on two weeks' notice.", "non_compliant"),
    ("R2", "A party may terminate for material breach not cured within ten (10) days after notice.", None),
    ("R3", "It renews for successive twelve (12) month terms unless either party gives notice at least ten (10) days before the end of the term.", "non_compliant"),
    ("R3", "It renews yearly unless a party gives sixty (60) days' notice.", "compliant"),
    ("R3", "It renews yearly unless a party gives sixty (60) days' notice. Customer shall pay a cancellation fee if it cancels.", "non_compliant"),
    ("R4", "All customer data shall be the exclusive property of Vendor.", "non_compliant"),
    ("R4", "All customer data shall remain the property of Zycus or the applicable customer.", "compliant"),
    ("R4", "Vendor owns the software and documentation.", None),
    ("R5", "Customer shall indemnify Vendor. Vendor shall have no obligation to indemnify Customer.", "non_compliant"),
    ("R5", "Each party shall indemnify the other.", "compliant"),
    ("R5", "Customer shall indemnify Vendor. Vendor shall indemnify Customer.", "compliant"),
    ("R6", "Customer shall pay invoices within fifteen (15) days of receipt (Net 15).", "non_compliant"),
    ("R6", "Payment terms are Net 45.", "compliant"),
    ("R6", "Invoices are payable upon receipt.", "non_compliant"),
    ("R6", "Pay within 15 days of receipt. Payment is due within 45 days of the invoice.", "indeterminate"),
    ("R7", "This Agreement is governed by the laws of the jurisdiction of Vendor's headquarters.", "indeterminate"),
    ("R7", "This Agreement is governed by the laws of Freedonia.", "indeterminate"),
]


@pytest.mark.parametrize(("rule_id", "text", "expected"), CASES)
def test_deterministic_checks(rule_id, text, expected):
    result = evaluate(RULES[rule_id]["condition"], text)
    assert (result.status if result else None) == expected


def test_approved_jurisdiction_list_is_honoured():
    condition = {"type": "approved_jurisdiction", "approved": ["Freedonia"]}
    assert evaluate(condition, "Governed by the laws of Freedonia.").status == "compliant"


def test_number_words():
    assert numbers_in("thirty (30) days and forty-five days") == {"30", "45"}


def merge(rule_id, text, status=None, quotes=()):
    rule = RetrievedRule(**RULES[rule_id], structured=True, semantic=True, similarity=0.6)
    clause = Clause(clause_ref="C1", number="1", heading="Test", text=text)
    judged = status and Assessment(clause_id="C1", rule_id=rule_id, status=status, explanation="AI view.",
                                   evidence_quotes=list(quotes), missing_information=None)
    return compliance.merge(clause, rule, evaluate(rule.condition, text), judged)


def test_llm_cannot_overrule_a_numeric_check():
    text = "Liability shall not exceed fees paid in the preceding three (3) months."
    finding = merge("R1", text, "non_compliant", [text])
    assert finding.status == "compliant"


def test_disagreement_on_a_non_numeric_rule_goes_to_a_human():
    text = "All data is the property of Vendor."
    finding = merge("R4", text, "compliant", [text])
    assert finding.status == "indeterminate"
    assert risk.run([finding], 1.0)[0].route == "human_review"


def test_invented_evidence_cannot_support_a_violation():
    finding = merge("R1", "Liability is governed by Schedule 2.", "non_compliant", ["Liability is unlimited."])
    assert finding.status == "indeterminate" and finding.evidence is None
    assert risk.run([finding], 1.0)[0].route == "human_review"


def test_violation_seen_only_by_the_llm_needs_mandatory_review():
    text = "Liability shall not exceed USD 1."
    assessed = risk.run([merge("R1", text, "non_compliant", [text])], 1.0)[0]
    assert (assessed.confidence_level, assessed.route) == ("medium", "redline_mandatory_review")


def test_low_confidence_gets_no_redline():
    text = "Liability shall not exceed USD 1."
    assessed = risk.run([merge("R1", text, "non_compliant", [text])], 0.0)[0]
    assessed_low = risk.run([merge("R1", text, "non_compliant", [text]).model_copy(update={"rule_match": 0.0})], 0.0)[0]
    assert assessed.route != "redline"
    assert (assessed_low.confidence_level, assessed_low.route) == ("low", "human_review")


@pytest.mark.parametrize(("value", "expected"), [(0.85, "high"), (0.849, "medium"), (0.6, "medium"), (0.599, "low")])
def test_confidence_thresholds(value, expected):
    assert risk.level(value) == expected
