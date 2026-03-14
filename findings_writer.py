"""
Findings Writer — serialises findings to the required JSON format.
"""
import json
from dataclasses import asdict
from models import Finding


def write_findings(findings: list[Finding], team_id: str, output_path: str) -> None:
    payload = {
        "team_id": team_id,
        "findings": [asdict(f) for f in findings],
    }
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    print(f"[findings_writer] Wrote {len(findings)} findings → {output_path}")
