"""
Vendor Master Parser — parses pages 3–4 into a lookup dictionary.
"""
import re
from models import VendorRecord

# GSTIN state code → state name mapping (partial, extend as needed)
GSTIN_STATE_MAP = {
    "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab",
    "04": "Chandigarh",      "05": "Uttarakhand",      "06": "Haryana",
    "07": "Delhi",           "08": "Rajasthan",         "09": "Uttar Pradesh",
    "10": "Bihar",           "11": "Sikkim",            "12": "Arunachal Pradesh",
    "13": "Nagaland",        "14": "Manipur",           "15": "Mizoram",
    "16": "Tripura",         "17": "Meghalaya",         "18": "Assam",
    "19": "West Bengal",     "20": "Jharkhand",         "21": "Odisha",
    "22": "Chhattisgarh",    "23": "Madhya Pradesh",    "24": "Gujarat",
    "27": "Maharashtra",     "29": "Karnataka",         "30": "Goa",
    "32": "Kerala",          "33": "Tamil Nadu",        "34": "Puducherry",
    "36": "Telangana",       "37": "Andhra Pradesh",
}


def parse_vendor_master(pages_text: list[str]) -> dict[str, VendorRecord]:
    """
    Parse vendor master table from the combined text of pages 3–4.
    Returns dict keyed by normalised vendor name.
    """
    combined = "\n".join(pages_text)
    vendors: dict[str, VendorRecord] = {}

    # Each row expected: VendorName  GSTIN  State  Bank  IFSC
    row_pattern = re.compile(
        r"^([A-Za-z0-9 &.,'-]+?)\s+"           # Vendor Name
        r"([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\s+"  # GSTIN
        r"([A-Za-z &]+?)\s+"                    # State
        r"([A-Za-z0-9 ]+?)\s+"                  # Bank
        r"([A-Z]{4}0[A-Z0-9]{6})\s*$",          # IFSC
        re.MULTILINE,
    )

    for m in row_pattern.finditer(combined):
        name, gstin, state, bank, ifsc = [g.strip() for g in m.groups()]
        key = _normalise(name)
        vendors[key] = VendorRecord(
            vendor_name=name,
            gstin=gstin,
            state=state,
            bank=bank,
            ifsc=ifsc,
        )

    return vendors


def _normalise(name: str) -> str:
    """Lowercase, collapse whitespace, strip punctuation for fuzzy matching."""
    return re.sub(r"[^a-z0-9 ]", "", name.lower()).strip()


def lookup_vendor(vendors: dict[str, VendorRecord], name: str) -> VendorRecord | None:
    return vendors.get(_normalise(name))


def gstin_state_matches(gstin: str, state: str) -> bool:
    """Check whether the first 2 digits of the GSTIN match the declared state."""
    code = gstin[:2]
    expected = GSTIN_STATE_MAP.get(code, "").lower()
    return expected == state.lower()
