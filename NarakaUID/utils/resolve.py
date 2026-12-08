from __future__ import annotations

import asyncio
from typing import Final, AsyncIterator
from contextlib import asynccontextmanager

from pydantic import Field

from gsuid_core.pool import to_thread

from .api import (
    DEFAULT_SERVER,
    HeyboxError,
    HeyboxSession,
    HeyboxRateLimitError,
    get_home,
    bind_role,
    follow_add,
    is_role_id,
    clear_cache,
    unbind_role,
    update_role,
    get_match_list,
    get_follow_list,
    get_binding_state,
)
from .models import FollowUser, HomeResult, HeyboxModel, FollowListResult
from .session import load_session
from .resource.RESOURCE_PATH import MAIN_PATH

SERVER_ORDER: Final[tuple[str, ...]] = ("163", "164", "166", "167", "168")
BIND_POLLS: Final[int] = 10
BIND_INTERVAL: Final[float] = 2.0
UPDATE_POLLS: Final[int] = 5
UPDATE_INTERVAL: Final[float] = 3.0
MATCH_LIMIT: Final[int] = 10
NAME_NOT_FOUND: Final[str] = "没找到这个名字，请确认是游戏里的完整昵称"
MATCH_INDEX_HINT: Final[str] = "最近只有 {count} 局，序号填 1~{count}"
NOT_FOLLOWED: Final[str] = "关注列表里没有这个人，先发 nb关注 <昵称> 加进去"
NAME_CACHE_PATH = MAIN_PATH / "names.json"
RECOVERY_PATH = MAIN_PATH / "binding-recovery.json"

_LOCK = asyncio.Lock()
_ROLES: dict[str, RoleRef] | None = None


class RoleRef(HeyboxModel):
    role_id: str = ""
    server: str = ""


class BoundRole(RoleRef):
    name: str


class BindingRecovery(HeyboxModel):
    heybox_id: str
    original: BoundRole | None
    target: BoundRole


class NameCacheFile(HeyboxModel):
    roles: dict[str, RoleRef] = Field(default_factory=dict)


@to_thread
def _read_names() -> dict[str, RoleRef]:
    if not NAME_CACHE_PATH.exists():
        return {}
    return NameCacheFile.model_validate_json(NAME_CACHE_PATH.read_text(encoding="utf-8")).roles


@to_thread
def _write_names(roles: dict[str, RoleRef]) -> None:
    NAME_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = NAME_CACHE_PATH.with_suffix(".tmp")
    temporary.write_text(NameCacheFile(roles=roles).model_dump_json(indent=2), encoding="utf-8")
    temporary.replace(NAME_CACHE_PATH)


async def _remember(role: BoundRole) -> None:
    global _ROLES
    if _ROLES is None:
        _ROLES = await _read_names()
    _ROLES[f"{role.server}|{role.name}"] = RoleRef(role_id=role.role_id, server=role.server)
    await _write_names(_ROLES)


@to_thread
def _read_recovery() -> BindingRecovery | None:
    if not RECOVERY_PATH.exists():
        return None
    return BindingRecovery.model_validate_json(RECOVERY_PATH.read_text(encoding="utf-8"))


@to_thread
def _write_recovery(recovery: BindingRecovery) -> None:
    RECOVERY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = RECOVERY_PATH.with_suffix(".tmp")
    temporary.write_text(recovery.model_dump_json(indent=2), encoding="utf-8")
    temporary.replace(RECOVERY_PATH)


@to_thread
def _clear_recovery() -> None:
    RECOVERY_PATH.unlink(missing_ok=True)


def _bound_role(home: HomeResult) -> BoundRole | None:
    if home.bind_account == "0":
        return None
    if not home.player_info.name or not home.role_id or home.server not in SERVER_ORDER:
        raise HeyboxError("无法确认当前绑定的角色，未切换账号")
    return BoundRole(name=home.player_info.name, role_id=home.role_id, server=home.server)


def _same_role(actual: BoundRole | None, expected: BoundRole | None) -> bool:
    if actual is None or expected is None:
        return actual is expected
    if expected.role_id:
        return actual.role_id == expected.role_id and actual.server == expected.server
    return actual.name == expected.name and actual.server == expected.server


async def _settled_role(session: HeyboxSession) -> BoundRole | None:
    for attempt in range(BIND_POLLS):
        state = await get_binding_state(session)
        if state.state in {"ok", "failed"}:
            return _bound_role(await get_home(session, cache=False))
        if state.state != "waiting":
            raise HeyboxError("绑定接口返回未知状态，已停止切换")
        if attempt + 1 < BIND_POLLS:
            await asyncio.sleep(BIND_INTERVAL)
    raise HeyboxError("角色绑定仍在处理中，请稍后再查")


async def _bind_and_verify(session: HeyboxSession, target: BoundRole) -> BoundRole:
    state = await bind_role(session, target.name, target.server)
    if state.state not in {"ok", "waiting"}:
        raise HeyboxError(state.btn_desc or "角色绑定失败，请核对完整昵称和区服")
    actual = await _settled_role(session)
    if actual is None or not _same_role(actual, target):
        raise HeyboxError("绑定结果与目标角色不一致，未读取战绩")
    return actual


async def _refresh(session: HeyboxSession) -> None:
    for attempt in range(UPDATE_POLLS):
        result = await update_role(session)
        if result.state == "ok":
            return
        if result.state != "updating":
            raise HeyboxError(result.btn_desc or "战绩更新失败，请稍后再查")
        if attempt + 1 < UPDATE_POLLS:
            await asyncio.sleep(UPDATE_INTERVAL)
    raise HeyboxError("战绩仍在后台更新，请稍后再查")


async def _restore_binding(session: HeyboxSession, recovery: BindingRecovery) -> None:
    if session.heybox_id != recovery.heybox_id:
        raise HeyboxError("上次查询的原绑定尚未恢复，请先登录原小黑盒账号")
    actual = await _settled_role(session)
    if _same_role(actual, recovery.original):
        await _clear_recovery()
        clear_cache()
        return
    if actual is not None:
        if not _same_role(actual, recovery.target):
            raise HeyboxError("绑定已在其他客户端更改，未覆盖；请先恢复原绑定后再查")
        await unbind_role(session)
        if await _settled_role(session) is not None:
            raise HeyboxError("目标角色尚未解绑，原绑定恢复未完成")
    if recovery.original is not None:
        await _bind_and_verify(session, recovery.original)
    await _clear_recovery()
    clear_cache()


async def _finish_restore(session: HeyboxSession, recovery: BindingRecovery) -> None:
    task = asyncio.create_task(_restore_binding(session, recovery))
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise
    except HeyboxError as exc:
        raise HeyboxError(f"原绑定恢复未完成，已保留恢复记录：{exc}") from exc


@asynccontextmanager
async def binding_session() -> AsyncIterator[HeyboxSession]:
    async with _LOCK:
        session = await load_session()
        recovery = await _read_recovery()
        if recovery is not None:
            await _finish_restore(session, recovery)
        yield session


@asynccontextmanager
async def temporary_role(session: HeyboxSession, name: str, server: str) -> AsyncIterator[tuple[str, str]]:
    async with binding_session() as current:
        if current is not session or not session.is_logged_in:
            raise HeyboxError("小黑盒登录状态已改变，请重新发送查询")
        if not name or is_role_id(name):
            yield name, server or DEFAULT_SERVER
            return
        server = server or DEFAULT_SERVER
        if server not in SERVER_ORDER or len(name) > 64 or any(ord(char) < 32 or ord(char) == 127 for char in name):
            raise HeyboxError("请输入完整昵称和有效区服")
        original = _bound_role(await get_home(session, cache=False))
        target = BoundRole(name=name, server=server)
        if _same_role(original, target):
            await _refresh(session)
            verified = _bound_role(await get_home(session, cache=False))
            if verified is None or not _same_role(verified, original):
                raise HeyboxError("查询期间绑定已改变，未读取战绩")
            await _remember(verified)
            yield verified.role_id, verified.server
            return
        recovery = BindingRecovery(heybox_id=session.heybox_id, original=original, target=target)
        await _write_recovery(recovery)
        try:
            if original is not None:
                await unbind_role(session)
                if await _settled_role(session) is not None:
                    raise HeyboxError("原角色尚未解绑，未绑定其他角色")
            target = await _bind_and_verify(session, target)
            recovery.target = target
            await _write_recovery(recovery)
            await _remember(target)
            await _refresh(session)
            verified = _bound_role(await get_home(session, cache=False))
            if not _same_role(verified, target):
                raise HeyboxError("查询期间绑定已改变，未读取战绩")
            yield target.role_id, target.server
        finally:
            await _finish_restore(session, recovery)


async def resolve_match_id(session: HeyboxSession, value: str, role_id: str, server: str) -> str:
    if not value.isdigit():
        return value
    data = await get_match_list(session, role_id, server, limit=MATCH_LIMIT)
    index = int(value)
    if not data.match_list:
        raise HeyboxError("还没有可查询的对局")
    if index < 1 or index > len(data.match_list):
        raise HeyboxError(MATCH_INDEX_HINT.format(count=len(data.match_list)))
    return data.match_list[index - 1].match_id


async def followed_role(session: HeyboxSession, value: str) -> FollowUser:
    for player in (await get_follow_list(session)).user_list:
        if player.role_id == value or player.role_name == value:
            return player
    raise HeyboxError(NOT_FOLLOWED)


async def follow_by_name(session: HeyboxSession, name: str, server: str) -> FollowListResult:
    if server or is_role_id(name):
        return await follow_add(session, name, server)
    message = NAME_NOT_FOUND
    for candidate in SERVER_ORDER:
        try:
            return await follow_add(session, name, candidate)
        except HeyboxRateLimitError:
            raise
        except HeyboxError as exc:
            message = str(exc)
    raise HeyboxError(message)
