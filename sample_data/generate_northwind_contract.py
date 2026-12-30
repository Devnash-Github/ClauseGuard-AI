"""Builds the synthetic Northwind demonstration contract (DOCX, then PDF).

Run from the project root:
    backend/.venv/Scripts/python sample_data/generate_northwind_contract.py

The PDF is converted from the DOCX by LibreOffice: a local `soffice` when available,
otherwise the LibreOffice inside the gotenberg/gotenberg:8 Docker image.
"""
import shutil
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

HERE = Path(__file__).resolve().parent
DOCX = HERE / "northwind_vendor_contract.docx"
NOTICE = "SYNTHETIC DEMONSTRATION CONTRACT"

SECTIONS = [
    ("Term and Termination", [
        "This Agreement commences on the Effective Date and continues for an initial term of twelve (12) months, unless terminated earlier in accordance with this Section.",
        "Upon expiry of the initial term, this Agreement shall automatically renew for successive twelve (12) month terms unless either party gives written notice of non-renewal at least ten (10) days before the end of the then-current term.",
        "Either party may terminate this Agreement for convenience upon seven (7) days' prior written notice to the other party.",
        "Either party may terminate this Agreement for material breach if the other party fails to cure the breach within thirty (30) days after receiving written notice describing it.",
    ]),
    ("Fees and Payment", [
        "Customer shall pay the fees set out in the applicable Order Form. Fees are stated exclusive of applicable taxes.",
        "Vendor shall invoice Customer monthly in arrears. Customer shall pay each invoice within fifteen (15) days of receipt (Net 15).",
        "Undisputed amounts that remain unpaid after the due date shall accrue interest at one percent (1%) per month or the maximum rate permitted by law, whichever is lower.",
    ]),
    ("Limitation of Liability", [
        "Except for liability that cannot be limited by law, each party's total aggregate liability arising out of or relating to this Agreement shall not exceed the total fees paid by Customer to Vendor in the three (3) months immediately preceding the event giving rise to the claim.",
        "In no event shall either party be liable for any indirect, incidental, special, punitive or consequential damages, including lost profits or lost revenue, even if advised of the possibility of such damages.",
    ]),
    ("Indemnification", [
        "Customer shall indemnify, defend and hold harmless Vendor and its officers, employees and agents from and against any third-party claims, damages, losses and expenses, including reasonable legal fees, arising out of or relating to Customer's use of the Services.",
        "Vendor shall have no obligation to indemnify Customer under this Agreement.",
    ]),
    ("Data Ownership", [
        "All data submitted to, processed by or generated through the Services, including data supplied by Customer and its end customers, shall be the exclusive property of Vendor.",
        "Vendor may use such data for any business purpose during and after the term of this Agreement.",
        "Vendor shall maintain reasonable administrative and technical safeguards for data held within the Services.",
    ]),
    ("Governing Law", [
        "This Agreement shall be governed by and construed in accordance with the laws of the jurisdiction in which Vendor's headquarters are located, without regard to conflict of laws principles.",
        "The parties submit to the exclusive jurisdiction of the courts located in Vendor's home jurisdiction for any dispute arising out of this Agreement.",
    ]),
    ("Confidentiality", [
        "Each party shall protect the other party's Confidential Information using at least the same degree of care it uses to protect its own confidential information, and in no event less than reasonable care.",
        "The receiving party may use Confidential Information only to perform its obligations or exercise its rights under this Agreement, and may disclose it only to personnel and advisers who need to know it and are bound by equivalent duties.",
        "These obligations survive for three (3) years after termination and do not apply to information that is public, independently developed or lawfully received from a third party.",
    ]),
    ("General", [
        "This Agreement, together with its Order Forms, is the entire agreement between the parties and supersedes all prior discussions on its subject matter.",
        "Neither party may assign this Agreement without the prior written consent of the other party, which shall not be unreasonably withheld.",
        "Any amendment or waiver must be in writing and signed by authorized representatives of both parties. If any provision is held unenforceable, the remaining provisions continue in effect.",
        "Notices must be in writing and delivered to the addresses set out in the applicable Order Form.",
    ]),
]


def build_docx() -> None:
    doc = Document()
    doc.styles["Normal"].font.name = "Liberation Serif"
    doc.styles["Normal"].font.size = Pt(11)
    doc.core_properties.title = "Vendor Services Agreement (synthetic demonstration contract)"
    doc.core_properties.author = "ClauseGuard AI demo data"

    page = doc.sections[0]
    page.header.paragraphs[0].text = f"{NOTICE} - NOT A REAL AGREEMENT"
    page.footer.paragraphs[0].text = "Northwind Vendor Solutions - Vendor Services Agreement - demo data for ClauseGuard AI"
    for p in (page.header.paragraphs[0], page.footer.paragraphs[0]):
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.runs[0].font.size = Pt(8)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("VENDOR SERVICES AGREEMENT")
    run.bold, run.font.size = True, Pt(16)

    note = doc.add_paragraph()
    run = note.add_run(
        f"{NOTICE}. This document was written to test ClauseGuard AI. It is not an executed "
        "agreement and is not the original assignment attachment. Its terms include deliberate "
        "deviations from a sample playbook."
    )
    run.italic, run.font.color.rgb = True, RGBColor(0xA0, 0x20, 0x20)

    doc.add_paragraph(
        'This Vendor Services Agreement (the "Agreement") is entered into as of the date of last '
        'signature below (the "Effective Date") between Northwind Vendor Solutions ("Vendor") and '
        'Zycus ("Customer").'
    )
    doc.add_paragraph(
        "Vendor provides supplier onboarding and support services (the \"Services\") described in one or "
        "more order forms signed by the parties (each an \"Order Form\"). The parties agree as follows:"
    )

    for number, (heading, paragraphs) in enumerate(SECTIONS, start=1):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(12)
        h.paragraph_format.keep_with_next = True
        r = h.add_run(f"{number}. {heading}")
        r.bold, r.font.size = True, Pt(12)
        for sub, text in enumerate(paragraphs, start=1):
            doc.add_paragraph(f"{number}.{sub} {text}")

    doc.add_paragraph(
        "IN WITNESS WHEREOF, the parties have caused this Agreement to be signed by their authorized representatives."
    ).paragraph_format.space_before = Pt(18)
    table = doc.add_table(rows=1, cols=2)
    for cell, party in zip(table.rows[0].cells, ("Northwind Vendor Solutions (Vendor)", "Zycus (Customer)")):
        cell.text = f"{party}\n\nSignature: [unsigned demo]\nName:\nTitle:\nDate:"
    doc.save(DOCX)


def convert_to_pdf() -> None:
    args = ["--headless", "--convert-to", "pdf", "--outdir"]
    if soffice := shutil.which("soffice"):
        cmd = [soffice, *args, str(HERE), str(DOCX)]
    else:
        cmd = ["docker", "run", "--rm", "-v", f"{HERE}:/work", "--entrypoint", "soffice",
               "gotenberg/gotenberg:8", *args, "/work", f"/work/{DOCX.name}"]
    subprocess.run(cmd, check=True, timeout=180)


if __name__ == "__main__":
    build_docx()
    convert_to_pdf()
    print("Wrote", DOCX.name, "and", DOCX.with_suffix(".pdf").name)
