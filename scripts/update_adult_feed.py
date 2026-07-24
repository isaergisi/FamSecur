from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from adult_feed import refresh_adult_feed


def main() -> None:
    parser = argparse.ArgumentParser(description="Update FamSecur's curated adult-domain feed")
    parser.add_argument("--timeout", type=int, default=45, help="HTTP timeout in seconds")
    args = parser.parse_args()
    result = refresh_adult_feed(args.timeout)
    print(f"Adult feed {result['status']}: {result['domains']} domains")


if __name__ == "__main__":
    main()
