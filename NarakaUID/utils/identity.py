from __future__ import annotations

import os
import json
import time
import uuid
import random
from typing import Final
from dataclasses import dataclass

from gsuid_core.logger import logger

from .resource.RESOURCE_PATH import MAIN_PATH

CONFIG_PATH = MAIN_PATH / "identity.json"

RATE_LIMIT_KEYWORDS: Final[tuple[str, ...]] = (
    "频繁",
    "过快",
    "请求太",
    "too many",
    "rate limit",
    "ratelimit",
)
COOLDOWN_BASE: Final[float] = 30.0
COOLDOWN_MAX: Final[float] = 900.0
POOL_SIZE: Final[int] = 1

_ENV_DEVICES: Final[str] = "NARAKA_DEVICE_IDS"
_ENV_PROXIES: Final[str] = "NARAKA_PROXIES"


def is_rate_limited(text: str) -> bool:
    """服务端限流的实际表现：HTTP 200 + status!=ok + msg 里带"频繁"。
    另外兜住 429 明示与英文表述。"""
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in RATE_LIMIT_KEYWORDS)


@dataclass(frozen=True)
class Identity:
    """一条可替换的"身份"：device_id + 出口代理。

    device_id 不参与 hkey 签名（sign.make_hkey 只用 pathname / timestamp / nonce），
    所以换 device_id 不需要重算签名，可以在请求层直接替换，服务端无法从签名侧察觉。
    """

    device_id: str
    proxy: str | None = None

    @property
    def key(self) -> str:
        return f"{self.device_id}|{self.proxy or 'direct'}"

    @property
    def short(self) -> str:
        return f"{self.device_id[:8]}…@{_proxy_label(self.proxy)}"

    @property
    def dim(self) -> str:
        return "device+ip" if self.proxy else "device"


def _proxy_label(proxy: str | None) -> str:
    if not proxy:
        return "direct"
    tail = proxy.rsplit("@", 1)[-1]
    return tail.replace("http://", "").replace("https://", "").replace("socks5://", "")


class IdentityPool:
    """device_id 与出口代理两个**正交维度**的身份池。

    服务端到底按 ip 限、按 device 限、还是两者组合限，是黑盒。
    所以这里不赌单一维度，而是：
      1) 命中限流 → 给当前身份打一次 strike，指数退避冷却（30s → 60s → ... → 900s 封顶）；
      2) 轮换时**交替只换一个维度**（这次只换 device、下次只换 ip），
         单维可控就能依次把敏感维度试出来，不会因为整对都换掉而始终看不清是哪一维在拦；
      3) 全池都在冷却 → 取最早解封的那一个，并给出需要等待的秒数。
    """

    def __init__(
        self,
        devices: list[str] | None = None,
        proxies: list[str | None] | None = None,
        *,
        cooldown_base: float = COOLDOWN_BASE,
        cooldown_max: float = COOLDOWN_MAX,
        pool_size: int = POOL_SIZE,
    ) -> None:
        devices = [item.strip() for item in (devices or []) if item and item.strip()]
        proxies = [item.strip() for item in (proxies or []) if item and item.strip()] or [None]
        if not devices:
            devices = [uuid.uuid4().hex]
        while len(devices) < max(1, pool_size):
            devices.append(uuid.uuid4().hex)

        self.devices: list[str] = devices
        self.proxies: list[str | None] = proxies
        self.cooldown_base = cooldown_base
        self.cooldown_max = cooldown_max

        self._di = 0
        self._pi = 0
        self._flip = 0
        self._strikes: dict[str, int] = {}
        self._blocked: dict[str, float] = {}
        self._hits: dict[str, int] = {}

    # ------------------------------------------------------------------ 状态
    def current(self) -> Identity:
        return Identity(self.devices[self._di], self.proxies[self._pi])

    def blocked_until(self, ident: Identity) -> float:
        return self._blocked.get(ident.key, 0.0)

    def available(self, ident: Identity) -> bool:
        return time.monotonic() >= self.blocked_until(ident)

    def wait_hint(self, ident: Identity | None = None) -> float:
        target = ident or self.current()
        return max(0.0, self.blocked_until(target) - time.monotonic())

    def strikes(self, ident: Identity) -> int:
        return self._strikes.get(ident.key, 0)

    def penalize(self, ident: Identity) -> float:
        count = self._strikes.get(ident.key, 0) + 1
        self._strikes[ident.key] = count
        delay = min(self.cooldown_base * (2 ** (count - 1)), self.cooldown_max)
        delay *= random.uniform(0.85, 1.15)
        self._blocked[ident.key] = time.monotonic() + delay
        self._hits[ident.key] = self._hits.get(ident.key, 0) + 1
        return delay

    def reward(self, ident: Identity) -> None:
        """请求成功就把历史 strike 削一层，避免一次网络抖动永久废掉一个身份。"""
        count = self._strikes.get(ident.key, 0)
        if not count:
            self._blocked.pop(ident.key, None)
            return
        if count == 1:
            self._strikes.pop(ident.key, None)
            self._blocked.pop(ident.key, None)
        else:
            self._strikes[ident.key] = count - 1
            self._blocked[ident.key] = time.monotonic() + min(
                self.cooldown_base * (2 ** (count - 2)), self.cooldown_max
            ) * 0.5

    # ------------------------------------------------------------------ 轮换
    def _step(self) -> None:
        device_count = len(self.devices)
        proxy_count = len(self.proxies)
        if device_count > 1 and proxy_count > 1:
            if self._flip % 2 == 0:
                self._di = (self._di + 1) % device_count
            else:
                self._pi = (self._pi + 1) % proxy_count
            self._flip += 1
        elif device_count > 1:
            self._di = (self._di + 1) % device_count
        elif proxy_count > 1:
            self._pi = (self._pi + 1) % proxy_count

    def rotate(self, *, penalize: bool = True) -> tuple[Identity, float]:
        """命中限流（或代理失效）后换身份。返回 (新身份, 旧身份的冷却秒数)。"""
        old = self.current()
        delay = self.penalize(old) if penalize else 0.0
        total = len(self.devices) * len(self.proxies)
        if total == 1:
            return old, delay
        for _ in range(total - 1):
            self._step()
            cand = self.current()
            if cand.key != old.key and self.available(cand):
                return cand, delay
        # 全池冷却：取最早解封的那个
        best = min(
            (Identity(device, proxy) for device in self.devices for proxy in self.proxies),
            key=self.blocked_until,
        )
        self._di = self.devices.index(best.device_id)
        self._pi = self.proxies.index(best.proxy)
        return best, delay

    # ------------------------------------------------------------------ 诊断
    def snapshot(self) -> list[dict[str, object]]:
        now = time.monotonic()
        rows: list[dict[str, object]] = []
        for device in self.devices:
            for proxy in self.proxies:
                ident = Identity(device, proxy)
                rows.append(
                    {
                        "identity": ident.short,
                        "dim": ident.dim,
                        "strikes": self.strikes(ident),
                        "hits": self._hits.get(ident.key, 0),
                        "cooldown": round(max(0.0, self.blocked_until(ident) - now), 1),
                    }
                )
        return rows


# ---------------------------------------------------------------------- 账号池
@dataclass(frozen=True)
class Account:
    heybox_id: str
    cookies: dict[str, str]

    @property
    def label(self) -> str:
        return f"acct:{self.heybox_id or '?'}"


class AccountPool:
    """多账号轮换。实测结论：小黑盒的"操作频繁"是**账号级**风控 ——
    只换 device_id 完全不生效，所以要绕开写操作配额，只能换登录态。

    账号从 identity.json 的 accounts 数组读取（手工填 heybox_id + cookies），
    没有配置时退化为只用插件自己的 session.json，行为与原来一致。
    """

    def __init__(self, accounts: list[Account] | None = None) -> None:
        self.accounts: list[Account] = accounts or []
        self._index = 0
        self._cool: dict[str, float] = {}
        self._penalty: float = COOLDOWN_MAX

    def __bool__(self) -> bool:
        return bool(self.accounts)

    def current(self) -> Account | None:
        if not self.accounts:
            return None
        for _ in range(len(self.accounts)):
            account = self.accounts[self._index]
            if time.monotonic() >= self._cool.get(account.heybox_id, 0.0):
                return account
            self._index = (self._index + 1) % len(self.accounts)
        return None

    def penalize(self, account: Account) -> float:
        delay = self._penalty * random.uniform(0.9, 1.1)
        self._cool[account.heybox_id] = time.monotonic() + delay
        self._penalty = min(self._penalty * 2, COOLDOWN_MAX * 4)
        self._index = (self._index + 1) % len(self.accounts)
        return delay

    def rotate(self, account: Account | None = None) -> Account | None:
        target = account or self.current()
        if target is not None:
            self.penalize(target)
        return self.current()

    def reward(self) -> None:
        self._penalty = max(self._penalty / 2, COOLDOWN_BASE)
def _split(raw: str) -> list[str]:
    return [item.strip() for item in raw.replace(";", ",").replace("\n", ",").split(",") if item.strip()]


def _load_file() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(f"[NarakaUID] identity.json 解析失败，已忽略：{exc}")
        return {}
    return data if isinstance(data, dict) else {}


def build_pool(*, seed_device: str = "") -> IdentityPool:
    data = _load_file()
    devices = _split(os.getenv(_ENV_DEVICES, "")) or [str(item) for item in data.get("device_ids") or [] if item]
    proxies = _split(os.getenv(_ENV_PROXIES, "")) or [str(item) for item in data.get("proxies") or [] if item]
    if seed_device and seed_device not in devices:
        devices.insert(0, seed_device)
    return IdentityPool(
        devices,
        proxies,
        cooldown_base=float(data.get("cooldown_base") or COOLDOWN_BASE),
        cooldown_max=float(data.get("cooldown_max") or COOLDOWN_MAX),
        pool_size=int(data.get("pool_size") or POOL_SIZE),
    )


def build_accounts() -> AccountPool:
    data = _load_file()
    accounts: list[Account] = []
    for item in data.get("accounts") or []:
        if not isinstance(item, dict):
            continue
        heybox_id = str(item.get("heybox_id") or "").strip()
        cookies = {str(name): str(value) for name, value in (item.get("cookies") or {}).items()}
        if heybox_id and cookies:
            accounts.append(Account(heybox_id=heybox_id, cookies=cookies))
    return AccountPool(accounts)


_POOL: IdentityPool | None = None
_ACCOUNTS: AccountPool | None = None


def pool() -> IdentityPool:
    global _POOL
    if _POOL is None:
        _POOL = build_pool()
    return _POOL


def accounts() -> AccountPool:
    global _ACCOUNTS
    if _ACCOUNTS is None:
        _ACCOUNTS = build_accounts()
    return _ACCOUNTS


def reload_pool(*, seed_device: str = "") -> IdentityPool:
    global _POOL, _ACCOUNTS
    _POOL = build_pool(seed_device=seed_device)
    _ACCOUNTS = build_accounts()
    logger.info(
        f"[NarakaUID] 身份池已加载：device×{len(_POOL.devices)} proxy×{len(_POOL.proxies)} "
        f"账号×{len(_ACCOUNTS.accounts)}"
    )
    return _POOL
