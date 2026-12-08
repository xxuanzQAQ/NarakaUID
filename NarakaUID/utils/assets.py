from __future__ import annotations

import asyncio
import hashlib
from io import BytesIO
from typing import Final
from pathlib import Path
from weakref import WeakValueDictionary
from functools import lru_cache
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from PIL import Image

from gsuid_core.pool import to_thread
from gsuid_core.logger import logger
from gsuid_core.server import on_core_shutdown

from .resource.RESOURCE_PATH import ASSET_PATH, BASE_ASSET_PATH

ALLOWED_HOSTS: Final[frozenset[str]] = frozenset(
    {
        "imgheybox.max-c.com",
        "imgheybox1.max-c.com",
        "imgheybox2.max-c.com",
        "cdn.max-c.com",
        "cdn.cloudflare.steamstatic.com",
    }
)
ALLOWED_SUFFIX: Final[frozenset[str]] = frozenset({".png", ".jpg", ".jpeg", ".webp"})
CONTENT_SUFFIX: Final[dict[str, str]] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
}
MAX_BYTES: Final[int] = 8 * 1024 * 1024
MAX_FILES: Final[int] = 400
PRUNE_EVERY: Final[int] = 32

KEY_ART_URL: Final[str] = "https://cdn.cloudflare.steamstatic.com/steam/apps/1203220/library_hero.jpg"
LOGO_URL: Final[str] = "https://cdn.cloudflare.steamstatic.com/steam/apps/1203220/logo.png"

_CLIENT: httpx.AsyncClient | None = None
_LOCKS: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
_WRITES: int = 0


@dataclass(frozen=True)
class BaseArt:
    backdrop: Image.Image | None
    logo: Image.Image | None


def get_image_client() -> httpx.AsyncClient:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(20.0),
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
            follow_redirects=True,
            headers={"Accept": "image/*"},
        )
    return _CLIENT


@on_core_shutdown
async def _close_image_client() -> None:
    global _CLIENT
    if _CLIENT is not None:
        await _CLIENT.aclose()
        _CLIENT = None


def _dir_of(kind: str) -> Path:
    if kind == "base":
        return BASE_ASSET_PATH
    return ASSET_PATH / kind


def _suffix_of(url: str, content_type: str) -> str:
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime in CONTENT_SUFFIX:
        return CONTENT_SUFFIX[mime]
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in ALLOWED_SUFFIX:
        return suffix
    return ".png"


def _target_of(url: str, kind: str, suffix: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
    return _dir_of(kind) / f"{digest}{suffix}"


@to_thread
def _cached(url: str, kind: str) -> Path | None:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
    for candidate in _dir_of(kind).glob(f"{digest}.*"):
        if candidate.suffix in ALLOWED_SUFFIX:
            return candidate
    return None


@to_thread
def _store(data: bytes, target: Path) -> None:
    with Image.open(BytesIO(data)) as probe:
        probe.load()
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f"{target.name}.part")
    temp.write_bytes(data)
    temp.replace(target)


@lru_cache(maxsize=32)
def _load(path: str) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGBA")


@to_thread
def _load_image(path: str) -> Image.Image:
    return _load(path)


@to_thread
def _prune() -> None:
    if not ASSET_PATH.exists():
        return
    files = [item for item in ASSET_PATH.rglob("*") if item.is_file()]
    if len(files) <= MAX_FILES:
        return
    files.sort(key=lambda item: item.stat().st_mtime)
    for item in files[: len(files) - MAX_FILES]:
        item.unlink(missing_ok=True)


async def _download(url: str, kind: str) -> Path | None:
    global _WRITES
    host = (urlparse(url).hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        logger.warning(f"[NarakaUID] 拒绝非白名单素材域名：{host}")
        return None
    client = get_image_client()
    chunks: list[bytes] = []
    size = 0
    suffix = ".png"
    try:
        async with client.stream("GET", url) as response:
            if response.status_code != 200:
                logger.warning(f"[NarakaUID] 素材下载失败 HTTP {response.status_code}：{url}")
                return None
            suffix = _suffix_of(url, response.headers.get("content-type", ""))
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    logger.warning(f"[NarakaUID] 素材超出体积上限：{url}")
                    return None
                chunks.append(chunk)
    except httpx.HTTPError as exc:
        logger.warning(f"[NarakaUID] 素材下载异常 {type(exc).__name__}：{url}")
        return None
    target = _target_of(url, kind, suffix)
    if target.exists():
        return target
    await _store(b"".join(chunks), target)
    _WRITES += 1
    if _WRITES % PRUNE_EVERY == 0:
        await _prune()
    return target


async def fetch(url: str, kind: str = "icon") -> Image.Image | None:
    if not url:
        return None
    target = await _cached(url, kind)
    if target is None:
        lock = _LOCKS.get(url)
        if lock is None:
            lock = asyncio.Lock()
            _LOCKS[url] = lock
        async with lock:
            target = await _download(url, kind)
    if target is None:
        return None
    return await _load_image(str(target))


async def fetch_many(urls: list[str], kind: str = "icon") -> list[Image.Image | None]:
    return list(await asyncio.gather(*(fetch(url, kind) for url in urls)))


async def base_art() -> BaseArt:
    backdrop, logo = await asyncio.gather(
        fetch(KEY_ART_URL, "base"),
        fetch(LOGO_URL, "base"),
    )
    return BaseArt(backdrop=backdrop, logo=logo)
