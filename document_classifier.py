"""
Document Classifier — identifies document type from page text.
"""
import re

# Keyword signals per document type (order matters — first match wins)
_RULES = [
    ("purchase_order",  [r"\bpurchase\s+order\b", r"\bP\.?O\.?\s*#", r"\bPO\s*No"]),
    ("bank_statement",  [r"\bbank\s+statement\b", r"\bopening\s+balance\b", r"\bclosing\s+balance\b"]),
    ("expense_report",  [r"\bexpense\s+report\b", r"\breimbursement\b", r"\bemployee\s+id\b"]),
    ("debit_note",      [r"\bdebit\s+note\b"]),
    ("credit_note",     [r"\bcredit\s+note\b"]),
    ("delivery_note",   [r"\bdelivery\s+note\b", r"\bdelivery\s+challan\b"]),
    ("receipt",         [r"\breceipt\b", r"\bpayment\s+received\b"]),
    ("invoice",         [r"\binvoice\b", r"\btax\s+invoice\b", r"\bINV[-\s]"]),
]


def classify(text: str) -> str:
    lower = text.lower()
    for doc_type, patterns in _RULES:
        if any(re.search(p, lower) for p in patterns):
            return doc_type
    return "other"
