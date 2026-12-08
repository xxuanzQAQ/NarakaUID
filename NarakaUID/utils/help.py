from __future__ import annotations

import json
from typing import Final
from pathlib import Path

from PIL import Image

from gsuid_core.pool import to_thread
from gsuid_core.help.model import PluginSV, PluginHelp
from gsuid_core.help.draw_new_plugin_help import get_new_help

from .api import HeyboxError, HeyboxSession
from .assets import base_art, fetch_many
from .heroes import hero_icon
from .session import load_session
from ..version import NarakaUID_version

HELP_PATH: Final[Path] = Path(__file__).parent / "help_data" / "help.json"
PLUGIN_ICON_PATH: Final[Path] = Path(__file__).parent.parent.parent / "ICON.png"
PLUGIN_PREFIX: Final[str] = "nb"
BANNER_SUB_TEXT: Final[str] = "聚窟洲的风里，都是战绩。"
COLUMN: Final[int] = 3


class IconHelpEntry(PluginSV):
    icon: Image.Image


@to_thread
def _read_help() -> dict[str, PluginHelp]:
    return json.loads(HELP_PATH.read_text(encoding="utf-8"))


@to_thread
def _load_plugin_icon() -> Image.Image:
    return Image.open(PLUGIN_ICON_PATH).convert("RGBA")


async def _hero_icons(session: HeyboxSession, data: dict[str, PluginHelp]) -> dict[str, Image.Image]:
    values = {item["hero"] for body in data.values() for item in body["data"] if "hero" in item}
    urls: dict[str, str] = {}
    try:
        for value in values:
            url = await hero_icon(session, value)
            if url:
                urls[value] = url
    except HeyboxError:
        return {}
    images = await fetch_many(list(urls.values()), "icon")
    return {value: image for value, image in zip(urls, images) if image is not None}


async def help_panel() -> str | bytes:
    session = await load_session()
    data = await _read_help()
    art = await base_art()
    icon = await _load_plugin_icon()
    icons = await _hero_icons(session, data)
    plugin_help: dict[str, PluginHelp] = {}
    for cag, body in data.items():
        items: list[PluginSV] = []
        for item in body["data"]:
            hero = item["hero"] if "hero" in item else ""
            entry: IconHelpEntry = {**item, "icon": icons[hero] if hero in icons else icon}
            items.append(entry)
        plugin_help[cag] = {"desc": body["desc"], "data": items}
    return await get_new_help(
        plugin_name="NarakaUID",
        plugin_info={f"v{NarakaUID_version}": ""},
        plugin_icon=icon,
        plugin_help=plugin_help,
        plugin_prefix=PLUGIN_PREFIX,
        help_mode="dark",
        banner_bg=art.backdrop,
        banner_sub_text=BANNER_SUB_TEXT,
        enable_cache=False,
        column=COLUMN,
        pm=6,
    )
