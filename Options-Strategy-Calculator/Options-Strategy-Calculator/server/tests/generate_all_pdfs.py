#!/usr/bin/env python3
"""
Generate all PDF strategy types for visual inspection.

Usage:
    python server/tests/generate_all_pdfs.py

Requires the server to be running on localhost:5000.
PDFs are saved to test_output/ with descriptive filenames.
"""

import os
import sys
import time
import requests

BASE_URL = "http://localhost:5000"
OUTPUT_DIR = "test_output"

POSITION_BASE = {
    "ticker": "AAPL",
    "shares": 1000,
    "purchase_date": "2025-01-15",
    "cost_basis": 180.0,
    "spot_price": 195.0,
    "dividend_yield": 0.005,
}

STRATEGIES = {
    "collar": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 10, "premium": 6.50, "iv": 0.28},
            {"option_type": "put", "side": "long", "strike": 180.0, "expiration": "2026-06-19", "contracts": 10, "premium": 4.00, "iv": 0.30},
        ],
    },
    "partial_collar": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 10, "premium": 6.50, "iv": 0.28},
            {"option_type": "put", "side": "long", "strike": 180.0, "expiration": "2026-06-19", "contracts": 5, "premium": 4.00, "iv": 0.30},
        ],
    },
    "covered_call": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 10, "premium": 6.50, "iv": 0.28},
        ],
    },
    "partial_covered_call": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 7, "premium": 6.50, "iv": 0.28},
        ],
    },
    "protective_put": {
        "legs": [
            {"option_type": "put", "side": "long", "strike": 180.0, "expiration": "2026-06-19", "contracts": 10, "premium": 4.00, "iv": 0.30},
        ],
    },
    "reverse_collar": {
        "legs": [
            {"option_type": "call", "side": "long", "strike": 210.0, "expiration": "2026-06-19", "contracts": 10, "premium": 6.50, "iv": 0.28},
            {"option_type": "put", "side": "short", "strike": 180.0, "expiration": "2026-06-19", "contracts": 10, "premium": 4.00, "iv": 0.30},
        ],
    },
    "sequential_collar_overlay": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 5, "premium": 6.50, "iv": 0.28},
            {"option_type": "put", "side": "long", "strike": 180.0, "expiration": "2026-06-19", "contracts": 5, "premium": 4.00, "iv": 0.30},
            {"option_type": "call", "side": "short", "strike": 220.0, "expiration": "2026-09-18", "contracts": 5, "premium": 5.25, "iv": 0.30},
            {"option_type": "put", "side": "long", "strike": 175.0, "expiration": "2026-09-18", "contracts": 5, "premium": 3.50, "iv": 0.32},
        ],
    },
    "sequential_covered_call": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 5, "premium": 6.50, "iv": 0.28},
            {"option_type": "call", "side": "short", "strike": 220.0, "expiration": "2026-09-18", "contracts": 5, "premium": 5.25, "iv": 0.30},
        ],
    },
    "partial_sequential_covered_call": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 3, "premium": 6.50, "iv": 0.28},
            {"option_type": "call", "side": "short", "strike": 220.0, "expiration": "2026-09-18", "contracts": 2, "premium": 5.25, "iv": 0.30},
        ],
    },
    "partial_protective_put": {
        "legs": [
            {"option_type": "put", "side": "long", "strike": 180.0, "expiration": "2026-06-19", "contracts": 6, "premium": 4.00, "iv": 0.30},
        ],
    },
    "custom_strategy": {
        "legs": [
            {"option_type": "call", "side": "short", "strike": 210.0, "expiration": "2026-06-19", "contracts": 5, "premium": 6.50, "iv": 0.28},
            {"option_type": "call", "side": "long", "strike": 230.0, "expiration": "2026-06-19", "contracts": 3, "premium": 2.00, "iv": 0.25},
            {"option_type": "put", "side": "long", "strike": 180.0, "expiration": "2026-06-19", "contracts": 4, "premium": 4.00, "iv": 0.30},
        ],
    },
}


def generate_all():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print(f"Checking server at {BASE_URL}...")
    try:
        r = requests.get(f"{BASE_URL}/api/options/health", timeout=5)
    except Exception:
        try:
            requests.get(BASE_URL, timeout=5)
        except Exception:
            print("Server is not running. Start it first with: bash start.sh")
            sys.exit(1)

    access_code = os.environ.get("ACCESS_CODE") or os.environ.get("VITE_ACCESS_CODE") or ""
    auth_headers = {}
    if access_code:
        try:
            auth_r = requests.post(f"{BASE_URL}/api/auth", json={"code": access_code}, timeout=5)
            if auth_r.status_code == 200:
                token = auth_r.json().get("token", "")
                auth_headers = {"Authorization": f"Bearer {token}"}
            else:
                print("Auth failed — check ACCESS_CODE / VITE_ACCESS_CODE env var")
                sys.exit(1)
        except Exception as e:
            print(f"Auth error: {e}")
            sys.exit(1)

    passed = 0
    failed = 0
    results = []

    for name, config in STRATEGIES.items():
        payload = {
            "position": POSITION_BASE.copy(),
            "legs": config["legs"],
            "settings": config.get("settings", {}),
        }

        filename = f"{name}.pdf"
        filepath = os.path.join(OUTPUT_DIR, filename)

        print(f"  Generating {name}...", end=" ", flush=True)
        start = time.time()
        try:
            r = requests.post(f"{BASE_URL}/api/options/pdf", json=payload, headers=auth_headers, timeout=90)
            elapsed = time.time() - start

            if r.status_code == 200 and len(r.content) > 1000:
                with open(filepath, "wb") as f:
                    f.write(r.content)
                size_kb = len(r.content) / 1024
                print(f"OK  {size_kb:.0f}KB  {elapsed:.1f}s  -> {filepath}")
                passed += 1
                results.append((name, "PASS", f"{size_kb:.0f}KB", f"{elapsed:.1f}s"))
            else:
                error_msg = r.text[:200] if r.status_code != 200 else "PDF too small"
                print(f"FAIL  status={r.status_code}  {error_msg}")
                failed += 1
                results.append((name, "FAIL", f"status={r.status_code}", error_msg[:60]))
        except Exception as e:
            elapsed = time.time() - start
            print(f"ERROR  {e}")
            failed += 1
            results.append((name, "ERROR", f"{elapsed:.1f}s", str(e)[:60]))

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed, {len(STRATEGIES)} total")
    print(f"PDFs saved to: {OUTPUT_DIR}/")
    print(f"{'='*60}")

    if failed > 0:
        print("\nFailed strategies:")
        for name, status, *details in results:
            if status != "PASS":
                print(f"  - {name}: {' | '.join(details)}")
        sys.exit(1)


if __name__ == "__main__":
    generate_all()
