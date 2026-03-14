"""
Aggregation Engine — multi-document pattern detection.
"""
from collections import defaultdict
from models import FinancialDocument, Finding
from validators import _fid, _parse_date, TOLERANCE


# ── quantity accumulation ─────────────────────────────────────────────────────

def check_quantity_accumulation(
    docs: list[FinancialDocument],
    po_map: dict[str, FinancialDocument],
    counter: list,
) -> list[Finding]:
    """Total invoiced qty per item per PO must not exceed PO qty."""
    findings = []
    # po_ref → item_description → total invoiced qty
    inv_qty: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    inv_pages: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))

    for doc in docs:
        if doc.doc_type != "invoice" or not doc.po_reference:
            continue
        for item in doc.line_items:
            if item.qty:
                inv_qty[doc.po_reference][item.description] += item.qty
                inv_pages[doc.po_reference][item.description].append(doc.page_number)

    for po_ref, items in inv_qty.items():
        po = po_map.get(po_ref)
        if not po:
            continue
        po_qty = {i.description: i.qty for i in po.line_items if i.qty}
        for desc, total_qty in items.items():
            allowed = po_qty.get(desc)
            if allowed and total_qty > allowed * (1 + TOLERANCE):
                findings.append(Finding(
                    finding_id=_fid(counter),
                    category="quantity_accumulation",
                    pages=inv_pages[po_ref][desc],
                    document_refs=[po_ref],
                    description=f"Total invoiced qty {total_qty} for '{desc}' exceeds PO qty {allowed}",
                    reported_value=str(total_qty),
                    correct_value=str(allowed),
                ))
    return findings


# ── price escalation ──────────────────────────────────────────────────────────

def check_price_escalation(
    docs: list[FinancialDocument],
    po_map: dict[str, FinancialDocument],
    counter: list,
) -> list[Finding]:
    """Invoice unit rate must not exceed PO unit rate for the same item."""
    findings = []
    for doc in docs:
        if doc.doc_type != "invoice" or not doc.po_reference:
            continue
        po = po_map.get(doc.po_reference)
        if not po:
            continue
        po_rates = {i.description: i.rate for i in po.line_items if i.rate}
        for item in doc.line_items:
            if not item.rate:
                continue
            po_rate = po_rates.get(item.description)
            if po_rate and item.rate > po_rate * (1 + TOLERANCE):
                findings.append(Finding(
                    finding_id=_fid(counter),
                    category="price_escalation",
                    pages=[doc.page_number, po.page_number],
                    document_refs=[doc.document_id or "", po.document_id or ""],
                    description=f"Invoice rate {item.rate} > PO rate {po_rate} for '{item.description}'",
                    reported_value=str(item.rate),
                    correct_value=str(po_rate),
                ))
    return findings


# ── balance drift ─────────────────────────────────────────────────────────────

def check_balance_drift(
    docs: list[FinancialDocument],
    counter: list,
) -> list[Finding]:
    """
    For each bank statement: opening + credits - debits should equal closing balance.
    """
    findings = []
    for doc in docs:
        if doc.doc_type != "bank_statement":
            continue
        if doc.opening_balance is None or doc.closing_balance is None:
            continue
        total_credit = sum(t[2] for t in doc.transactions)
        total_debit  = sum(t[1] for t in doc.transactions)
        expected_closing = round(doc.opening_balance + total_credit - total_debit, 2)
        if abs(expected_closing - doc.closing_balance) > 1.0:  # ₹1 tolerance
            findings.append(Finding(
                finding_id=_fid(counter),
                category="balance_drift",
                pages=[doc.page_number],
                document_refs=[doc.document_id or ""],
                description=(
                    f"Opening {doc.opening_balance} + credits {total_credit} "
                    f"- debits {total_debit} = {expected_closing} ≠ closing {doc.closing_balance}"
                ),
                reported_value=str(doc.closing_balance),
                correct_value=str(expected_closing),
            ))
    return findings


# ── duplicate expense ─────────────────────────────────────────────────────────

def check_duplicate_expense(
    docs: list[FinancialDocument],
    counter: list,
) -> list[Finding]:
    """Same employee, same amount, same date = duplicate expense claim."""
    findings = []
    seen: dict[tuple, list[FinancialDocument]] = defaultdict(list)
    for doc in docs:
        if doc.doc_type == "expense_report" and doc.employee_id and doc.grand_total and doc.invoice_date:
            key = (doc.employee_id, doc.grand_total, doc.invoice_date)
            seen[key].append(doc)
    for key, group in seen.items():
        if len(group) > 1:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="duplicate_expense",
                pages=[d.page_number for d in group],
                document_refs=[d.document_id or "" for d in group],
                description=f"Employee {key[0]} submitted duplicate expense of {key[1]} on {key[2]}",
                reported_value=str(len(group)),
                correct_value="1",
            ))
    return findings


# ── triple expense claim ──────────────────────────────────────────────────────

def check_triple_expense_claim(
    docs: list[FinancialDocument],
    counter: list,
) -> list[Finding]:
    """Same employee submits 3+ expense reports in a single day."""
    findings = []
    daily: dict[tuple, list[FinancialDocument]] = defaultdict(list)
    for doc in docs:
        if doc.doc_type == "expense_report" and doc.employee_id and doc.invoice_date:
            daily[(doc.employee_id, doc.invoice_date)].append(doc)
    for (emp, date), group in daily.items():
        if len(group) >= 3:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="triple_expense_claim",
                pages=[d.page_number for d in group],
                document_refs=[d.document_id or "" for d in group],
                description=f"Employee {emp} filed {len(group)} expense reports on {date}",
                reported_value=str(len(group)),
                correct_value="< 3",
            ))
    return findings


# ── employee ID collision ─────────────────────────────────────────────────────

def check_employee_id_collision(
    docs: list[FinancialDocument],
    counter: list,
) -> list[Finding]:
    """Same employee_id linked to different vendor names."""
    findings = []
    emp_vendors: dict[str, set] = defaultdict(set)
    emp_pages: dict[str, list] = defaultdict(list)
    for doc in docs:
        if doc.employee_id and doc.vendor_name:
            emp_vendors[doc.employee_id].add(doc.vendor_name)
            emp_pages[doc.employee_id].append(doc.page_number)
    for emp_id, names in emp_vendors.items():
        if len(names) > 1:
            findings.append(Finding(
                finding_id=_fid(counter),
                category="employee_id_collision",
                pages=emp_pages[emp_id],
                document_refs=[emp_id],
                description=f"Employee ID {emp_id} associated with multiple vendors: {names}",
                reported_value=str(names),
                correct_value="single vendor",
            ))
    return findings


# ── fake vendor ───────────────────────────────────────────────────────────────

def check_fake_vendor(
    docs: list[FinancialDocument],
    vendors: dict,
    counter: list,
) -> list[Finding]:
    """Vendor on invoice not present in Vendor Master at all."""
    from vendor_master import lookup_vendor
    findings = []
    reported: set[str] = set()
    for doc in docs:
        if doc.doc_type == "invoice" and doc.vendor_name:
            if doc.vendor_name not in reported and lookup_vendor(vendors, doc.vendor_name) is None:
                reported.add(doc.vendor_name)
                findings.append(Finding(
                    finding_id=_fid(counter),
                    category="fake_vendor",
                    pages=[doc.page_number],
                    document_refs=[doc.document_id or ""],
                    description=f"Vendor '{doc.vendor_name}' not in Vendor Master",
                    reported_value=doc.vendor_name,
                    correct_value="",
                ))
    return findings


# ── circular reference ────────────────────────────────────────────────────────

def check_circular_reference(
    docs: list[FinancialDocument],
    counter: list,
) -> list[Finding]:
    """
    Detect cycles: doc A references doc B which references back to doc A.
    Uses po_reference as the edge.
    """
    findings = []
    ref_map: dict[str, str] = {}
    for doc in docs:
        if doc.document_id and doc.po_reference:
            ref_map[doc.document_id] = doc.po_reference

    visited_global: set[str] = set()
    for start in ref_map:
        if start in visited_global:
            continue
        path = []
        node = start
        visited = set()
        while node and node not in visited:
            visited.add(node)
            path.append(node)
            node = ref_map.get(node)
        if node and node in visited:
            cycle = path[path.index(node):]
            cycle_key = frozenset(cycle)
            if cycle_key not in visited_global:
                visited_global.update(cycle)
                pages = [d.page_number for d in docs if d.document_id in cycle]
                findings.append(Finding(
                    finding_id=_fid(counter),
                    category="circular_reference",
                    pages=pages,
                    document_refs=list(cycle),
                    description=f"Circular reference detected: {' → '.join(cycle)} → {node}",
                    reported_value=" → ".join(cycle),
                    correct_value="no cycle",
                ))
        visited_global.update(visited)
    return findings
