from __future__ import annotations

import re
import time
import asyncio
from typing import Final, TypeVar
from dataclasses import field, dataclass

import httpx
from pydantic import ValidationError

from gsuid_core.logger import logger
from gsuid_core.server import on_core_shutdown

from .sign import common_params
from .cache import TTLCache
from .models import (
    Response,
    HomeResult,
    HomeResponse,
    CertifyResult,
    FriendsResult,
    QrStateResult,
    HeroListResult,
    QrCreateResult,
    BasicInfoResult,
    CertifyResponse,
    FriendsResponse,
    HeroTrendResult,
    MatchListResult,
    OperationResult,
    QrStateResponse,
    FollowListResult,
    HeroListResponse,
    QrCreateResponse,
    BasicInfoResponse,
    HeroTrendResponse,
    MatchDetailResult,
    MatchListResponse,
    OperationResponse,
    FollowListResponse,
    LeaderboardsResult,
    HeroStatisticResult,
    MatchDetailResponse,
    RecentMatchesResult,
    LeaderboardsResponse,
    HeroStatisticResponse,
    RecentMatchesResponse,
    WeaponStatisticResult,
    HeroLeaderboardsResult,
    WeaponStatisticResponse,
    HeroLeaderboardsResponse,
)

BASE_URL: Final[str] = "https://api.xiaoheihe.cn"
USER_AGENT: Final[str] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "HeyboxDesktop/2.15.25 Chrome/130.0.0.0 Safari/537.36"
)
FOLLOW_PACKAGE: Final[str] = "ai-desktop.naraka-follow"
DEFAULT_SERVER: Final[str] = "163"
REQUEST_TIMEOUT: Final[float] = 20.0
CACHE_TTL: Final[float] = 60.0
CACHE_SIZE: Final[int] = 256
MAX_CONCURRENCY: Final[int] = 4
ROLE_ID_PATTERN: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9]{15,}")
RATE_LIMIT_KEYWORD: Final[str] = "频繁"
WRITE_INTERVAL: Final[float] = 2.0

T = TypeVar("T", bound=Response)

_CLIENT: httpx.AsyncClient | None = None
_SEMAPHORE = asyncio.Semaphore(MAX_CONCURRENCY)
_CACHE: TTLCache[str] = TTLCache(maxsize=CACHE_SIZE, ttl=CACHE_TTL)
_WRITE_LOCK = asyncio.Lock()
_LAST_WRITE: float = 0.0


class HeyboxError(Exception):
    pass


class HeyboxRateLimitError(HeyboxError):
    pass


@dataclass
class HeyboxSession:
    heybox_id: str = ""
    pkey: str = ""
    device_id: str = ""
    cookies: dict[str, str] = field(default_factory=dict)

    @property
    def is_logged_in(self) -> bool:
        return bool(self.pkey)


def get_client() -> httpx.AsyncClient:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(REQUEST_TIMEOUT),
            limits=httpx.Limits(max_connections=MAX_CONCURRENCY * 2, max_keepalive_connections=MAX_CONCURRENCY),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
    return _CLIENT


@on_core_shutdown
async def _close_client() -> None:
    global _CLIENT
    if _CLIENT is not None:
        await _CLIENT.aclose()
        _CLIENT = None


def clear_cache() -> None:
    _CACHE.clear()


def is_role_id(value: str) -> bool:
    return ROLE_ID_PATTERN.fullmatch(value) is not None


def _absorb_cookies(response: httpx.Response, session: HeyboxSession) -> None:
    for raw in response.headers.get_list("set-cookie"):
        name, separator, value = raw.split(";", 1)[0].partition("=")
        if separator and name.strip():
            session.cookies[name.strip()] = value.strip()


def _cache_key(path: str, query: dict[str, str], session: HeyboxSession, extension_package: str) -> str:
    parts = [path, session.heybox_id, extension_package]
    parts.extend(f"{name}={query[name]}" for name in sorted(query))
    return "|".join(parts)


async def _request(
    path: str,
    query: dict[str, str],
    session: HeyboxSession,
    body: dict[str, str] | None,
    extension_package: str,
) -> str:
    params = common_params(
        path,
        heybox_id=session.heybox_id,
        device_id=session.device_id,
        extension_package=extension_package,
    )
    params.update(query)
    headers = {"Cookie": "; ".join(f"{name}={value}" for name, value in session.cookies.items())}
    url = f"{BASE_URL}{path}"
    client = get_client()
    async with _SEMAPHORE:
        try:
            if body is None:
                response = await client.get(url, params=params, headers=headers)
            else:
                response = await client.post(url, params=params, headers=headers, json=body)
        except httpx.HTTPError as exc:
            raise HeyboxError(f"网络请求失败：{exc}") from exc
    _absorb_cookies(response, session)
    if response.status_code == 429:
        raise HeyboxRateLimitError("小黑盒接口操作频繁，请稍后再试")
    if response.status_code != 200:
        raise HeyboxError(f"接口返回 HTTP {response.status_code}")
    return response.text


async def call(
    path: str,
    query: dict[str, str],
    model: type[T],
    *,
    session: HeyboxSession,
    body: dict[str, str] | None = None,
    extension_package: str = "",
    cache: bool = True,
) -> T:
    if cache and body is None:
        key = _cache_key(path, query, session, extension_package)
        text = await _CACHE.get(key, lambda: _request(path, query, session, body, extension_package))
    else:
        text = await _request(path, query, session, body, extension_package)
    try:
        parsed = model.model_validate_json(text)
    except ValidationError as exc:
        logger.warning(f"[NarakaUID] 响应解析失败 path={path}")
        raise HeyboxError("接口响应无法解析") from exc
    if parsed.status != "ok":
        raise HeyboxError(parsed.msg or f"接口返回 status={parsed.status}")
    return parsed


def _role_query(session: HeyboxSession, role_id: str, server: str) -> dict[str, str]:
    query = {"heybox_id": session.heybox_id}
    if role_id:
        query["role_id"] = role_id
        query["server"] = server or DEFAULT_SERVER
    return query


async def create_qr(session: HeyboxSession) -> QrCreateResult:
    response = await call("/account/heybox_pc/get_qr/", {}, QrCreateResponse, session=session, cache=False)
    return response.result


async def poll_qr(session: HeyboxSession, qr_token: str) -> QrStateResult:
    query = {"qr": qr_token, "app": "heybox_pc"}
    response = await call("/account/qr_state/", query, QrStateResponse, session=session, cache=False)
    return response.result


async def get_basic_info(session: HeyboxSession) -> BasicInfoResult:
    query = {"heybox_id": session.heybox_id}
    response = await call("/account/basic_info/", query, BasicInfoResponse, session=session)
    return response.result


async def get_certify(session: HeyboxSession) -> CertifyResult:
    query = {"heybox_id": session.heybox_id}
    response = await call("/game/yjwj/certify", query, CertifyResponse, session=session)
    return response.result


async def get_home(session: HeyboxSession, role_id: str = "", server: str = "", *, cache: bool = True) -> HomeResult:
    query = _role_query(session, role_id, server)
    response = await call("/game/yjwj/home/data", query, HomeResponse, session=session, cache=cache)
    return response.result


async def bind_role(session: HeyboxSession, name: str, server: str) -> OperationResult:
    query = {"game_type": "yjwj", "game_id": name, "server_id": server, "heybox_id": session.heybox_id}
    clear_cache()
    response = await call("/account/bind_game_id/", query, OperationResponse, session=session, cache=False)
    return response.result


async def unbind_role(session: HeyboxSession) -> None:
    query = {"game_type": "yjwj", "heybox_id": session.heybox_id}
    clear_cache()
    await call("/account/unbind_game_id/", query, Response, session=session, cache=False)


async def get_binding_state(session: HeyboxSession) -> OperationResult:
    query = {"game_type": "yjwj", "heybox_id": session.heybox_id}
    response = await call("/account/bind_game_state/", query, OperationResponse, session=session, cache=False)
    return response.result


async def update_role(session: HeyboxSession) -> OperationResult:
    query = {"heybox_id": session.heybox_id}
    clear_cache()
    response = await call("/game/yjwj/update", query, OperationResponse, session=session, cache=False)
    return response.result


async def get_match_list(
    session: HeyboxSession, role_id: str = "", server: str = "", limit: int = 5
) -> MatchListResult:
    query = _role_query(session, role_id, server)
    query["offset"] = "0"
    query["limit"] = str(limit)
    response = await call("/game/yjwj/match/list", query, MatchListResponse, session=session)
    return response.result


async def get_match_detail(session: HeyboxSession, match_id: str) -> MatchDetailResult:
    query = {"match_id": match_id, "heybox_id": session.heybox_id}
    response = await call("/game/yjwj/match/detail", query, MatchDetailResponse, session=session)
    return response.result


async def get_hero_list(session: HeyboxSession, role_id: str = "", server: str = "") -> HeroListResult:
    query = _role_query(session, role_id, server)
    response = await call("/game/yjwj/hero_list", query, HeroListResponse, session=session)
    return response.result


async def get_hero_statistic(
    session: HeyboxSession,
    hero: str,
    role_id: str = "",
    server: str = "",
    battle_tid: str = "",
    season: str = "",
) -> HeroStatisticResult:
    query = _role_query(session, role_id, server)
    query["hero"] = hero
    if battle_tid:
        query["battle_tid"] = battle_tid
    if season:
        query["season"] = season
    response = await call("/game/yjwj/hero_statistic", query, HeroStatisticResponse, session=session)
    return response.result


async def get_weapon_statistic(session: HeyboxSession, role_id: str = "", server: str = "") -> WeaponStatisticResult:
    query = _role_query(session, role_id, server)
    response = await call("/game/yjwj/weapon_statistic", query, WeaponStatisticResponse, session=session)
    return response.result


async def get_friends(session: HeyboxSession) -> FriendsResult:
    query = {"heybox_id": session.heybox_id}
    response = await call("/game/yjwj/friends", query, FriendsResponse, session=session)
    return response.result


async def get_leaderboards(session: HeyboxSession, battle_tid: str = "", boards_type: str = "") -> LeaderboardsResult:
    query: dict[str, str] = {}
    if battle_tid:
        query["battle_tid"] = battle_tid
    if boards_type:
        query["boards_type"] = boards_type
    response = await call("/game/yjwj/leaderboards", query, LeaderboardsResponse, session=session)
    return response.result


async def get_hero_leaderboards(
    session: HeyboxSession, battle_tid: str = "", level: str = ""
) -> HeroLeaderboardsResult:
    query: dict[str, str] = {}
    if battle_tid:
        query["battle_tid"] = battle_tid
    if level:
        query["level"] = level
    response = await call("/game/yjwj/hero/leaderboards", query, HeroLeaderboardsResponse, session=session)
    return response.result


async def get_hero_trend(session: HeyboxSession, hero: str, battle_tid: str = "", level: str = "") -> HeroTrendResult:
    query = {"hero": hero}
    if battle_tid:
        query["battle_tid"] = battle_tid
    if level:
        query["level"] = level
    response = await call("/game/yjwj/hero/trend", query, HeroTrendResponse, session=session)
    return response.result


async def get_follow_list(session: HeyboxSession) -> FollowListResult:
    response = await call(
        "/heyboxpc/game/naraka/following/list/v1",
        {},
        FollowListResponse,
        session=session,
        body={},
        extension_package=FOLLOW_PACKAGE,
    )
    return response.result


async def _follow_write(path: str, body: dict[str, str], session: HeyboxSession) -> FollowListResult:
    global _LAST_WRITE
    async with _WRITE_LOCK:
        delay = _LAST_WRITE + WRITE_INTERVAL - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        _LAST_WRITE = time.monotonic()
        try:
            response = await call(
                path,
                {},
                FollowListResponse,
                session=session,
                body=body,
                extension_package=FOLLOW_PACKAGE,
            )
        except HeyboxError as exc:
            if RATE_LIMIT_KEYWORD in str(exc):
                raise HeyboxRateLimitError("小黑盒关注接口操作频繁，请稍后再试") from exc
            raise
        clear_cache()
        return response.result


async def follow_add(session: HeyboxSession, value: str, server: str) -> FollowListResult:
    key = "uid" if is_role_id(value) else "nickname"
    body = {key: value, "server": server or DEFAULT_SERVER}
    return await _follow_write("/heyboxpc/game/naraka/following/add/v1", body, session)


async def follow_remove(session: HeyboxSession, role_id: str, server: str) -> FollowListResult:
    body = {"role_id": role_id, "server": server or DEFAULT_SERVER}
    return await _follow_write("/heyboxpc/game/naraka/following/remove/v1", body, session)


async def get_recent_matches(session: HeyboxSession, role_id: str, server: str) -> RecentMatchesResult:
    body = {"role_id": role_id, "server": server or DEFAULT_SERVER}
    response = await call(
        "/heyboxpc/game/naraka/players/recent-matches/v1",
        {},
        RecentMatchesResponse,
        session=session,
        body=body,
        extension_package=FOLLOW_PACKAGE,
    )
    return response.result


async def get_recent_matches_optional(
    session: HeyboxSession, role_id: str, server: str
) -> RecentMatchesResult | None:
    """队友明细只在关注位内开放（服务端返回"仅支持查看已关注玩家的近期对局"）。

    队友数据是主面板的附加信息，取不到就静默降级，不影响对局列表本身。
    """
    if not role_id:
        return None
    try:
        return await get_recent_matches(session, role_id, server)
    except HeyboxError as exc:
        logger.debug(f"[NarakaUID] 队友明细不可用 role_id={role_id}：{exc}")
        return None
