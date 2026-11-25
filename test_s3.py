"""
Standalone S3 connectivity test. Run from backend/:

    python test_s3.py
"""

from __future__ import annotations

import os
from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ[key.strip()] = value.strip().strip('"').strip("'")


def aws_endpoint(region: str) -> str:
    if not region or region == "us-east-1":
        return "https://s3.us-east-1.amazonaws.com"
    return f"https://s3.{region}.amazonaws.com"


def make_client(access: str, secret: str, region: str, endpoint: str, style: str):
    if style == "auto":
        style = "virtual"
    return boto3.client(
        "s3",
        aws_access_key_id=access,
        aws_secret_access_key=secret,
        region_name=region,
        endpoint_url=endpoint or aws_endpoint(region),
        config=Config(
            signature_version="s3v4",
            connect_timeout=5,
            read_timeout=30,
            s3={"addressing_style": style},
        ),
    )


def ensure_bucket(client, bucket: str, region: str) -> None:
    try:
        client.head_bucket(Bucket=bucket)
        print(f"Bucket OK: {bucket}")
        return
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        http = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        print(f"head_bucket failed: HTTP {http} code={code}")

    print(f"Creating bucket {bucket!r} in region {region!r}...")
    params: dict = {"Bucket": bucket}
    if region and region != "us-east-1":
        params["CreateBucketConfiguration"] = {"LocationConstraint": region}
    client.create_bucket(**params)
    client.head_bucket(Bucket=bucket)
    print(f"Bucket created & OK: {bucket}")


def main() -> None:
    here = Path(__file__).resolve().parent
    load_env(here / ".env")

    access = os.getenv("S3_ACCESS_KEY", "")
    secret = os.getenv("S3_SECRET_KEY", "")
    bucket = os.getenv("S3_BUCKET", "")
    region = os.getenv("S3_REGION", "us-east-1")
    endpoint = (os.getenv("S3_ENDPOINT_URL") or "").strip()
    style = os.getenv("S3_ADDRESSING_STYLE", "virtual")

    if not all([access, secret, bucket]):
        raise SystemExit(
            "Missing S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET in .env — fill them first."
        )

    resolved = endpoint or aws_endpoint(region)
    print(f"region={region!r} bucket={bucket!r} endpoint={resolved}")

    client = make_client(access, secret, region, endpoint, style)

    try:
        listed = client.list_buckets().get("Buckets", [])
        names = [b["Name"] for b in listed]
        print(f"Buckets visible ({len(names)}): includes target? {bucket in names}")
    except ClientError as exc:
        print(f"list_buckets failed: {exc}")

    ensure_bucket(client, bucket, region)

    try:
        client.put_bucket_cors(
            Bucket=bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedHeaders": ["*"],
                        "AllowedMethods": ["GET", "HEAD"],
                        "AllowedOrigins": ["*"],
                        "ExposeHeaders": ["ETag", "Content-Length", "Content-Type"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )
        print("CORS: OK")
    except ClientError as exc:
        print(f"CORS warn: {exc}")

    key = "test-uploads/s3_test.txt"
    client.put_object(
        Bucket=bucket, Key=key, Body=b"Hello from CV Maker S3 test.\n", ContentType="text/plain"
    )
    print(f"Uploaded s3://{bucket}/{key}")

    url = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=3600,
    )
    print(f"Presigned URL host: {url.split('?')[0]}")
    print("OK — paste that URL in a browser to confirm.")


if __name__ == "__main__":
    try:
        main()
    except ClientError as e:
        print(f"AWS error: {e}")
        raise SystemExit(1) from e
    except Exception as e:
        print(f"Error: {type(e).__name__}: {e}")
        raise SystemExit(1) from e
