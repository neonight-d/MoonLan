"""Layer-0 secret loading and masking for MoonLan (v0.8.21).

Strictly stdlib-only so every module can import it without cycles.
"""

from __future__ import annotations

import hmac
import os
import stat

MAX_SECRET_BYTES = 4096
MIN_SNMPV3_KEY_BYTES = 8
_MASK = "***"


class SecretConfigError(ValueError):
    """Configuration error for a secret reference; never includes the secret."""


class SecretValue:
    """Immutable, hashable container that masks its value in string output."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        if not isinstance(value, str):
            raise TypeError("SecretValue requires a string")
        object.__setattr__(self, "_value", value)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("SecretValue is immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("SecretValue is immutable")

    def get(self) -> str:
        """Return the underlying secret value."""
        return self._value

    def __repr__(self) -> str:
        return _MASK

    def __str__(self) -> str:
        return _MASK

    def __format__(self, spec: str = "") -> str:
        return _MASK

    def __eq__(self, other: object) -> bool:
        if isinstance(other, SecretValue):
            return hmac.compare_digest(
                self._value.encode("utf-8", errors="surrogatepass"),
                other._value.encode("utf-8", errors="surrogatepass"),
            )
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._value)

    def __bool__(self) -> bool:
        return bool(self._value)


def _read_secret_file(path: str, label: str, max_bytes: int) -> str:
    if max_bytes < 1:
        raise ValueError("max_bytes must be positive")
    try:
        st = os.stat(path)
    except OSError as exc:
        raise SecretConfigError(
            f"{label}: cannot stat {path}: {exc.strerror or exc}"
        ) from None
    if not stat.S_ISREG(st.st_mode):
        raise SecretConfigError(f"{label}: {path} is not a regular file")
    if os.name == "posix" and (st.st_mode & 0o077) != 0:
        raise SecretConfigError(
            f"{label}: {path} mode {stat.S_IMODE(st.st_mode):04o} is too open "
            "(must be 0600 or stricter)"
        )
    if st.st_size > max_bytes:
        raise SecretConfigError(
            f"{label}: {path} exceeds maximum size of {max_bytes} bytes"
        )
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise SecretConfigError(
            f"{label}: cannot read {path}: {exc.strerror or exc}"
        ) from None
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode):
            raise SecretConfigError(f"{label}: {path} is not a regular file")
        if os.name == "posix" and (fst.st_mode & 0o077) != 0:
            raise SecretConfigError(
                f"{label}: {path} mode {stat.S_IMODE(fst.st_mode):04o} is "
                "too open (must be 0600 or stricter)"
            )
        with os.fdopen(fd, "rb") as fh:
            fd = -1
            raw = fh.read(max_bytes + 1)
    except SecretConfigError:
        raise
    except OSError as exc:
        raise SecretConfigError(
            f"{label}: cannot read {path}: {exc.strerror or exc}"
        ) from None
    finally:
        if fd != -1:
            os.close(fd)
    if len(raw) > max_bytes:
        raise SecretConfigError(
            f"{label}: {path} exceeds maximum size of {max_bytes} bytes"
        )
    try:
        return raw.decode("utf-8").rstrip("\r\n")
    except UnicodeDecodeError:
        raise SecretConfigError(f"{label}: {path} is not valid UTF-8") from None


def load_secret_ref(
    file_path: str | os.PathLike | None,
    env_var: str | None,
    label: str,
    *,
    min_bytes: int = MIN_SNMPV3_KEY_BYTES,
    max_bytes: int = MAX_SECRET_BYTES,
) -> SecretValue:
    """Load and validate a secret from a file path or environment variable."""
    file_str = os.fsdecode(file_path).strip() if file_path is not None else ""
    env_str = str(env_var).strip() if env_var is not None else ""

    if file_str and env_str:
        raise SecretConfigError(
            f"{label}: specify either *_file or *_env, not both"
        )
    if not file_str and not env_str:
        raise SecretConfigError(f"{label}: secret source is required")

    if file_str:
        text = _read_secret_file(file_str, label, max_bytes)
    else:
        if env_str not in os.environ:
            raise SecretConfigError(
                f"{label}: environment variable {env_str} is not set"
            )
        text = os.environ[env_str].rstrip("\r\n")

    try:
        encoded = text.encode("utf-8")
    except UnicodeEncodeError:
        raise SecretConfigError(
            f"{label}: secret is not valid UTF-8"
        ) from None
    if len(encoded) > max_bytes:
        raise SecretConfigError(
            f"{label}: secret exceeds maximum size of {max_bytes} bytes"
        )
    if not encoded:
        raise SecretConfigError(f"{label}: secret is empty")
    if len(encoded) < min_bytes:
        raise SecretConfigError(
            f"{label}: secret must be at least {min_bytes} UTF-8 bytes"
        )
    return SecretValue(text)
