#!/usr/bin/env python3
"""Build QRDrop release artifacts and upload them to a public Supabase Storage bucket.

Required environment variables (or values in .env / .env.local):
    SUPABASE_URL              e.g. https://your-project-ref.supabase.co
    SUPABASE_SERVICE_ROLE_KEY Your project's service_role key (never commit this!)
Optional:
    SUPABASE_BUCKET           Defaults to 'qrdrop-releases'
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

from build_release import build_release

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def _load_dotenv_if_present() -> None:
    for name in (".env.local", ".env"):
        p = ROOT_DIR / name
        if not p.is_file():
            continue
        for raw in p.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _api_request(url: str, key: str, method: str, data: bytes | None, content_type: str, extra: dict[str, str] | None = None) -> tuple[int, str]:
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": content_type,
    }
    if extra:
        headers.update(extra)
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def ensure_public_bucket(supabase_url: str, service_key: str, bucket: str) -> None:
    payload = json.dumps({
        "id": bucket,
        "name": bucket,
        "public": True,
        "file_size_limit": 52428800,
    }).encode("utf-8")
    status, body = _api_request(
        f"{supabase_url}/storage/v1/bucket",
        service_key,
        "POST",
        payload,
        "application/json",
    )
    if status in (200, 201):
        print(f"Created public bucket '{bucket}'.")
    elif status == 409 or "already exists" in body.lower():
        print(f"Using existing bucket '{bucket}'.")
    else:
        raise RuntimeError(f"Failed to create/verify bucket '{bucket}' (HTTP {status}): {body}")


def upload_file(supabase_url: str, service_key: str, bucket: str, file_path: pathlib.Path, content_type: str) -> str:
    data = file_path.read_bytes()
    url = f"{supabase_url}/storage/v1/object/{bucket}/{file_path.name}"
    status, body = _api_request(
        url,
        service_key,
        "POST",
        data,
        content_type,
        extra={"x-upsert": "true"},
    )
    if status not in (200, 201):
        raise RuntimeError(f"Upload failed for {file_path.name} (HTTP {status}): {body}")
    return f"{supabase_url}/storage/v1/object/public/{bucket}/{file_path.name}"


def main() -> int:
    _load_dotenv_if_present()
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.environ.get("SUPABASE_BUCKET", "qrdrop-releases").strip() or "qrdrop-releases"

    if not supabase_url or not service_key:
        print(
            "Error: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in your environment or .env.local.",
            file=sys.stderr,
        )
        return 1

    dist_dir = build_release(supabase_url, bucket)
    ensure_public_bucket(supabase_url, service_key, bucket)

    uploads = [
        ("qrdrop.tar.gz", "application/gzip"),
        ("qrdrop.zip", "application/zip"),
        ("install.sh", "text/plain; charset=utf-8"),
        ("install.ps1", "text/plain; charset=utf-8"),
    ]

    public_urls: dict[str, str] = {}
    for fname, ctype in uploads:
        public_urls[fname] = upload_file(supabase_url, service_key, bucket, dist_dir / fname, ctype)
        print(f"Uploaded {fname} -> {public_urls[fname]}")

    print("\n" + "=" * 64)
    print("  Users can now download & set up QRDrop from Supabase:")
    print("=" * 64)
    print("\nMac / Linux (one command):")
    print(f'  curl -fsSL "{public_urls["install.sh"]}" | bash')
    print("\nWindows PowerShell (one command):")
    print(f'  irm "{public_urls["install.ps1"]}" | iex')
    print("\nDirect ZIP Download:")
    print(f'  {public_urls["qrdrop.zip"]}')
    print("\nAfter install, users simply type `send` anytime in Terminal!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
