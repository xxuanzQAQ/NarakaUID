from __future__ import annotations

import asyncio

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from ..utils.api import (
    HeyboxError,
    HeyboxSession,
    poll_qr,
    create_qr,
    clear_cache,
    get_certify,
    get_basic_info,
)
from ..utils.cards import login_panel
from ..utils.reply import send_image, role_target, send_notice, require_session, send_login_image
from ..utils.panels import status_panel
from ..utils.resolve import binding_session
from ..utils.session import (
    QR_POLL_INTERVAL,
    qr_content,
    load_session,
    save_session,
    clear_session,
    render_qr_png,
)

sv_auth = SV("NarakaUID·登录", priority=3)


@sv_auth.on_fullmatch("登录", block=True)
async def qr_login(bot: Bot, ev: Event) -> None:
    current = await load_session()
    session = HeyboxSession(device_id=current.device_id)
    try:
        created = await create_qr(session)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "登录失败")
        return
    if not created.qr:
        await send_notice(bot, "响应里没有二维码令牌", "登录失败")
        return
    code = await render_qr_png(qr_content(created.qr))
    await send_login_image(bot, ev, await login_panel(code, created.expire))
    polls = max(1, int(created.expire / QR_POLL_INTERVAL))
    scanned = False
    for _ in range(polls):
        await asyncio.sleep(QR_POLL_INTERVAL)
        try:
            state = await poll_qr(session, created.qr)
        except HeyboxError:
            continue
        if state.error == "ready" and not scanned:
            scanned = True
            await send_notice(bot, "已扫码，请在手机端确认登录", "等待确认")
        if state.error == "ok":
            if "user_heybox_id" in session.cookies:
                session.heybox_id = session.cookies["user_heybox_id"]
            if "user_pkey" in session.cookies:
                session.pkey = session.cookies["user_pkey"]
            try:
                async with binding_session():
                    await save_session(session)
                    clear_cache()
            except HeyboxError as exc:
                await send_notice(bot, str(exc), "登录失败")
                return
            await send_notice(bot, f"已登录小黑盒账号：{state.nickname}", "登录成功")
            return
        if state.error == "cancel":
            await send_notice(bot, "已在手机端取消登录", "登录失败")
            return
        if state.error == "failed":
            await send_notice(bot, "服务端拒绝了本次登录", "登录失败")
            return
    await send_notice(bot, "二维码已过期，请重新发送 nb登录", "登录超时")


@sv_auth.on_fullmatch("登出", block=True)
async def qr_logout(bot: Bot, ev: Event) -> None:
    try:
        async with binding_session():
            await clear_session()
            clear_cache()
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "登出失败")
        return
    await send_notice(bot, "已清除小黑盒登录会话", "已登出")


@sv_auth.on_fullmatch("状态", block=True)
async def show_status(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, "尚未登录小黑盒", "未登录")
        return
    try:
        async with role_target(session, "", ""):
            info = await get_basic_info(session)
            certify = await get_certify(session)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await status_panel(info, certify, session.heybox_id))
