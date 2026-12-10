"""Write frontend/public/config.js from the azure stack's Terraform outputs.

Usage (from the repository root): python scripts/write_frontend_config.py
The GA4 measurement id comes from the GA_MEASUREMENT_ID environment variable.
None of these values are secrets; the file is generated, not committed.
"""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "frontend" / "public" / "config.js"


def main() -> None:
    raw = subprocess.run(
        ["terraform", f"-chdir={ROOT / 'infra' / 'azure'}", "output", "-json"],
        check=True, capture_output=True, text=True,
    ).stdout
    outputs = {name: value["value"] for name, value in json.loads(raw).items()}
    config = {
        "clientId": outputs["client_id"],
        "tenantId": outputs["tenant_id"],
        "apiBase": outputs["api_base_url"],
        "gaMeasurementId": os.environ.get("GA_MEASUREMENT_ID", ""),
    }
    OUT.write_text(f"window.APP_CONFIG = {json.dumps(config, indent=2)};\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} (GA4 {'on' if config['gaMeasurementId'] else 'off'})")


if __name__ == "__main__":
    main()
