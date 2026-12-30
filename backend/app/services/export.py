"""Builds the downloadable review document."""
import io

from docx import Document
from docx.shared import Pt, RGBColor

from app.database.models import ComplianceFinding, Contract

DISCLAIMER = (
    "This document was prepared with AI assistance. Proposed wording is a negotiation suggestion and "
    "is not legal advice. Qualified legal counsel must review it before use."
)
STATUS_LABELS = {
    "compliant": "Compliant",
    "non_compliant": "Non-compliant",
    "indeterminate": "Review required",
    "not_applicable": "Not applicable",
}
REVIEW_LABELS = {
    "not_required": "No decision needed",
    "pending_approval": "Pending approval (not applied)",
    "needs_human_review": "Needs human review (not applied)",
    "accepted": "Accepted",
    "rejected": "Rejected (original wording kept)",
    "modified": "Modified by reviewer",
    "escalated": "Escalated to legal (not applied)",
}
RED, GREEN = RGBColor(0xB9, 0x1C, 0x1C), RGBColor(0x15, 0x80, 0x3D)


def approved_text(finding: ComplianceFinding) -> str | None:
    """Replacement wording that a person approved, or None."""
    if not finding.redline:
        return None
    if finding.review_status == "accepted":
        return finding.redline.proposed_text
    if finding.review_status == "modified":
        return finding.redline.reviewer_text
    return None


def apply_approved(clause_text: str, findings: list[ComplianceFinding]) -> tuple[str, list[str]]:
    """Applies approved changes. Returns the text and the rules whose change did not fit."""
    changes, conflicts = [], []
    for finding in findings:
        text = approved_text(finding)
        if text is None:
            continue
        start = clause_text.find(finding.redline.original_text)
        end = start + len(finding.redline.original_text)
        if start < 0 or any(start < e and end > s for s, e, _ in changes):
            conflicts.append(finding.rule_id)
        else:
            changes.append((start, end, text))
    # Work backwards so that earlier offsets stay valid.
    for start, end, text in sorted(changes, reverse=True):
        clause_text = clause_text[:start] + text + clause_text[end:]
    return clause_text, conflicts


def build_review_document(contract: Contract) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)

    def field(label: str, value: str, color: RGBColor | None = None, strike: bool = False) -> None:
        paragraph = doc.add_paragraph()
        paragraph.add_run(f"{label}: ").bold = True
        run = paragraph.add_run(value)
        run.font.strike = strike
        if color:
            run.font.color.rgb = color

    playbook = [f for f in contract.findings if f.kind == "playbook"]
    relevant = [f for f in contract.findings if f.kind == "observation" or f.status != "not_applicable"]
    pending = [f for f in relevant if f.review_status in ("pending_approval", "needs_human_review")]

    doc.add_heading("Contract Review Report", 0)
    doc.add_paragraph().add_run(DISCLAIMER).italic = True
    field("Contract", contract.filename)
    field("Contract ID", str(contract.id))
    field("Uploaded", f"{contract.created_at:%d %b %Y %H:%M %Z}")
    field("Analysed", f"{contract.analysed_at:%d %b %Y %H:%M %Z}")
    if pending:
        field("Status", f"DRAFT: {len(pending)} item(s) still need a decision", RED)
    else:
        field("Status", "All items have a recorded decision")

    doc.add_heading("Summary", 1)
    field("Clauses reviewed", str(len(contract.clauses)))
    for status, label in STATUS_LABELS.items():
        if status != "not_applicable":
            field(label, str(sum(f.status == status for f in playbook)))
    for warning in contract.warnings:
        doc.add_paragraph(warning, style="List Bullet")

    for clause in contract.clauses:
        findings = [f for f in relevant if f.clause_id == clause.id]
        doc.add_heading(f"{clause.clause_ref}. {clause.heading}", 1)
        if clause.page_start:
            pages = f"{clause.page_start}" if clause.page_start == clause.page_end else f"{clause.page_start}-{clause.page_end}"
            field("Page", pages)
        doc.add_heading("Original clause", 2)
        doc.add_paragraph(clause.text)
        if not findings:
            doc.add_paragraph("No findings under the playbook.")
        for finding in findings:
            _add_finding(doc, field, finding)
        revised, conflicts = apply_approved(clause.text, findings)
        if revised != clause.text:
            doc.add_heading("Clause with approved changes", 2)
            doc.add_paragraph(revised)
        if conflicts:
            field("Manual edit needed", f"Approved changes overlap for {', '.join(conflicts)}.", RED)

    decisions = sorted(
        ((d, f) for f in contract.findings for d in f.decisions), key=lambda pair: pair[0].created_at
    )
    doc.add_heading("Decision history", 1)
    if not decisions:
        doc.add_paragraph("No decisions have been recorded.")
    else:
        table = doc.add_table(rows=1, cols=5, style="Light Grid Accent 1")
        for cell, title in zip(table.rows[0].cells, ("Time", "Clause / rule", "Decision", "Reviewer", "Reason")):
            cell.text = title
        for d, f in decisions:
            values = (f"{d.created_at:%d %b %Y %H:%M %Z}", f"{f.clause.clause_ref} / {f.rule_id or '-'}",
                      d.decision.capitalize(), d.reviewer, d.reason or "-")
            for cell, value in zip(table.add_row().cells, values):
                cell.text = value

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _add_finding(doc, field, finding: ComplianceFinding) -> None:
    if finding.kind == "observation":
        doc.add_heading("Observation outside the playbook", 2)
        field("Note", finding.explanation)
        field("Text", finding.evidence)
        return
    doc.add_heading(f"{finding.rule_id} {finding.rule.rule_name}: {STATUS_LABELS[finding.status]}", 2)
    field("Playbook rule", finding.rule.description)
    field("Finding", finding.explanation)
    if finding.missing_information:
        field("Missing information", finding.missing_information)
    if finding.status in ("non_compliant", "indeterminate"):
        field("Risk", f"{finding.risk.severity.capitalize()} severity, {finding.risk.confidence_level} "
                      f"confidence (heuristic score {finding.risk.confidence_score:.2f})")
    if finding.review_status != "not_required":
        field("Review", "Clause accepted as written"
              if finding.review_status == "accepted" and not finding.redline
              else REVIEW_LABELS[finding.review_status])
    if redline := finding.redline:
        final = approved_text(finding)
        field("Original text", redline.original_text, RED, strike=final is not None)
        field("AI proposal", redline.proposed_text, GREEN if finding.review_status == "accepted" else None)
        if redline.reviewer_text:
            field("Reviewer wording", redline.reviewer_text, GREEN)
        if redline.validations:
            latest = redline.validations[-1]
            field("Validation", f"{latest.status.capitalize()}. {latest.feedback}")
        for note in redline.legal_notes:
            doc.add_paragraph(f"Legal note: {note}", style="List Bullet")
