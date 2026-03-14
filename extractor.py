"""
Structured Data Extractor — pulls fields from raw page text using regex.
"""
import re
from models import FinancialDocument, LineItem


# ── helpers ──────────────────────────────────────────────────────────────────

def _find(pattern: str, text: str, group: int = 1) -> str | None:
    m = re.search(pattern, text, re.IGNORECASE)
    return m.group(group).strip() if m else None


def _to_float(s: str | None) -> float | None:
    if s is None:
        return None
    cleaned = re.sub(r"[₹$,\s]", "", s)
    try:
        return float(cleaned)
    except ValueError:
        return None


# ── field extractors ─────────────────────────────────────────────────────────

def _extract_document_id(text: str) -> str | None:
    return (
        _find(r"Invoice\s*(?:No|#|Number)[:\s]+([A-Z0-9\-/]+)", text)
        or _find(r"(INV[-/]\d[\w\-/]*)", text)
        or _find(r"PO\s*(?:No|#|Number)[:\s]+([A-Z0-9\-/]+)", text)
        or _find(r"(PO[-/]\d[\w\-/]*)", text)
        or _find(r"Receipt\s*(?:No|#)[:\s]+([A-Z0-9\-/]+)", text)
        or _find(r"Expense\s*(?:Report\s*)?(?:No|#|ID)[:\s]+([A-Z0-9\-/]+)", text)
    )


def _extract_gstin(text: str) -> str | None:
    return _find(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b", text)


def _extract_ifsc(text: str) -> str | None:
    return _find(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", text)


def _extract_date(text: str) -> str | None:
    return (
        _find(r"(?:Invoice|Date|Dated)[:\s]+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", text)
        or _find(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{4})\b", text)
        or _find(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    )


def _extract_line_items(text: str) -> list[LineItem]:
    """
    Matches table rows of the form:
        <description>   <qty>   <rate>   <amount>
    Handles optional ₹/$ symbols and comma-separated numbers.
    """
    items = []
    pattern = re.compile(
        r"^(.+?)\s+"                          # description
        r"(\d+(?:\.\d+)?)\s+"                 # qty
        r"[₹$]?([\d,]+(?:\.\d+)?)\s+"         # rate
        r"[₹$]?([\d,]+(?:\.\d+)?)\s*$",       # amount
        re.MULTILINE,
    )
    for m in pattern.finditer(text):
        desc, qty, rate, amount = m.groups()
        items.append(LineItem(
            description=desc.strip(),
            qty=_to_float(qty),
            rate=_to_float(rate),
            amount=_to_float(amount),
        ))
    return items


def _extract_bank_transactions(text: str) -> list[tuple]:
    """Returns list of (date, debit, credit, balance) tuples."""
    rows = []
    pattern = re.compile(
        r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s+"
        r"[₹$]?([\d,]*(?:\.\d+)?)\s+"
        r"[₹$]?([\d,]*(?:\.\d+)?)\s+"
        r"[₹$]?([\d,]+(?:\.\d+)?)",
    )
    for m in pattern.finditer(text):
        date, debit, credit, balance = m.groups()
        rows.append((date, _to_float(debit) or 0.0, _to_float(credit) or 0.0, _to_float(balance)))
    return rows


# ── main entry point ──────────────────────────────────────────────────────────

def extract(doc: FinancialDocument) -> FinancialDocument:
    """Populate structured fields on a FinancialDocument in-place."""
    t = doc.raw_text

    doc.document_id  = _extract_document_id(t)
    doc.vendor_name  = _find(r"(?:Vendor|Supplier|From|Billed\s+By)[:\s]+([A-Za-z0-9 &.,'-]+)", t)
    doc.gstin        = _extract_gstin(t)
    doc.invoice_date = _extract_date(t)
    doc.po_reference = _find(r"PO\s*(?:Ref|Reference|No|#)[:\s]+([A-Z0-9\-/]+)", t)
    doc.bank_ifsc    = _extract_ifsc(t)
    doc.employee_id  = _find(r"Employee\s*(?:ID|No|#)[:\s]+([A-Z0-9\-]+)", t)
    doc.subtotal     = _to_float(_find(r"Sub\s*[Tt]otal[:\s₹$]*([\d,]+(?:\.\d+)?)", t))
    doc.tax          = _to_float(_find(r"(?:GST|Tax|VAT)[:\s₹$]*([\d,]+(?:\.\d+)?)", t))
    doc.grand_total  = _to_float(_find(r"(?:Grand\s+Total|Total\s+Amount|Amount\s+Due)[:\s₹$]*([\d,]+(?:\.\d+)?)", t))
    doc.line_items   = _extract_line_items(t)

    if doc.doc_type == "bank_statement":
        doc.opening_balance = _to_float(_find(r"Opening\s+Balance[:\s₹$]*([\d,]+(?:\.\d+)?)", t))
        doc.closing_balance = _to_float(_find(r"Closing\s+Balance[:\s₹$]*([\d,]+(?:\.\d+)?)", t))
        doc.transactions    = _extract_bank_transactions(t)

    # Derive state code from GSTIN (first 2 digits → state)
    if doc.gstin:
        doc.state = doc.gstin[:2]

    return doc
