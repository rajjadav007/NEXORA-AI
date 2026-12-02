"""
Web Push Notification Service (RFC 8291 aes128gcm + RFC 8292 VAPID ES256)
Phase 7 | Feature 47: Built on cryptography + httpx (zero external paid APIs).
"""

import base64
import json
import logging
import os
import struct
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings

logger = logging.getLogger(__name__)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def generate_vapid_keypair() -> Tuple[str, str]:
    """Generate a fresh ECDSA P-256 VAPID (public_key_b64url, private_key_b64url) pair."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    priv_num = private_key.private_numbers().private_value
    priv_bytes = priv_num.to_bytes(32, "big")
    pub_bytes = private_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    return _b64url_encode(pub_bytes), _b64url_encode(priv_bytes)


def _load_vapid_private_key(priv_b64url: str) -> ec.EllipticCurvePrivateKey:
    raw = _b64url_decode(priv_b64url)
    priv_int = int.from_bytes(raw, "big")
    return ec.derive_private_key(priv_int, ec.SECP256R1())


def build_vapid_headers(
    endpoint: str,
    vapid_public_key: str,
    vapid_private_key: str,
    subject: str,
) -> Dict[str, str]:
    """Build RFC 8292 VAPID Authorization and Crypto-Key headers."""
    parsed = urlparse(endpoint)
    aud = f"{parsed.scheme}://{parsed.netloc}"
    now = int(time.time())
    header = _b64url_encode(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = _b64url_encode(
        json.dumps({"aud": aud, "exp": now + 12 * 3600, "sub": subject}, separators=(",", ":")).encode()
    )
    signing_input = f"{header}.{claims}".encode("ascii")

    key = _load_vapid_private_key(vapid_private_key)
    der_sig = key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_sig)
    raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    jwt_token = f"{header}.{claims}.{_b64url_encode(raw_sig)}"

    return {
        "Authorization": f"vapid t={jwt_token}, k={vapid_public_key}",
    }


def encrypt_webpush_payload(
    payload_bytes: bytes,
    p256dh_b64url: str,
    auth_b64url: str,
) -> bytes:
    """Encrypt Web Push payload using RFC 8291 (aes128gcm content encoding)."""
    ua_pub_bytes = _b64url_decode(p256dh_b64url)
    ua_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub_bytes)
    auth_secret = _b64url_decode(auth_b64url)

    as_priv = ec.generate_private_key(ec.SECP256R1())
    as_pub_bytes = as_priv.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    shared_secret = as_priv.exchange(ec.ECDH(), ua_pub)

    # RFC 8291 Section 3.3
    key_info = b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes
    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=key_info,
    ).derive(shared_secret)

    salt = os.urandom(16)
    cek = HKDF(
        algorithm=hashes.SHA256(),
        length=16,
        salt=salt,
        info=b"Content-Encoding: aes128gcm\x00",
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(),
        length=12,
        salt=salt,
        info=b"Content-Encoding: nonce\x00",
    ).derive(ikm)

    # Pad delimiter 0x02 (last record)
    padded = payload_bytes + b"\x02"
    ciphertext = AESGCM(cek).encrypt(nonce, padded, None)

    # aes128gcm header: salt (16) || rs (4, uint32 BE) || idlen (1) || keyid (65)
    rs = 4096
    header = salt + struct.pack(">IB", rs, len(as_pub_bytes)) + as_pub_bytes
    return header + ciphertext


@dataclass
class PushSendResult:
    success: bool
    status: str  # sent | failed
    status_code: Optional[int] = None
    expired: bool = False
    transient: bool = False
    error: Optional[str] = None
    provider_response: Dict[str, Any] = field(default_factory=dict)


class WebPushService:
    """Sends encrypted Web Push messages using VAPID credentials from environment."""

    def __init__(
        self,
        vapid_public_key: Optional[str] = None,
        vapid_private_key: Optional[str] = None,
        vapid_subject: Optional[str] = None,
    ):
        self.vapid_public_key = (
            vapid_public_key if vapid_public_key is not None else settings.VAPID_PUBLIC_KEY
        ).strip()
        self.vapid_private_key = (
            vapid_private_key if vapid_private_key is not None else settings.VAPID_PRIVATE_KEY
        ).strip()
        self.vapid_subject = (
            vapid_subject if vapid_subject is not None else settings.VAPID_SUBJECT
        ).strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)

    def send_push(
        self,
        endpoint: str,
        p256dh: str,
        auth: str,
        payload: Dict[str, Any],
    ) -> PushSendResult:
        if not self.is_configured:
            return PushSendResult(
                success=False,
                status="failed",
                error="VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY not configured.",
                transient=False,
            )

        try:
            body_bytes = encrypt_webpush_payload(
                json.dumps(payload).encode("utf-8"),
                p256dh_b64url=p256dh,
                auth_b64url=auth,
            )
            vapid_headers = build_vapid_headers(
                endpoint=endpoint,
                vapid_public_key=self.vapid_public_key,
                vapid_private_key=self.vapid_private_key,
                subject=self.vapid_subject,
            )
        except Exception as exc:
            return PushSendResult(
                success=False,
                status="failed",
                expired=False,
                transient=False,
                error=f"Invalid subscription keys or VAPID config: {exc}",
            )

        headers = {
            **vapid_headers,
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": "86400",
        }

        try:
            is_local = urlparse(endpoint).hostname in ("127.0.0.1", "localhost")
            with httpx.Client(timeout=15.0, trust_env=not is_local) as client:
                resp = client.post(endpoint, content=body_bytes, headers=headers)

            if 200 <= resp.status_code < 300:
                return PushSendResult(
                    success=True,
                    status="sent",
                    status_code=resp.status_code,
                    provider_response={"status_code": resp.status_code},
                )
            if resp.status_code in (404, 410):
                return PushSendResult(
                    success=False,
                    status="failed",
                    status_code=resp.status_code,
                    expired=True,
                    transient=False,
                    error=f"Push subscription expired or gone ({resp.status_code}).",
                )
            transient = resp.status_code >= 500 or resp.status_code == 429
            return PushSendResult(
                success=False,
                status="failed",
                status_code=resp.status_code,
                transient=transient,
                error=f"Push service returned HTTP {resp.status_code}.",
            )
        except (httpx.ConnectError, httpx.TimeoutException, OSError) as exc:
            return PushSendResult(
                success=False,
                status="failed",
                transient=True,
                error=str(exc),
            )


web_push_service = WebPushService()
