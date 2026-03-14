"""
Data models for the Gauntlet pipeline.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class LineItem:
    description: str
    qty: Optional[float] = None
    rate: Optional[float] = None
    amount: Optional[float] = None


@dataclass
class FinancialDocument:
    page_number: int
    doc_type: str  # invoice, purchase_order, bank_statement, expense_report, etc.
    raw_text: str

    document_id: Optional[str] = None
    vendor_name: Optional[str] = None
    gstin: Optional[str] = None
    invoice_date: Optional[str] = None
    po_reference: Optional[str] = None
    line_items: list = field(default_factory=list)
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    grand_total: Optional[float] = None
    bank_ifsc: Optional[str] = None
    employee_id: Optional[str] = None
    state: Optional[str] = None
    # Bank statement specific
    opening_balance: Optional[float] = None
    closing_balance: Optional[float] = None
    transactions: list = field(default_factory=list)  # list of (date, debit, credit, balance)


@dataclass
class VendorRecord:
    vendor_name: str
    gstin: str
    state: str
    bank: str
    ifsc: str


@dataclass
class Finding:
    finding_id: str
    category: str
    pages: list
    document_refs: list
    description: str
    reported_value: str = ""
    correct_value: str = ""
