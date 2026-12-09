#!/usr/bin/env python3
"""Package QRDrop release archives and Supabase-ready installer scripts into dist/."""

from __future__ import annotations

import argparse
import os
import pathlib
import tarfile
import zipfile

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"

INCLUDE_FILES = [
    "qrdrop.py",
    "qr_gen.py",
    "install.sh",
    "install.ps1",
    "Start QRDrop.command",
    "Start QRDrop (Anywhere HTTPS).command",
    "Start QRDrop.bat",
    "Start QRDrop (Anywhere HTTPS).bat",
    "README.md",
]


def _iter_release_files() -> list[tuple[pathlib.Path, str]]:
    items: list[tuple[pathlib.Path, str]] = []
    for rel in INCLUDE_FILES:
        p = ROOT_DIR / rel
        if p.is_file():
            items.append((p, rel))
    web_dir = ROOT_DIR / "web"
    for p in sorted(web_dir.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            items.append((p, p.relative_to(ROOT_DIR).as_posix()))
    return items


def build_release(supabase_url: str = "", bucket: str = "qrdrop-releases") -> pathlib.Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    files = _iter_release_files()

    tar_path = DIST_DIR / "qrdrop.tar.gz"
    zip_path = DIST_DIR / "qrdrop.zip"

    with tarfile.open(tar_path, "w:gz") as tf:
        for src, arc in files:
            tf.add(src, arcname=f"qrdrop/{arc}")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arc in files:
            zf.write(src, arcname=f"qrdrop/{arc}")

    base = supabase_url.rstrip("/")
    tar_url = f"{base}/storage/v1/object/public/{bucket}/qrdrop.tar.gz" if base else "__QRDROP_TAR_URL__"
    zip_url = f"{base}/storage/v1/object/public/{bucket}/qrdrop.zip" if base else "__QRDROP_ZIP_URL__"

    sh_text = (ROOT_DIR / "install.sh").read_text(encoding="utf-8").replace("__QRDROP_TAR_URL__", tar_url)
    sh_out = DIST_DIR / "install.sh"
    sh_out.write_text(sh_text, encoding="utf-8")
    sh_out.chmod(0o755)

    ps_text = (ROOT_DIR / "install.ps1").read_text(encoding="utf-8").replace("__QRDROP_ZIP_URL__", zip_url)
    (DIST_DIR / "install.ps1").write_text(ps_text, encoding="utf-8")

    return DIST_DIR


def main() -> int:
    parser = argparse.ArgumentParser(description="Build QRDrop release bundle for Supabase Storage")
    parser.add_argument("--supabase-url", default=os.environ.get("SUPABASE_URL", ""), help="e.g. https://<ref>.supabase.co")
    parser.add_argument("--bucket", default=os.environ.get("SUPABASE_BUCKET", "qrdrop-releases"), help="Public Storage bucket name")
    args = parser.parse_args()

    out = build_release(args.supabase_url, args.bucket)
    print(f"Built release artifacts in {out}:")
    for p in sorted(out.iterdir()):
        print(f"  - {p.name} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
