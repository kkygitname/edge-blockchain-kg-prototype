from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Send sample events as simulated edge nodes.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    events = json.loads((ROOT / "sample_data" / "events.json").read_text(encoding="utf-8"))
    with httpx.Client(timeout=10.0) as client:
        for item in events:
            url = f"{args.base_url}/edge/{item['edge_node']}/ingest"
            response = client.post(url, json=item["event"])
            if response.status_code == 409:
                print(f"SKIP {item['event']['event_id']}: already committed")
            else:
                response.raise_for_status()
                receipt = response.json()
                print(
                    f"OK {receipt['event_id']} via {receipt['edge_node']} -> "
                    f"block {receipt['block_index']}"
                )


if __name__ == "__main__":
    main()
