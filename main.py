"""
Gauntlet Pipeline — entry point.

Usage:
    python main.py --pdf path/to/dataset.pdf --team my_team --out findings.json
"""
import argparse
import sys
from pathlib import Path

from pdf_loader import load_pages
from document_classifier import classify
from extractor import extract
from vendor_master import parse_vendor_master
from models import FinancialDocument
from validators import (
    check_arithmetic,
    check_billing_typo,
    check_duplicate_line_items,
    check_invalid_date,
    check_wrong_tax_rate,
    check_vendor_name_typo,
    check_gstin_state_mismatch,
    check_ifsc_mismatch,
    check_po_invoice_mismatch,
    check_double_payment,
    check_date_cascade,
)
from aggregation_engine import (
    check_quantity_accumulation,
    check_price_escalation,
    check_balance_drift,
    check_duplicate_expense,
    check_triple_expense_claim,
    check_employee_id_collision,
    check_fake_vendor,
    check_circular_reference,
)
from findings_writer import write_findings


VENDOR_MASTER_PAGES = {3, 4}   # 1-indexed
COVER_PAGES         = {1, 2}


def run(pdf_path: str, team_id: str, output_path: str) -> None:
    print(f"[main] Loading PDF: {pdf_path}")

    # ── Stage 1: load pages ───────────────────────────────────────────────────
    vendor_texts: list[str] = []
    docs: list[FinancialDocument] = []

    for page_num, text in load_pages(pdf_path):
        if page_num in COVER_PAGES:
            continue
        if page_num in VENDOR_MASTER_PAGES:
            vendor_texts.append(text)
            continue

        doc_type = classify(text)
        doc = FinancialDocument(page_number=page_num, doc_type=doc_type, raw_text=text)
        extract(doc)
        docs.append(doc)

    print(f"[main] Classified {len(docs)} document pages")

    # ── Stage 2: vendor master ────────────────────────────────────────────────
    vendors = parse_vendor_master(vendor_texts)
    print(f"[main] Loaded {len(vendors)} vendors from Vendor Master")

    # ── Stage 3: build lookup indexes ────────────────────────────────────────
    po_map: dict[str, FinancialDocument] = {
        d.document_id: d for d in docs
        if d.doc_type == "purchase_order" and d.document_id
    }

    # ── Stage 4: per-document validation ─────────────────────────────────────
    counter = [0]   # mutable counter shared across all checks
    findings = []

    for doc in docs:
        findings += check_arithmetic(doc, counter)
        findings += check_billing_typo(doc, counter)
        findings += check_duplicate_line_items(doc, counter)
        findings += check_invalid_date(doc, counter)
        findings += check_wrong_tax_rate(doc, counter)
        findings += check_vendor_name_typo(doc, vendors, counter)
        findings += check_gstin_state_mismatch(doc, counter)
        findings += check_ifsc_mismatch(doc, vendors, counter)

        if doc.doc_type == "invoice":
            findings += check_po_invoice_mismatch(doc, po_map, counter)
            findings += check_date_cascade(doc, po_map, counter)

    # ── Stage 5: cross-document checks ───────────────────────────────────────
    findings += check_double_payment(docs, counter)

    # ── Stage 6: aggregation checks ──────────────────────────────────────────
    findings += check_quantity_accumulation(docs, po_map, counter)
    findings += check_price_escalation(docs, po_map, counter)
    findings += check_balance_drift(docs, counter)
    findings += check_duplicate_expense(docs, counter)
    findings += check_triple_expense_claim(docs, counter)
    findings += check_employee_id_collision(docs, counter)
    findings += check_fake_vendor(docs, vendors, counter)
    findings += check_circular_reference(docs, counter)

    print(f"[main] Total findings: {len(findings)}")

    # ── Stage 7: write output ─────────────────────────────────────────────────
    write_findings(findings, team_id, output_path)


DEFAULT_PDF = Path(__file__).parent / "gauntlet.pdf"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gauntlet Financial Audit Pipeline")
    parser.add_argument("--pdf",  default=str(DEFAULT_PDF), help="Path to the PDF (default: gauntlet.pdf in this folder)")
    parser.add_argument("--team", default="team_name", help="Your team ID")
    parser.add_argument("--out",  default="findings.json", help="Output JSON path")
    args = parser.parse_args()

    if not Path(args.pdf).exists():
        print(f"[error] PDF not found: {args.pdf}", file=sys.stderr)
        sys.exit(1)

    run(args.pdf, args.team, args.out)
