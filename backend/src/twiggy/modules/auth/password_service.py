"""Password hashing using Argon2 via pwdlib with async threadpool helpers."""

import asyncio

from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2."""
    return _password_hash.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    return _password_hash.verify(plain_password, password_hash)


async def hash_password_async(plain_password: str) -> str:
    """Offload CPU-bound Argon2 hashing so the asyncio event loop stays responsive."""
    return await asyncio.to_thread(hash_password, plain_password)


async def verify_password_async(plain_password: str, password_hash: str) -> bool:
    """Offload CPU-bound Argon2 verification so the asyncio event loop stays responsive."""
    return await asyncio.to_thread(verify_password, plain_password, password_hash)
