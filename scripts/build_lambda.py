"""Build dist/ats_check.zip: Lambda source files plus pypdf, ready for Terraform.

Usage (from the repository root): python scripts/build_lambda.py
Works the same on Windows, macOS and the Linux CI runner.
"""

import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "lambda" / "ats_check"
OUT = ROOT / "dist" / "ats_check.zip"
SOURCE_FILES = ["handler.py", "scoring.py", "pdf_text.py"]
# Fixed timestamp so the same input always gives the same zip (stable source_code_hash).
FIXED_DATE = (2020, 1, 1, 0, 0, 0)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp)
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install", "--quiet",
                "--requirement", str(SRC / "requirements.txt"),
                "--target", str(build),
                "--platform", "manylinux2014_x86_64",
                "--python-version", "3.12",
                "--only-binary=:all:",
                "--no-compile",
            ],
            check=True,
        )
        for name in SOURCE_FILES:
            shutil.copy2(SRC / name, build / name)

        OUT.parent.mkdir(exist_ok=True)
        files = sorted(
            p for p in build.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and ".dist-info" not in str(p)
        )
        with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in files:
                info = zipfile.ZipInfo(path.relative_to(build).as_posix(), FIXED_DATE)
                info.create_system = 3  # Unix, whatever machine builds the zip
                info.external_attr = 0o644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, path.read_bytes())

    print(f"Built {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB, {len(files)} files)")


if __name__ == "__main__":
    main()
