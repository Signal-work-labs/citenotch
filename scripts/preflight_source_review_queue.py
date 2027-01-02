"""Read-only deployment readiness probe for the bounded source review queue."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3

from claimcheck.source_review_queue import load_draft, packets


def readiness(catalog: Path, preview: Path) -> dict:
    records = []
    for packet in packets().values():
        try:
            ready = load_draft(packet, catalog, preview) is not None
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            ready = False
        records.append({"citation": packet.record.neutral, "packet_sha256": packet.fingerprint,
                        "ready_for_independent_inspection": ready, "physical_pages": packet.pages,
                        "known_discrepancy_pages": list(packet.mismatches),
                        "source_verified": False, "eligible_for_quote_or_index": False})
    return {"scope": "source_review_readiness_only", "records": records,
            "ready": sum(row["ready_for_independent_inspection"] for row in records),
            "total": len(records), "admitted_text_count": 0}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("preview", type=Path)
    args = parser.parse_args()
    result = readiness(args.catalog, args.preview)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ready"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
