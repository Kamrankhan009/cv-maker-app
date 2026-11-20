"""
Standalone MinIO connectivity test. Run from backend/:

    python test_min.py

Tries several endpoint styles (same host, different port/TLS) because some
VMs can reach the public HTTPS proxy (:443) but not the raw API port (:9090).
"""

from __future__ import annotations

import os
import socket
from pathlib import Path
from urllib.parse import urlparse

import urllib3
from minio import Minio
from minio.error import S3Error


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def tcp_ok(host: str, port: int, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def candidates_from_env() -> list[tuple[str, bool, str]]:
    """
    Return list of (endpoint_for_sdk, secure, label).
    Order: env-configured first, then common Genitalk-style HTTPS :443.
    """
    raw = os.getenv("MINIO_ENDPOINT", "").strip()
    secure_env = os.getenv("MINIO_SECURE", "false").lower() in {"1", "true", "yes", "on"}
    port_raw = os.getenv("MINIO_PORT", "").strip()
    port = int(port_raw) if port_raw.isdigit() else None

    host = raw
    if "://" in raw:
        parsed = urlparse(raw)
        host = parsed.hostname or raw
        if parsed.port and not port:
            port = parsed.port

    host = host.split("/", 1)[0]
    if ":" in host and host.count(":") == 1 and not host.startswith("["):
        # already host:port
        h, p = host.rsplit(":", 1)
        if p.isdigit():
            host, port = h, int(p)

    out: list[tuple[str, bool, str]] = []
    seen: set[tuple[str, bool]] = set()

    def add(endpoint: str, secure: bool, label: str) -> None:
        key = (endpoint, secure)
        if key not in seen:
            seen.add(key)
            out.append((endpoint, secure, label))

    # 1) Exact .env style (what local PC uses)
    if port:
        add(f"{host}:{port}", secure_env, f".env style → {host}:{port} secure={secure_env}")
    add(host, secure_env, f".env host only → {host} secure={secure_env}")

    # 2) Genitalk-style: public hostname over HTTPS :443 (reverse proxy)
    add(host, True, f"HTTPS :443 (proxy) → {host} secure=True")

    # 3) Common MinIO API ports
    for p, sec, name in (
        (443, True, "HTTPS 443"),
        (9000, False, "HTTP 9000"),
        (9090, False, "HTTP 9090"),
        (9000, True, "HTTPS 9000"),
        (9090, True, "HTTPS 9090"),
    ):
        add(f"{host}:{p}" if p not in (443, 80) else host, sec, f"{name} → try")

    return out


def try_client(endpoint: str, secure: bool, access: str, secret: str) -> Minio:
    http_client = urllib3.PoolManager(
        timeout=urllib3.Timeout(connect=5.0, read=15.0),
        retries=False,
    )
    return Minio(
        endpoint,
        access_key=access,
        secret_key=secret,
        secure=secure,
        http_client=http_client,
    )


def upload_text_file() -> None:
    here = Path(__file__).resolve().parent
    load_env(here / ".env")
    load_env(Path.cwd() / ".env")

    access_key = os.getenv("MINIO_ACCESS_KEY", "")
    secret_key = os.getenv("MINIO_SECRET_KEY", "")
    bucket = os.getenv("MINIO_BUCKET", "")
    raw_endpoint = os.getenv("MINIO_ENDPOINT", "")

    if not all([raw_endpoint, access_key, secret_key, bucket]):
        raise ValueError("Missing MinIO configuration in .env")

    host = raw_endpoint
    if "://" in host:
        host = urlparse(host).hostname or host
    host = host.split(":")[0]
    print(f"DNS {host!r} → {socket.getaddrinfo(host, None)[0][4][0]}")

    # Quick port scan on resolved host
    print("Port probe:")
    for p in (443, 9000, 9090):
        ok = tcp_ok(host, p)
        print(f"  {host}:{p}  {'OPEN' if ok else 'CLOSED/TIMEOUT'}")

    last_err: Exception | None = None
    client: Minio | None = None
    used: tuple[str, bool, str] | None = None

    for endpoint, secure, label in candidates_from_env():
        # Skip hopeless TCP when we can parse host:port
        check_host, check_port = host, (443 if secure else 80)
        if ":" in endpoint:
            h, p = endpoint.rsplit(":", 1)
            if p.isdigit():
                check_host, check_port = h, int(p)
        elif secure:
            check_port = 443

        print(f"\nTrying {label}")
        print(f"  SDK endpoint={endpoint!r} secure={secure}")
        if not tcp_ok(check_host, check_port, timeout=3.0):
            print(f"  skip — TCP {check_host}:{check_port} not reachable")
            continue
        try:
            c = try_client(endpoint, secure, access_key, secret_key)
            exists = c.bucket_exists(bucket)
            print(f"  bucket_exists({bucket!r}) = {exists}")
            client = c
            used = (endpoint, secure, label)
            break
        except Exception as exc:
            last_err = exc
            print(f"  failed: {type(exc).__name__}: {exc}")

    if client is None or used is None:
        raise ConnectionError(
            "No MinIO endpoint worked from this machine.\n"
            f"Last error: {last_err}\n"
            "Compare this VM's network/firewall with the Genitalk VM.\n"
            "If Genitalk uses HTTPS without :9090, set server .env to:\n"
            "  MINIO_ENDPOINT=minio.k2x.tech\n"
            "  MINIO_PORT=\n"
            "  MINIO_SECURE=true"
        )

    endpoint, secure, label = used
    print(f"\nUsing working config: {label}")
    print(f"  MINIO_ENDPOINT={endpoint.split(':')[0] if not secure or ':' in endpoint else endpoint}")
    print(f"  MINIO_SECURE={'true' if secure else 'false'}")
    if ":" in endpoint:
        print(f"  MINIO_PORT={endpoint.rsplit(':', 1)[-1]}")
    else:
        print("  MINIO_PORT=  (default 443/80)")

    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        print(f"Created bucket: {bucket}")

    file_path = here / "minio_test.txt"
    file_path.write_text(
        "Hello from CV Maker!\nMinIO upload test successful.\n",
        encoding="utf-8",
    )
    object_name = "test-uploads/minio_test.txt"
    client.fput_object(bucket, object_name, str(file_path), content_type="text/plain")

    print("\nFile uploaded successfully!")
    print(f"Bucket: {bucket}")
    print(f"Object: {object_name}")
    print("\nCopy the 'Using working config' values into this server's .env, then restart the app.")


if __name__ == "__main__":
    try:
        upload_text_file()
    except S3Error as e:
        print(f"MinIO S3 error: {e}")
        raise SystemExit(1) from e
    except Exception as e:
        print(f"Error: {type(e).__name__}: {e}")
        raise SystemExit(1) from e
