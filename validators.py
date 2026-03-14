"""
Validation Engine — single-document and cross-document rule checks.
Each check returns a list of Finding objects (empty = no issues).
"""
import re
from datetime import datetime
from models import FinancialDocument, Finding, VendorRecord
from vendor_master import lookup_vendor, gstin_state_matches

TOLERANCE = 0.02  # 2% rounding tolerance for arithmetic checks

# Valid GST rates in India
VALID_GST_RATES = {0, 0.1, 0.25, 3, 5, 12, 18, 28}


def _fid(counter: list) -> str:
    counter[0] += 1
    return f"F-{counter[0]:03d}"


# ── arithmetic ────────────────────────────────────────────────────────────────

def check_arithmetic(doc: FinancialDocument, counter: list) -> list[Finding]:
    findings = []

    # Line item: qty × rate ≠ amount
    for item in doc.line_items:
        if item.qty and item.rate and item.amount:
            expected = round(item.qty * item.rate, 2)
            if abs(expected - item.amount) > TOLERANCE * item.amount:
                findings.append(Finding(
                    finding_id=_fid(counter),
                    category="arithmetic_error",
                    pages=[doc.page_number],
                    document_refs=[doc.document_id or ""],
                    description=f"Line item '{item.description}': qty×rate={expected} ≠ amount={item.amount}",
                    reported_value=str(item.amount),
                    correct_value=str(expected),
                ))

    # subtotal + tax ≠ grand_total
    if doc.subtotal and doc.tax and doc.grand_total:
        expected_total = round(doc.subtotal + doc.tax, 2)
        if abs(expected_total - doc.grand_total) > TOLERANCE * doc.grand_total:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="arithmetic_error",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=f"subtotal+tax={expected_total} ≠ grand_total={doc.grand_total}",
                reported_value=str(doc.grand_total),
                correct_value=str(expected_total),
            ))

    return findings


# ── billing typo ──────────────────────────────────────────────────────────────

def check_billing_typo(doc: FinancialDocument, counter: list) -> list[Finding]:
    """Detect obvious numeric typos in amounts (e.g. 1800 vs 18000)."""
    findings = []
    if doc.subtotal and doc.grand_total:
        ratio = doc.grand_total / doc.subtotal if doc.subtotal else 0
        # grand_total should be >= subtotal; if it's 10x off, likely a typo
        if ratio > 10 or (doc.subtotal > 0 and doc.grand_total < doc.subtotal * 0.5):
            findings.append(Finding(
                finding_id=_fid(counter),
                category="billing_typo",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=f"Suspicious ratio between subtotal={doc.subtotal} and grand_total={doc.grand_total}",
                reported_value=str(doc.grand_total),
                correct_value="",
            ))
    return findings


# ── duplicate line items ──────────────────────────────────────────────────────

def check_duplicate_line_items(doc: FinancialDocument, counter: list) -> list[Finding]:
    findings = []
    seen = {}
    for item in doc.line_items:
        key = (item.description.lower(), item.qty, item.rate)
        if key in seen:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="duplicate_line_item",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=f"Duplicate line item: '{item.description}'",
                reported_value=str(item.amount),
                correct_value="",
            ))
        seen[key] = True
    return findings


# ── invalid date ──────────────────────────────────────────────────────────────

_DATE_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y"]

def _parse_date(s: str) -> datetime | None:
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s.strip(), fmt)
        except ValueError:
            continue
    return None


def check_invalid_date(doc: FinancialDocument, counter: list) -> list[Finding]:
    findings = []
    if doc.invoice_date:
        parsed = _parse_date(doc.invoice_date)
        if parsed is None:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="invalid_date",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=f"Unparseable date: '{doc.invoice_date}'",
                reported_value=doc.invoice_date,
                correct_value="",
            ))
        elif parsed.year < 2000 or parsed > datetime.now():
            findings.append(Finding(
                finding_id=_fid(counter),
                category="invalid_date",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=f"Date out of plausible range: '{doc.invoice_date}'",
                reported_value=doc.invoice_date,
                correct_value="",
            ))
    return findings


# ── wrong tax rate ────────────────────────────────────────────────────────────

def check_wrong_tax_rate(doc: FinancialDocument, counter: list) -> list[Finding]:
    findings = []
    if doc.subtotal and doc.tax and doc.subtotal > 0:
        rate = round((doc.tax / doc.subtotal) * 100, 1)
        if rate not in VALID_GST_RATES:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="wrong_tax_rate",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=f"Tax rate {rate}% is not a valid GST slab",
                reported_value=f"{rate}%",
                correct_value=str(sorted(VALID_GST_RATES)),
            ))
    return findings


# ── vendor name typo ──────────────────────────────────────────────────────────

def check_vendor_name_typo(doc: FinancialDocument, vendors: dict, counter: list) -> list[Finding]:
    findings = []
    if not doc.vendor_name:
        return findings
    record = lookup_vendor(vendors, doc.vendor_name)
    if record is None:
        findings.append(Finding(
            finding_id=_fid(counter),
            category="vendor_name_typo",
            pages=[doc.page_number],
            document_refs=[doc.document_id or ""],
            description=f"Vendor '{doc.vendor_name}' not found in Vendor Master",
            reported_value=doc.vendor_name,
            correct_value="",
        ))
    return findings


# ── GSTIN / state mismatch ────────────────────────────────────────────────────

def check_gstin_state_mismatch(doc: FinancialDocument, counter: list) -> list[Finding]:
    findings = []
    if doc.gstin and doc.state:
        if not gstin_state_matches(doc.gstin, doc.state):
            findings.append(Finding(
                finding_id=_fid(counter),
                category="gstin_state_mismatch",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=f"GSTIN {doc.gstin} state code does not match declared state '{doc.state}'",
                reported_value=doc.gstin[:2],
                correct_value=doc.state,
            ))
    return findings


# ── IFSC mismatch ─────────────────────────────────────────────────────────────

def check_ifsc_mismatch(doc: FinancialDocument, vendors: dict, counter: list) -> list[Finding]:
    findings = []
    if not (doc.vendor_name and doc.bank_ifsc):
        return findings
    record = lookup_vendor(vendors, doc.vendor_name)
    if record and record.ifsc != doc.bank_ifsc:
        findings.append(Finding(
            finding_id=_fid(counter),
            category="ifsc_mismatch",
            pages=[doc.page_number],
            document_refs=[doc.document_id or ""],
            description=f"IFSC on document ({doc.bank_ifsc}) ≠ Vendor Master ({record.ifsc})",
            reported_value=doc.bank_ifsc,
            correct_value=record.ifsc,
        ))
    return findings


# ── PO / invoice mismatch ─────────────────────────────────────────────────────

def check_po_invoice_mismatch(
    invoice: FinancialDocument,
    po_map: dict[str, FinancialDocument],
    counter: list,
) -> list[Finding]:
    findings = []
    if not invoice.po_reference:
        return findings
    po = po_map.get(invoice.po_reference)
    if po is None:
        findings.append(Finding(
            finding_id=_fid(counter),
            category="phantom_po_reference",
            pages=[invoice.page_number],
            document_refs=[invoice.document_id or ""],
            description=f"Invoice references PO '{invoice.po_reference}' which does not exist",
            reported_value=invoice.po_reference,
            correct_value="",
        ))
        return findings

    if invoice.grand_total and po.grand_total:
        if abs(invoice.grand_total - po.grand_total) > TOLERANCE * po.grand_total:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="po_invoice_mismatch",
                pages=[invoice.page_number, po.page_number],
                document_refs=[invoice.document_id or "", po.document_id or ""],
                description=f"Invoice total {invoice.grand_total} ≠ PO total {po.grand_total}",
                reported_value=str(invoice.grand_total),
                correct_value=str(po.grand_total),
            ))
    return findings


# ── double payment ────────────────────────────────────────────────────────────

def check_double_payment(
    docs: list[FinancialDocument],
    counter: list,
) -> list[Finding]:
    """Flag invoices with the same document_id appearing more than once."""
    findings = []
    seen: dict[str, list[FinancialDocument]] = {}
    for doc in docs:
        if doc.doc_type == "invoice" and doc.document_id:
            seen.setdefault(doc.document_id, []).append(doc)
    for doc_id, group in seen.items():
        if len(group) > 1:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="double_payment",
                pages=[d.page_number for d in group],
                document_refs=[doc_id],
                description=f"Invoice {doc_id} appears {len(group)} times",
                reported_value=str(len(group)),
                correct_value="1",
            ))
    return findings


# ── date cascade ──────────────────────────────────────────────────────────────

def check_date_cascade(
    invoice: FinancialDocument,
    po_map: dict[str, FinancialDocument],
    counter: list,
) -> list[Finding]:
    """Invoice date must not be before its referenced PO date."""
    findings = []
    if not (invoice.po_reference and invoice.invoice_date):
        return findings
    po = po_map.get(invoice.po_reference)
    if not (po and po.invoice_date):
        return findings
    inv_date = _parse_date(invoice.invoice_date)
    po_date  = _parse_date(po.invoice_date)
    if inv_date and po_date and inv_date < po_date:
        findings.append(Finding(
            finding_id=_fid(counter),
            category="date_cascade",
            pages=[invoice.page_number, po.page_number],
            document_refs=[invoice.document_id or "", po.document_id or ""],
            description=f"Invoice date {invoice.invoice_date} is before PO date {po.invoice_date}",
            reported_value=invoice.invoice_date,
            correct_value=f">= {po.invoice_date}",
        ))
    return findings
