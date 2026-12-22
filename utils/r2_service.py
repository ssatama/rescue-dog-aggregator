"""Photos and logos on Cloudflare R2, through its S3-compatible API."""

import hashlib
import logging
import os
import threading
import time
from io import BytesIO
from urllib.parse import quote

import boto3
import requests
from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image as PILImage
from PIL import UnidentifiedImageError

from utils.image_variants import (
    VARIANT_CACHE_CONTROL,
    VARIANT_CONTENT_TYPE,
    VARIANT_WIDTHS,
    make_variants,
    nearest_variant_width,
    variant_key,
)

logger = logging.getLogger(__name__)


# EXIF orientations that turn the stored pixels a quarter turn for display
_QUARTER_TURN_ORIENTATIONS = {5, 6, 7, 8}


def _display_size(img: "PILImage.Image") -> tuple[int, int]:
    """Width and height as a browser shows the photo, honouring EXIF rotation.

    Phone photos are often stored landscape with an orientation flag that
    browsers apply, so the raw pixel size would call a portrait landscape.
    """
    width, height = img.size
    if img.getexif().get(0x0112) in _QUARTER_TURN_ORIENTATIONS:
        return height, width
    return width, height


# upload_image_with_size's answer for a photo that can never be used (dead
# link, not an image): skip it like a missing photo. None means "try again".
UNUSABLE_PHOTO: dict = {}


def _ascii_url(url: str) -> str:
    """S3 metadata must be ASCII; rescue URLs sometimes aren't ("Pequeño.jpg")."""
    return quote(url, safe=":/?&=%#@+,;~")


class R2Service:
    """Stores a photo once, with its WebP variants, and backs off when R2 pushes back."""

    _config_checked = False
    _config_valid = False
    _s3_client = None

    # Global rate limiting for all R2 uploads with exponential backoff
    _last_upload_time = 0
    _upload_lock = threading.Lock()
    _state_lock = threading.Lock()  # Lock for protecting shared state access
    RATE_LIMIT_SECONDS = 1.0
    _consecutive_failures = 0  # Track consecutive rate limit failures

    # Circuit breaker: after some failures within a minute, uploads stop for a minute
    _failure_times: list[float] = []
    _circuit_breaker_open = False
    _circuit_breaker_until = 0
    _circuit_breaker_threshold = 5  # Failures within a minute that open it
    _circuit_breaker_timeout = 60  # Seconds to wait before testing again

    @classmethod
    def _reset_config_cache(cls):
        """Reset configuration cache for testing purposes."""
        cls._config_checked = False
        cls._config_valid = False
        cls._s3_client = None

    @classmethod
    def _enforce_rate_limit(cls):
        """Enforce rate limit with exponential backoff and jitter."""
        import random

        with cls._upload_lock:
            current_time = time.time()
            time_since_last = current_time - cls._last_upload_time

            # Calculate delay with exponential backoff based on consecutive failures
            base_delay = cls.RATE_LIMIT_SECONDS
            with cls._state_lock:
                consecutive_failures = cls._consecutive_failures

            if consecutive_failures > 0:
                # Exponential backoff: 1s, 2s, 4s, 8s, 16s (max)
                backoff_delay = min(base_delay * (2**consecutive_failures), 16.0)
                # Add jitter to prevent synchronized retries
                jitter = random.uniform(0, 0.5)
                required_delay = backoff_delay + jitter
            else:
                required_delay = base_delay

            if time_since_last < required_delay:
                sleep_time = required_delay - time_since_last
                logger.debug(f"Rate limiting: sleeping {sleep_time:.2f}s before upload (failures: {consecutive_failures})")
                time.sleep(sleep_time)
            cls._last_upload_time = time.time()

    @classmethod
    def _check_configuration(cls):
        """Check R2 configuration once and cache result."""
        if cls._config_checked:
            return cls._config_valid

        cls._config_checked = True

        required_vars = [
            "R2_ACCOUNT_ID",
            "R2_ACCESS_KEY_ID",
            "R2_SECRET_ACCESS_KEY",
            "R2_BUCKET_NAME",
            "R2_ENDPOINT",
        ]
        missing_vars = [var for var in required_vars if not os.getenv(var)]

        if missing_vars:
            logger.info(f"R2 not configured (missing: {', '.join(missing_vars)}). Using original image URLs.")
            cls._config_valid = False
            return False

        cls._config_valid = True
        logger.info("R2 successfully configured")
        return True

    @classmethod
    def _get_s3_client(cls):
        """Get or create S3 client for R2"""
        if cls._s3_client is None:
            from botocore.config import Config

            # Configure timeouts and retries for better resilience
            config = Config(
                connect_timeout=10,  # 10 seconds to establish connection
                read_timeout=30,  # 30 seconds to read response
                max_pool_connections=5,  # Limit concurrent connections
                retries={
                    "max_attempts": 3,
                    "mode": "adaptive",
                },  # Retry up to 3 times  # Use adaptive retry mode for better handling
            )

            cls._s3_client = boto3.client(
                "s3",
                endpoint_url=os.getenv("R2_ENDPOINT"),
                aws_access_key_id=os.getenv("R2_ACCESS_KEY_ID"),
                aws_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY"),
                region_name="auto",  # R2 uses 'auto' region
                config=config,
            )
        return cls._s3_client

    @classmethod
    def is_configured(cls):
        """Check if R2 is properly configured."""
        return cls._check_configuration()

    @staticmethod
    def _generate_image_key(image_url: str, animal_name: str, organization_name: str = "unknown") -> str:
        """
        Generate unique image key for R2 storage using SHA-256.

        SECURITY UPGRADE: Replaced MD5 with SHA-256 to address cryptographic vulnerability.
        MD5 is susceptible to collision attacks which could lead to cache poisoning or
        unauthorized access to image resources.
        """
        # Use SHA-256 for cryptographic security (upgraded from MD5)
        url_hash = hashlib.sha256(image_url.encode()).hexdigest()[:8]
        safe_animal_name = animal_name.lower().replace(" ", "_").replace("-", "_")
        safe_org_name = organization_name.lower().replace(" ", "_").replace("-", "_")

        return f"rescue_dogs/{safe_org_name}/{safe_animal_name}_{url_hash}.jpg"

    @staticmethod
    def _build_custom_domain_url(key: str) -> str:
        """Build URL using custom domain"""
        custom_domain = os.getenv("R2_CUSTOM_DOMAIN", "").rstrip("/")
        if custom_domain:
            # Ensure custom domain has https:// protocol
            if not custom_domain.startswith(("http://", "https://")):
                custom_domain = f"https://{custom_domain}"
            return f"{custom_domain}/{key}"

        # Fallback to R2 endpoint if no custom domain
        endpoint = os.getenv("R2_ENDPOINT", "").rstrip("/")
        bucket_name = os.getenv("R2_BUCKET_NAME", "")
        return f"{endpoint}/{bucket_name}/{key}"

    @staticmethod
    def _is_r2_url(url: str) -> bool:
        """Check if URL is from R2 custom domain"""
        if not url:
            return False

        custom_domain = os.getenv("R2_CUSTOM_DOMAIN", "")
        if custom_domain and custom_domain in url:
            return True

        return False

    @classmethod
    def upload_image_from_url(cls, image_url: str, animal_name: str, organization_name: str = "unknown") -> tuple[str | None, bool]:
        """Store a photo and return (its R2 URL, True), or (image_url, False) when that failed."""
        photo = cls.upload_image_with_size(image_url, animal_name, organization_name)
        return (photo["url"], True) if photo else (image_url or None, False)

    @classmethod
    def prepare_for_parallel_uploads(cls) -> bool:
        """Check the configuration and create the client on the calling thread.

        Both are lazily initialised and neither is safe to initialise from
        several threads at once, so call this before starting a worker pool.
        """
        if not cls._check_configuration():
            return False
        cls._get_s3_client()
        return True

    @classmethod
    def upload_image_with_size(cls, image_url: str, animal_name: str, organization_name: str = "unknown") -> dict | None:
        """Store a dog's photo and return {"url", "original_url", "width", "height"}.

        The size is kept in the object's metadata, so checking a photo again
        (including one a quality floor rejected) costs one HEAD request, not a
        download. Returns None when the photo can't be fetched, read or stored;
        it never raises, so one bad photo can't stop a rescue's run.
        """
        if not image_url or not cls._check_configuration() or cls.is_circuit_breaker_open():
            return None
        try:
            return cls._store_image_with_size(image_url, animal_name, organization_name)
        except BotoCoreError as e:
            # R2 unreachable or timing out: worth retrying next run
            logger.warning(f"R2 connection error storing photo {image_url}: {e}")
            cls.track_upload_failure()
            return None
        except Exception as e:
            # Oversized or corrupt images and the like fail the same way every run,
            # so they are skipped rather than retried forever
            logger.warning(f"Unusable photo {image_url}: {e}")
            return UNUSABLE_PHOTO

    @classmethod
    def _store_image_with_size(cls, image_url: str, animal_name: str, organization_name: str) -> dict | None:
        image_key = cls._generate_image_key(image_url, animal_name, organization_name)
        bucket_name = os.getenv("R2_BUCKET_NAME")
        s3_client = cls._get_s3_client()
        r2_url = cls._build_custom_domain_url(image_key)

        already_stored = False
        metadata: dict = {}
        try:
            metadata = s3_client.head_object(Bucket=bucket_name, Key=image_key).get("Metadata", {})
            if metadata.get("width") and metadata.get("height"):
                cls.ensure_variants(s3_client, bucket_name, image_key)
                return {"url": r2_url, "original_url": image_url, "width": int(metadata["width"]), "height": int(metadata["height"])}
            # Stored before sizes were recorded: measure it, but
            # don't write the same key again (R2 allows one write per key a second)
            already_stored = True
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("404", "NoSuchKey"):
                logger.warning(f"Could not check existing image {image_key}: {e}")

        try:
            headers = {"User-Agent": "Mozilla/5.0 (compatible; RescueDogAggregator/1.0)"}
            response = requests.get(image_url, timeout=(10, 20), headers=headers)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if not any(t in content_type for t in ("image/jpeg", "image/jpg", "image/png", "image/webp")):
                logger.warning(f"Invalid content type for image {image_url}: {content_type}")
                return UNUSABLE_PHOTO

            with PILImage.open(BytesIO(response.content)) as img:
                width, height = _display_size(img)
            if already_stored:
                # Record the size on the existing object (a copy onto itself), so the
                # next check is one HEAD request even if this photo is never kept
                s3_client.copy_object(
                    Bucket=bucket_name,
                    Key=image_key,
                    CopySource={"Bucket": bucket_name, "Key": image_key},
                    MetadataDirective="REPLACE",
                    ContentType=content_type,
                    CacheControl="public, max-age=86400, s-maxage=604800",
                    Metadata={**metadata, "original_url": _ascii_url(image_url), "width": str(width), "height": str(height)},
                )
                cls.upload_variants(s3_client, bucket_name, image_key, response.content)
                return {"url": r2_url, "original_url": image_url, "width": width, "height": height}

            # R2 has no per-bucket write limit, only one write per second per
            # key, and every photo has its own key; uploads therefore
            # run in parallel and only back off after R2 has pushed back.
            if cls._consecutive_failures > 0:
                cls._enforce_rate_limit()
            s3_client.upload_fileobj(
                BytesIO(response.content),
                bucket_name,
                image_key,
                ExtraArgs={
                    "ContentType": content_type,
                    "CacheControl": "public, max-age=86400, s-maxage=604800",
                    "Metadata": {
                        "original_url": _ascii_url(image_url),
                        "width": str(width),
                        "height": str(height),
                    },
                },
            )
            cls.upload_variants(s3_client, bucket_name, image_key, response.content)
            cls.track_upload_success()
            return {"url": r2_url, "original_url": image_url, "width": width, "height": height}
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("SlowDown", "TooManyRequests", "RequestLimitExceeded"):
                with cls._state_lock:
                    cls._consecutive_failures = min(cls._consecutive_failures + 1, 5)
            logger.warning(f"Could not store photo {image_url}: {e}")
            cls.track_upload_failure()
            return None
        except UnidentifiedImageError as e:
            logger.warning(f"Photo is not a readable image {image_url}: {e}")
            return UNUSABLE_PHOTO
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            logger.warning(f"Could not fetch photo {image_url}: {e}")
            # A 4xx won't fix itself (dead link, removed photo); a 5xx might
            return UNUSABLE_PHOTO if status and 400 <= status < 500 and status != 429 else None
        except requests.exceptions.RequestException as e:
            logger.warning(f"Could not fetch photo {image_url}: {e}")
            return None

    @staticmethod
    def upload_variants(s3_client, bucket_name: str, image_key: str, image_bytes: bytes) -> bool:
        """Store the WebP variants of an original next to it (#761).

        Never raises: a photo without variants still has its original, which
        the frontend falls back to.
        """
        try:
            for width, data in make_variants(image_bytes).items():
                s3_client.put_object(
                    Bucket=bucket_name,
                    Key=variant_key(image_key, width),
                    Body=data,
                    ContentType=VARIANT_CONTENT_TYPE,
                    CacheControl=VARIANT_CACHE_CONTROL,
                )
            return True
        except Exception as e:
            logger.warning(f"Could not store image variants for {image_key}: {e}")
            return False

    @staticmethod
    def ensure_variants(s3_client, bucket_name: str, image_key: str) -> bool:
        """Create the variants of an original already on R2 if they are missing:
        one stored before variants existed, or whose variant upload failed.
        One HEAD when they exist. Never raises."""
        try:
            s3_client.head_object(Bucket=bucket_name, Key=variant_key(image_key, VARIANT_WIDTHS[-1]))
            return True
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") not in ("404", "NoSuchKey"):
                logger.warning(f"Could not check variants of {image_key}: {e}")
                return False
        except Exception as e:
            logger.warning(f"Could not check variants of {image_key}: {e}")
            return False
        try:
            body = s3_client.get_object(Bucket=bucket_name, Key=image_key)["Body"].read()
        except Exception as e:
            logger.warning(f"Could not read {image_key} to make its variants: {e}")
            return False
        return R2Service.upload_variants(s3_client, bucket_name, image_key, body)

    @staticmethod
    def get_optimized_url(r2_url: str, transformation_options: dict | None = None) -> str:
        """URL of the pre-generated variant closest to the requested width (#761).

        Cloudflare's on-demand transformations are not used: each one is
        billed. Height, fit, quality and gravity options are ignored; crops
        happen in CSS (object-fit). Non-R2 URLs and calls without a width
        return the URL unchanged.
        """
        if not r2_url or not R2Service._is_r2_url(r2_url):
            return r2_url

        width = (transformation_options or {}).get("width")
        custom_domain = os.getenv("R2_CUSTOM_DOMAIN", "").rstrip("/")
        if not width or not custom_domain:
            return r2_url

        if not custom_domain.startswith(("http://", "https://")):
            custom_domain = f"https://{custom_domain}"
        prefix = f"{custom_domain}/"
        if not r2_url.startswith(prefix):
            return r2_url

        key = r2_url[len(prefix) :]
        return f"{prefix}{variant_key(key, nearest_variant_width(int(width)))}"

    @classmethod
    def track_upload_success(cls):
        """A stored photo: back off one step less."""
        with cls._state_lock:
            cls._consecutive_failures = max(0, cls._consecutive_failures - 1)

    @classmethod
    def track_upload_failure(cls):
        """A photo R2 didn't take: enough of them within a minute open the circuit breaker."""
        with cls._state_lock:
            now = time.time()
            cls._failure_times = [t for t in cls._failure_times if t > now - 60] + [now]
            if len(cls._failure_times) >= cls._circuit_breaker_threshold:
                cls._circuit_breaker_open = True
                cls._circuit_breaker_until = now + cls._circuit_breaker_timeout
                logger.warning(f"Circuit breaker opened due to {len(cls._failure_times)} failures in 60s")

    @classmethod
    def is_circuit_breaker_open(cls) -> bool:
        """Check if circuit breaker is currently open."""
        with cls._state_lock:
            if cls._circuit_breaker_open:
                if time.time() > cls._circuit_breaker_until:
                    # Timeout expired, close circuit breaker
                    cls._circuit_breaker_open = False
                    logger.info("Circuit breaker closed after timeout")
                    return False
                return True
            return False
