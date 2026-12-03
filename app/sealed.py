"""Seal app events so that only the pipeline can read them (D-035).

The app needs READ VOLUME on its event inbox to write files there (Unity Catalog, D-032), so anything it
runs, Genie's SQL included, could read those files. Sealing makes that harmless: each event is encrypted with
a public key that ships with the app, and only the pipeline's service principal can read the private key (a
Databricks secret). The app can write events but never read them back.

Each file gets a fresh AES-256-GCM key; that key is wrapped with RSA-OAEP (SHA-256) for the public key. A
tampered file fails to open (GCM authenticates it) rather than giving wrong data.
"""

from __future__ import annotations

import base64
import json
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FORMAT = "sealed-event-v1"
ASSOCIATED_DATA = FORMAT.encode("ascii")  # binds the ciphertext to this format
OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


class SealError(Exception):
    """A sealed file could not be opened: wrong key, tampered, or not a sealed file."""


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def new_key_pair(bits: int = 3072) -> tuple[bytes, bytes]:
    """(private key PEM, public key PEM). The private key goes into a Databricks secret, never into git."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private_pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem, public_pem


def seal(data: bytes, public_key_pem: bytes) -> bytes:
    """Encrypt data for the holder of the private key. The result is a small JSON document."""
    public_key = serialization.load_pem_public_key(public_key_pem)
    content_key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    ciphertext = AESGCM(content_key).encrypt(nonce, data, ASSOCIATED_DATA)
    wrapped = public_key.encrypt(content_key, OAEP)
    document = {"format": FORMAT, "key": _b64(wrapped), "nonce": _b64(nonce), "data": _b64(ciphertext)}
    return json.dumps(document, sort_keys=True).encode("ascii")


def open_sealed(blob: bytes, private_key_pem: bytes) -> bytes:
    """The original data, or SealError."""
    try:
        document = json.loads(blob)
        if document.get("format") != FORMAT:
            raise SealError(f"not a {FORMAT} file")
        private_key = serialization.load_pem_private_key(private_key_pem, password=None)
        content_key = private_key.decrypt(base64.b64decode(document["key"]), OAEP)
        return AESGCM(content_key).decrypt(
            base64.b64decode(document["nonce"]), base64.b64decode(document["data"]), ASSOCIATED_DATA
        )
    except SealError:
        raise
    except Exception as exc:  # noqa: BLE001 - every way of failing to open means the same thing
        raise SealError(f"cannot open sealed file: {type(exc).__name__}") from exc
