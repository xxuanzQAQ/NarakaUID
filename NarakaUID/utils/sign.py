from __future__ import annotations

import time
import random
import hashlib
from typing import Final

ALPHABET: Final[str] = "AB45STUVWZEFGJ6CH01D237IXYPQRKLMN89"
APP_VERSION: Final[str] = "2.15.25"
OS_VERSION: Final[str] = "10.0.19045"
CHANNEL_HASH: Final[str] = "c904c400995a64112baa72df1f2fde0f979039ce2e6f08173e87ec9ef1895395"


def _md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _map_chars(text: str, alphabet: str) -> str:
    return "".join(alphabet[ord(char) % len(alphabet)] for char in text)


def _interleave(parts: list[str]) -> str:
    out: list[str] = []
    width = max(len(part) for part in parts)
    for index in range(width):
        for part in parts:
            if index < len(part):
                out.append(part[index])
    return "".join(out)


def _xtime(value: int) -> int:
    if value & 0x80:
        return ((value << 1) ^ 27) & 0xFF
    return (value << 1) & 0xFF


def _er(value: int) -> int:
    return _xtime(value) ^ value


def _gr(value: int) -> int:
    return _er(_xtime(value))


def _do(value: int) -> int:
    return _gr(_er(_xtime(value)))


def _ma(value: int) -> int:
    return _do(value) ^ _gr(value) ^ _er(value)


def _mix(codes: list[int]) -> list[int]:
    def at(index: int) -> int:
        return codes[index] if index < len(codes) else 0

    head = [
        _ma(at(0)) ^ _do(at(1)) ^ _gr(at(2)) ^ _er(at(3)),
        _er(at(0)) ^ _ma(at(1)) ^ _do(at(2)) ^ _gr(at(3)),
        _gr(at(0)) ^ _er(at(1)) ^ _ma(at(2)) ^ _do(at(3)),
        _do(at(0)) ^ _gr(at(1)) ^ _er(at(2)) ^ _ma(at(3)),
    ]
    return head + codes[4:]


def make_nonce(timestamp: int, random_value: float) -> str:
    return _md5(f"{timestamp}{random_value}").upper()


def make_hkey(pathname: str, timestamp: int, nonce: str) -> str:
    path = "/" + "/".join(part for part in pathname.split("/") if part) + "/"
    mixed = _interleave(
        [
            _map_chars(str(timestamp), ALPHABET[:-2]),
            _map_chars(path, ALPHABET),
            _map_chars(nonce, ALPHABET),
        ]
    )[:20]
    digest = _md5(mixed)
    tail = sum(_mix([ord(char) for char in digest[-6:]])) % 100
    return f"{_map_chars(digest[:5], ALPHABET[:-4])}{tail:02d}"


def common_params(
    pathname: str,
    *,
    heybox_id: str = "",
    device_id: str = "",
    extension_package: str = "",
) -> dict[str, str]:
    timestamp = int(time.time())
    nonce = make_nonce(timestamp, random.random())
    params: dict[str, str] = {
        "x_app": "heybox_pc_v2",
        "x_client_type": "pc",
        "client_bit": "64",
        "x_os_type": "Windows",
        "os_type": "Windows",
        "version": APP_VERSION,
        "exe_version": APP_VERSION,
        "x_client_version": APP_VERSION,
        "os_version": OS_VERSION,
        "device_id": device_id,
        "heybox_id": heybox_id,
        "channel": "default",
        "channel_hash": CHANNEL_HASH,
        "x_lang": "zh-Hans",
        "hkey": make_hkey(pathname, timestamp + 1, nonce),
        "_time": str(timestamp),
        "nonce": nonce,
    }
    if extension_package:
        params["x_extension_package"] = extension_package
    return params
