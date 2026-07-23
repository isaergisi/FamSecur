from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from threat_feed import refresh_usom_feed


def main() -> None:
    parser = argparse.ArgumentParser(description="Update FamSecur from the official USOM threat feed")
    parser.add_argument("--max-criticality", type=int, default=4, help="1 is highest, 10 is lowest (default: 4)")
    parser.add_argument("--timeout", type=int, default=30, help="HTTP timeout per request in seconds")
    args = parser.parse_args()
    result = refresh_usom_feed(args.max_criticality, args.timeout)
    categories = result["categories"]
    print("USOM feed updated")
    print(f"Scanned records: {result['scanned_records']}")
    print(f"Phishing domains: {len(categories['phishing'])}")
    print(f"Malware domains: {len(categories['malware'])}")


if __name__ == "__main__":
    main()
