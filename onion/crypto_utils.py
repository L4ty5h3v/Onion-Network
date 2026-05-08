import base64
import json
import os
from typing import Any, Dict, Optional, Tuple

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(data: str) -> bytes:
    return base64.b64decode(data.encode("ascii"))


def read_b64_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


def load_private_key_from_b64(value: str) -> X25519PrivateKey:
    return X25519PrivateKey.from_private_bytes(b64d(value))


def load_public_key_from_b64(value: str) -> X25519PublicKey:
    return X25519PublicKey.from_public_bytes(b64d(value))


def dump_private_key_b64(private_key: X25519PrivateKey) -> str:
    return b64e(
        private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )


def dump_public_key_b64(public_key: X25519PublicKey) -> str:
    return b64e(
        public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
    )


def generate_keypair_b64() -> Tuple[str, str]:
    private = X25519PrivateKey.generate()
    public = private.public_key()
    return dump_private_key_b64(private), dump_public_key_b64(public)


def derive_shared_key(
    private_key: X25519PrivateKey,
    peer_public_key: X25519PublicKey,
    context: bytes,
    salt: Optional[bytes] = None,
) -> bytes:
    shared = private_key.exchange(peer_public_key)
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=context,
    ).derive(shared)


def encrypt_json(key: bytes, payload: Dict[str, Any]) -> Dict[str, str]:
    nonce = os.urandom(12)
    pt = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, pt, None)
    return {
        "nonce": b64e(nonce),
        "ciphertext": b64e(ct),
    }


def decrypt_json(key: bytes, nonce_b64: str, ciphertext_b64: str) -> Dict[str, Any]:
    nonce = b64d(nonce_b64)
    ciphertext = b64d(ciphertext_b64)
    pt = AESGCM(key).decrypt(nonce, ciphertext, None)
    return json.loads(pt.decode("utf-8"))
