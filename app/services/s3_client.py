import time
import boto3
from botocore.client import Config
from botocore.exceptions import EndpointConnectionError
from app.core.config import settings


s3_client = boto3.client(
    "s3",
    endpoint_url=settings.S3_ENDPOINT,
    aws_access_key_id=settings.S3_ACCESS_KEY,
    aws_secret_access_key=settings.S3_SECRET_KEY,
    config=Config(
        signature_version="s3v4"
    )
)


def create_bucket_if_not_exists(retries: int = 10, delay: float = 3.0):
    for attempt in range(1, retries + 1):
        try:
            response = s3_client.list_buckets()
            existing_buckets = [b["Name"] for b in response.get("Buckets", [])]
            if settings.BUCKET_NAME not in existing_buckets:
                s3_client.create_bucket(Bucket=settings.BUCKET_NAME)
                print(f"Created bucket: {settings.BUCKET_NAME}")
            else:
                print(f"Bucket already exists: {settings.BUCKET_NAME}")
            return  # success — exit the retry loop
        except EndpointConnectionError:
            if attempt == retries:
                raise
            print(f"SeaweedFS not ready yet (attempt {attempt}/{retries}), retrying in {delay}s...")
            time.sleep(delay)