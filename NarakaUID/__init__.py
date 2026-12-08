from __future__ import annotations

from pathlib import Path

from PIL import Image

from gsuid_core.sv import Plugins
from gsuid_core.help.utils import register_help
from gsuid_core.utils.backup.hints import register_backup_path
from gsuid_core.status.plugin_status import register_status

from .utils.session import load_session
from .utils.resource.RESOURCE_PATH import ASSET_PATH

Plugins(
    name="NarakaUID",
    force_prefix=["nb"],
    allow_empty_prefix=False,
    alias=["naraka"],
)

ICON = Image.open(Path(__file__).parent.parent / "ICON.png").convert("RGBA")

register_help("NarakaUID", "nb帮助", ICON)

register_backup_path(
    plugin="NarakaUID",
    path=ASSET_PATH,
    kind="regenerable",
    desc="永劫无间美术素材缓存",
    default_selected=False,
)


async def _login_state() -> str:
    session = await load_session()
    return "已登录" if session.is_logged_in else "未登录"


async def _heybox_id() -> str:
    session = await load_session()
    return session.heybox_id or "-"


register_status(ICON, "NarakaUID", {"登录状态": _login_state, "heybox_id": _heybox_id})
