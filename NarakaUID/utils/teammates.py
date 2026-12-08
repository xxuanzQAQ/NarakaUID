from __future__ import annotations

from .api import HeyboxSession, get_recent_matches_optional
from .models import MatchItem


async def attach_teammates(
    session: HeyboxSession,
    role_id: str,
    server: str,
    matches: list[MatchItem],
) -> bool:
    """把「队友结算明细」按 match_id 合并进对局列表。

    小黑盒只对关注位内的玩家开放这份明细（其余返回"仅支持查看已关注玩家的近期对局"），
    所以拿不到时保持对局列表原样返回 False，面板据此决定是否提示。
    """
    if not matches or not role_id:
        return False
    recent = await get_recent_matches_optional(session, role_id, server)
    if recent is None:
        return False
    pool = {item.match_id: item for item in recent.matches}
    attached = False
    for match in matches:
        source = pool.get(match.match_id)
        if source is None:
            continue
        match.cure = match.cure or source.cure
        match.shock_count = match.shock_count or source.shock_count
        match.total_live_time = match.total_live_time or source.total_live_time
        mates = [mate for mate in source.teammates if mate.role_name]
        if mates:
            match.teammates = mates
            attached = True
    return attached
