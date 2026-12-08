from __future__ import annotations

from typing import Final
from datetime import datetime

from PIL import Image

from gsuid_core.pool import to_thread

from .draw import (
    PAD,
    CARD,
    GOLD,
    JADE,
    LINE,
    TEXT,
    MUTED,
    WIDTH,
    CARD_HI,
    CRIMSON,
    SUBTEXT,
    Canvas,
    dim,
    cover,
    brighten,
    grade_color,
)
from .assets import BaseArt, fetch, base_art, fetch_many
from .models import (
    DayValue,
    KeyValue,
    StatItem,
    MatchItem,
    FriendItem,
    HomeResult,
    RecentMatch,
    TeammateInfo,
    CertifyResult,
    FriendsResult,
    HeroListResult,
    BasicInfoResult,
    HeroTrendResult,
    MatchListResult,
    FollowListResult,
    MatchDetailResult,
    LeaderboardsResult,
    HeroStatisticResult,
    RecentMatchesResult,
    WeaponStatisticResult,
    HeroLeaderboardsResult,
)

ROW_H: Final[int] = 88
CELL_H: Final[int] = 96
CELL_GAP: Final[int] = 14
COLS: Final[int] = 4
CELL_W: Final[int] = (WIDTH - PAD * 2 - CELL_GAP * (COLS - 1)) // COLS

MATCH_H: Final[int] = 76
MATE_GAP: Final[int] = 8
MATE_HEAD: Final[int] = 32
MATE_ROW: Final[int] = 46
MATE_TAIL: Final[int] = 8
BLOCK_GAP: Final[int] = 12
MATE_KILL_X: Final[int] = PAD + 604
MATE_DAMAGE_X: Final[int] = PAD + 724
MATE_CURE_X: Final[int] = PAD + 824
MATE_SHOCK_X: Final[int] = PAD + 894
MATE_LIVE_X: Final[int] = WIDTH - PAD - 24
TEAMMATE_HINT: Final[str] = "队友明细需该玩家在关注位内（nb关注 昵称）"


def _to_int(value: str) -> int:
    return int(value) if value.isdigit() else 0


def _to_float(value: str) -> float:
    cleaned = value.replace("%", "").replace("#", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _fmt_time(value: str) -> str:
    if not value.isdigit():
        return value or "-"
    return datetime.fromtimestamp(int(value)).strftime("%m-%d %H:%M")


def _name_of(items: list[KeyValue], key: str) -> str:
    for item in items:
        if item.key == key:
            return item.value
    return key


def _delta(value: str) -> str:
    return f"{_to_int(value):+d}"


def _delta_color(value: str) -> tuple[int, int, int]:
    return JADE if _to_int(value) >= 0 else CRIMSON


def _grid_height(count: int) -> int:
    if count <= 0:
        return 0
    rows = (count + COLS - 1) // COLS
    return 56 + rows * CELL_H + (rows - 1) * CELL_GAP


def _header(
    canvas: Canvas,
    y: int,
    avatar: Image.Image | None,
    name: str,
    subtitle: str,
    chips: list[str],
    logo: Image.Image | None,
    level_img: Image.Image | None,
) -> int:
    canvas.avatar(avatar, (PAD + 80, y + 80), 140, fallback=name)
    text_x = PAD + 190
    canvas.text((text_x, y + 4), canvas.fit(name or "未知玩家", 46, 520, 700), 46, TEXT, 700)
    if level_img is not None:
        canvas.paste(level_img, (text_x, y + 64), (56, 56))
        canvas.text((text_x + 68, y + 92), subtitle, 26, GOLD, 630, "lm")
    else:
        canvas.text((text_x, y + 92), subtitle, 26, GOLD, 630, "lm")
    chip_x = text_x
    for chip in chips:
        if not chip:
            continue
        chip_x += canvas.chip((chip_x, y + 126), chip, 20) + 12
    if logo is not None:
        logo_width = 240
        logo_height = max(1, int(logo.height * logo_width / logo.width))
        canvas.paste(logo, (WIDTH - PAD - logo_width, y + 8), (logo_width, logo_height))
    return y + 180


def _stat_grid(canvas: Canvas, y: int, title: str, items: list[StatItem]) -> int:
    canvas.title((PAD, y), title)
    top = y + 56
    for index, item in enumerate(items):
        column = index % COLS
        row = index // COLS
        x = PAD + column * (CELL_W + CELL_GAP)
        cell_y = top + row * (CELL_H + CELL_GAP)
        canvas.card((x, cell_y, x + CELL_W, cell_y + CELL_H), radius=16, fill=CARD_HI, alpha=170, outline=None)
        canvas.text((x + 18, cell_y + 18), canvas.fit(item.desc, 20, CELL_W - 36, 500), 20, SUBTEXT, 500)
        canvas.text((x + 18, cell_y + 48), canvas.fit(item.value, 30, CELL_W - 60, 700), 30, TEXT, 700)
        if item.grade:
            canvas.badge((x + CELL_W - 30, cell_y + 28), item.grade, 20)
    rows = (len(items) + COLS - 1) // COLS
    return top + rows * (CELL_H + CELL_GAP) - CELL_GAP


def _fmt_live(value: str) -> str:
    seconds = _to_int(value)
    if seconds <= 0:
        return "-"
    if seconds >= 3600:
        return f"{seconds // 3600}时{seconds % 3600 // 60}分"
    return f"{seconds // 60}分{seconds % 60}秒"


def _teammates_of(match: MatchItem) -> list[TeammateInfo]:
    return [mate for mate in match.teammates if mate.role_name]


def _mate_urls(matches: list[MatchItem]) -> list[str]:
    return [mate.hero_avatar for match in matches for mate in _teammates_of(match)]


def _match_height(match: MatchItem) -> int:
    mates = _teammates_of(match)
    if not mates:
        return MATCH_H
    return MATCH_H + MATE_GAP + MATE_HEAD + len(mates) * MATE_ROW + MATE_TAIL


def _match_rows_height(matches: list[MatchItem], hint: bool = False) -> int:
    if not matches:
        return 0
    return 56 + sum(_match_height(item) for item in matches) + BLOCK_GAP * (len(matches) - 1)


def _match_block(
    canvas: Canvas,
    y: int,
    match: MatchItem,
    icon: Image.Image | None,
    mate_icons: list[Image.Image | None],
    mate_offset: int,
    show_id: bool,
) -> int:
    canvas.card((PAD, y, WIDTH - PAD, y + MATCH_H), radius=16, fill=CARD_HI, alpha=170, outline=None)
    canvas.avatar(icon, (PAD + 48, y + 38), 52, grade_color(match.grade), 3)
    canvas.text((PAD + 96, y + 22), canvas.fit(match.map_name or "-", 24, 190), 24, TEXT, 630, "lm")
    left_info = _fmt_time(match.time)
    if _to_int(match.total_live_time):
        left_info = f"{left_info} · {_fmt_live(match.total_live_time)}"
    canvas.text((PAD + 96, y + 54), canvas.fit(left_info, 18, 208, 500), 18, MUTED, 500, "lm")
    canvas.text((PAD + 310, y + 38), f"第 {match.rank} 名", 26, GOLD, 700, "lm")
    extra = bool(_to_int(match.cure) or _to_int(match.shock_count))
    kill_y = y + 22 if extra else y + 32
    canvas.text((PAD + 450, kill_y), f"击杀 {match.kill_times or '-'}", 19, SUBTEXT, 500, "lm")
    canvas.text((PAD + 590, kill_y), f"伤害 {match.damage or '-'}", 19, SUBTEXT, 500, "lm")
    if extra:
        canvas.text((PAD + 450, y + 52), f"治疗 {match.cure or '-'}", 19, SUBTEXT, 500, "lm")
        canvas.text((PAD + 590, y + 52), f"振刀 {match.shock_count or '-'}", 19, SUBTEXT, 500, "lm")
    if match.grade:
        canvas.badge((WIDTH - PAD - 150, y + 30), match.grade, 24)
    canvas.text((WIDTH - PAD - 40, y + 30), _delta(match.rating_delta), 24, _delta_color(match.rating_delta), 700, "rm")
    if show_id:
        canvas.text((WIDTH - PAD - 40, y + 60), canvas.fit(match.match_id, 12, 300, 500), 12, MUTED, 500, "rm")
    mates = _teammates_of(match)
    if not mates:
        return y + MATCH_H
    sub_top = y + MATCH_H + MATE_GAP
    sub_h = MATE_HEAD + len(mates) * MATE_ROW + MATE_TAIL
    canvas.card(
        (PAD + 12, sub_top, WIDTH - PAD, sub_top + sub_h), radius=14, fill=CARD, alpha=196, outline=LINE, width=1
    )
    head_y = sub_top + 15
    canvas.text((PAD + 34, head_y), f"本局队友 · {len(mates)} 人", 17, GOLD, 630, "lm")
    for label, column_x in (
        ("击杀", MATE_KILL_X),
        ("伤害", MATE_DAMAGE_X),
        ("治疗", MATE_CURE_X),
        ("振刀", MATE_SHOCK_X),
        ("存活", MATE_LIVE_X),
    ):
        canvas.text((column_x, head_y), label, 15, MUTED, 500, "rm")
    row_y = sub_top + MATE_HEAD
    for offset, mate in enumerate(mates):
        index = mate_offset + offset
        mate_icon = mate_icons[index] if index < len(mate_icons) else None
        canvas.avatar(mate_icon, (PAD + 44, row_y + 23), 32, SUBTEXT, 2)
        canvas.text((PAD + 74, row_y + 12), canvas.fit(mate.role_name, 18, 460), 18, TEXT, 630, "lm")
        canvas.text((PAD + 74, row_y + 32), canvas.fit(mate.hero_name or "-", 14, 460, 500), 14, MUTED, 500, "lm")
        canvas.text((MATE_KILL_X, row_y + 23), mate.kill_times or "-", 17, TEXT, 630, "rm")
        canvas.text((MATE_DAMAGE_X, row_y + 23), mate.damage or "-", 17, TEXT, 630, "rm")
        canvas.text((MATE_CURE_X, row_y + 23), mate.cure or "-", 17, TEXT, 630, "rm")
        canvas.text((MATE_SHOCK_X, row_y + 23), mate.shock_count or "-", 17, TEXT, 630, "rm")
        canvas.text((MATE_LIVE_X, row_y + 23), _fmt_live(mate.total_live_time), 16, SUBTEXT, 500, "rm")
        row_y += MATE_ROW
    return sub_top + sub_h


def _match_rows(
    canvas: Canvas,
    y: int,
    title: str,
    matches: list[MatchItem],
    icons: list[Image.Image | None],
    mate_icons: list[Image.Image | None],
    show_id: bool,
    hint: bool = False,
) -> int:
    canvas.title((PAD, y), title)
    has_mates = any(_teammates_of(match) for match in matches)
    if hint and not has_mates:
        canvas.text((WIDTH - PAD, y + 14), TEAMMATE_HINT, 17, MUTED, 500, "rm")
    top = y + 56
    mate_offset = 0
    for index, match in enumerate(matches):
        icon = icons[index] if index < len(icons) else None
        top = _match_block(canvas, top, match, icon, mate_icons, mate_offset, show_id) + BLOCK_GAP
        mate_offset += len(_teammates_of(match))
    return top - BLOCK_GAP


@to_thread
def _draw_home(
    data: HomeResult,
    art: BaseArt,
    avatar: Image.Image | None,
    level_img: Image.Image | None,
    hero_icons: list[Image.Image | None],
    mate_icons: list[Image.Image | None],
    mate_hint: bool,
) -> Image.Image:
    info = data.player_info
    matches = data.matches[:5]
    overview = data.overview[:16]
    score = data.score_info
    sections: list[int] = []
    if score.score_list:
        sections.append(320)
    if overview:
        sections.append(_grid_height(len(overview)))
    if len(data.score_line) > 1:
        sections.append(296)
    if matches:
        sections.append(_match_rows_height(matches, mate_hint))
    height = 40 + 180 + sum(item + 28 for item in sections) + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    chips = [data.server_desc, _name_of(data.seasons, data.season), _name_of(data.mode, data.battle_tid)]
    y = _header(
        canvas,
        40,
        avatar,
        info.name or info.nickname,
        f"{info.level} · {info.rating} 分",
        chips,
        art.logo,
        level_img,
    )
    y += 28
    if score.score_list:
        canvas.card((PAD, y, WIDTH - PAD, y + 320))
        canvas.title((PAD + 28, y + 24), "综合评分")
        center = (PAD + 170, y + 196)
        canvas.ring(center, 92, 16, _to_float(score.composite_score) / 100, grade_color(score.score_grade))
        canvas.text((center[0], center[1] - 10), score.composite_score or "-", 50, TEXT, 700, "mm")
        canvas.text((center[0], center[1] + 34), score.score_grade or "", 24, grade_color(score.score_grade), 700, "mm")
        bar_left = PAD + 430
        bar_right = WIDTH - PAD - 96
        row_y = y + 84
        for item in score.score_list[:6]:
            canvas.text((PAD + 300, row_y + 14), item.name, 22, SUBTEXT, 500, "lm")
            canvas.bar((bar_left, row_y + 6, bar_right, row_y + 22), _to_float(item.score) / 100, GOLD)
            canvas.text((bar_right + 16, row_y + 14), item.score, 22, TEXT, 630, "lm")
            row_y += 38
        y += 320 + 28
    if overview:
        y = _stat_grid(canvas, y, "数据总览", overview) + 28
    if len(data.score_line) > 1:
        canvas.title((PAD, y), "分数趋势")
        box = (PAD, y + 56, WIDTH - PAD, y + 296)
        values = [_to_float(item.value) for item in data.score_line]
        labels = [data.score_line[0].day, data.score_line[-1].day]
        canvas.line_chart(box, values, labels, GOLD)
        y += 296 + 28
    if matches:
        y = _match_rows(canvas, y, "最近对局", matches, hero_icons, mate_icons, False, mate_hint) + 28
    return canvas.image


async def home_panel(
    data: HomeResult, viewer: Image.Image | None = None, mate_hint: bool = False
) -> Image.Image:
    art = await base_art()
    info = data.player_info
    avatar = viewer if viewer is not None else await fetch(info.avatar)
    level_img = await fetch(info.level_img)
    matches = data.matches[:5]
    icons = await fetch_many([item.hero_avatar for item in matches])
    mate_icons = await fetch_many(_mate_urls(matches))
    return await _draw_home(data, art, avatar, level_img, icons, mate_icons, mate_hint)


@to_thread
def _draw_match_list(
    data: MatchListResult,
    art: BaseArt,
    avatar: Image.Image | None,
    level_img: Image.Image | None,
    icons: list[Image.Image | None],
    mate_icons: list[Image.Image | None],
    mate_hint: bool,
) -> Image.Image:
    matches = data.match_list[:10]
    info = data.player_info
    body = _match_rows_height(matches, mate_hint)
    height = 40 + 180 + 28 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    y = _header(
        canvas,
        40,
        avatar,
        info.name or info.nickname,
        f"{info.level} · {info.rating} 分",
        [],
        art.logo,
        level_img,
    )
    y += 28
    if matches:
        _match_rows(canvas, y, f"最近 {len(matches)} 场对局", matches, icons, mate_icons, True, mate_hint)
    return canvas.image


async def match_list_panel(
    data: MatchListResult, viewer: Image.Image | None = None, mate_hint: bool = False
) -> Image.Image:
    art = await base_art()
    info = data.player_info
    avatar = viewer if viewer is not None else await fetch(info.avatar)
    level_img = await fetch(info.level_img)
    matches = data.match_list[:10]
    icons = await fetch_many([item.hero_avatar for item in matches])
    mate_icons = await fetch_many(_mate_urls(matches))
    return await _draw_match_list(data, art, avatar, level_img, icons, mate_icons, mate_hint)


@to_thread
def _draw_match_detail(
    data: MatchDetailResult,
    backdrop: Image.Image | None,
    logo: Image.Image | None,
    avatar: Image.Image | None,
    level_img: Image.Image | None,
    weapon_icons: list[Image.Image | None],
    soul_icons: list[Image.Image | None],
    tag_icons: list[Image.Image | None],
    imprinting_icons: list[Image.Image | None],
) -> Image.Image:
    stats = data.data[:16]
    sections: list[int] = []
    if stats:
        sections.append(_grid_height(len(stats)))
    if data.weapon_list:
        sections.append(56 + len(data.weapon_list) * 76)
    if data.soul_item_list:
        sections.append(56 + 150)
    if data.imprinting_sequence_list:
        sections.append(56 + 150)
    if data.tags:
        sections.append(56 + 76)
    if data.all_team:
        sections.append(56 + sum(56 + len(team.players) * 52 for team in data.all_team))
    height = 40 + 180 + 28 + 120 + sum(item + 28 for item in sections) + 30
    canvas = Canvas(WIDTH, height, backdrop)
    y = _header(
        canvas,
        40,
        avatar,
        data.name,
        f"{data.level} · {data.rating} 分（{_delta(data.rating_delta)}）",
        [data.map_name, _fmt_time(data.time), f"第 {data.rank} 名"],
        logo,
        level_img,
    )
    y += 28
    canvas.card((PAD, y, WIDTH - PAD, y + 120))
    canvas.text((PAD + 28, y + 40), "本局评分", 22, SUBTEXT, 500, "lm")
    canvas.text((PAD + 28, y + 82), data.grade or "-", 48, grade_color(data.grade), 700, "lm")
    canvas.text((PAD + 200, y + 40), "排名", 22, SUBTEXT, 500, "lm")
    canvas.text((PAD + 200, y + 82), f"第 {data.rank} 名", 40, GOLD, 700, "lm")
    canvas.text((PAD + 470, y + 40), "分数变化", 22, SUBTEXT, 500, "lm")
    canvas.text((PAD + 470, y + 82), _delta(data.rating_delta), 40, _delta_color(data.rating_delta), 700, "lm")
    canvas.text((WIDTH - PAD - 28, y + 40), "模式", 22, SUBTEXT, 500, "rm")
    canvas.text((WIDTH - PAD - 28, y + 82), f"{data.play_num} 人", 36, TEXT, 700, "rm")
    y += 120 + 28
    if stats:
        y = _stat_grid(canvas, y, "对局数据", stats) + 28
    if data.weapon_list:
        canvas.title((PAD, y), "武器伤害")
        top = y + 56
        for index, weapon in enumerate(data.weapon_list):
            row_y = top + index * 76
            canvas.card((PAD, row_y, WIDTH - PAD, row_y + 64), radius=16, fill=CARD_HI, alpha=170, outline=None)
            icon = weapon_icons[index] if index < len(weapon_icons) else None
            canvas.paste(None if icon is None else brighten(icon), (PAD + 18, row_y + 12), (100, 40))
            canvas.text((PAD + 140, row_y + 22), weapon.name, 24, TEXT, 630, "lm")
            canvas.text((PAD + 140, row_y + 48), f"击杀 {weapon.kill_times}", 18, SUBTEXT, 500, "lm")
            canvas.bar((PAD + 330, row_y + 26, WIDTH - PAD - 190, row_y + 40), _to_float(weapon.per), CRIMSON)
            canvas.text((WIDTH - PAD - 24, row_y + 32), f"{weapon.damage}（{weapon.per}）", 22, GOLD, 630, "rm")
        y = top + len(data.weapon_list) * 76 + 28
    if data.soul_item_list:
        y = _icon_strip(canvas, y, "魂玉", [item.name for item in data.soul_item_list], soul_icons) + 28
    if data.imprinting_sequence_list:
        names = [item.name for item in data.imprinting_sequence_list]
        y = _icon_strip(canvas, y, "印记", names, imprinting_icons) + 28
    if data.tags:
        canvas.title((PAD, y), "成就标签")
        top = y + 56
        canvas.card((PAD, top, WIDTH - PAD, top + 76), radius=16, fill=CARD_HI, alpha=170, outline=None)
        chip_x = PAD + 20
        for index, tag in enumerate(data.tags[:6]):
            icon = tag_icons[index] if index < len(tag_icons) else None
            canvas.paste(icon, (chip_x, top + 16), (44, 44), radius=10)
            width = canvas.width_of(tag.name, 20) + 12
            canvas.text((chip_x + 54, top + 38), tag.name, 20, TEXT, 630, "lm")
            chip_x += 54 + width + 22
        y = top + 76 + 28
    if data.all_team:
        canvas.title((PAD, y), "队伍")
        top = y + 56
        for team in data.all_team:
            canvas.text((PAD + 4, top + 18), f"第 {team.rank} 名", 24, GOLD, 700, "lm")
            top += 56
            for player in team.players:
                canvas.card((PAD, top, WIDTH - PAD, top + 44), radius=12, fill=CARD_HI, alpha=150, outline=None)
                canvas.text((PAD + 20, top + 22), canvas.fit(player.role_name, 22, 260), 22, TEXT, 630, "lm")
                canvas.text((PAD + 320, top + 22), f"伤害 {player.damage}", 20, SUBTEXT, 500, "lm")
                canvas.text((PAD + 560, top + 22), f"击杀 {player.kill}", 20, SUBTEXT, 500, "lm")
                canvas.text((PAD + 760, top + 22), f"恢复 {player.cure}", 20, SUBTEXT, 500, "lm")
                top += 52
        y = top + 28
    return canvas.image


def _icon_strip(
    canvas: Canvas,
    y: int,
    title: str,
    names: list[str],
    icons: list[Image.Image | None],
) -> int:
    canvas.title((PAD, y), title)
    top = y + 56
    canvas.card((PAD, top, WIDTH - PAD, top + 150), radius=16, fill=CARD_HI, alpha=170, outline=None)
    step = min(160, (WIDTH - PAD * 2 - 40) // max(1, len(names)))
    for index, name in enumerate(names[:8]):
        x = PAD + 28 + index * step
        icon = icons[index] if index < len(icons) else None
        canvas.paste(icon, (x, top + 18), (72, 72), radius=12)
        canvas.text((x + 36, top + 116), canvas.fit(name, 18, step - 12, 500), 18, SUBTEXT, 500, "mm")
    return top + 150


async def match_detail_panel(data: MatchDetailResult, viewer: Image.Image | None = None) -> Image.Image:
    art = await base_art()
    backdrop = await fetch(data.bg_img, "bg")
    avatar = viewer if viewer is not None else await fetch(data.avatar)
    level_img = await fetch(data.level_img)
    weapon_icons = await fetch_many([item.img for item in data.weapon_list])
    soul_icons = await fetch_many([item.img for item in data.soul_item_list[:8]])
    tag_icons = await fetch_many([item.img for item in data.tags[:6]])
    imprinting_icons = await fetch_many([item.img for item in data.imprinting_sequence_list[:8]])
    return await _draw_match_detail(
        data,
        backdrop if backdrop is not None else art.backdrop,
        art.logo,
        avatar,
        level_img,
        weapon_icons,
        soul_icons,
        tag_icons,
        imprinting_icons,
    )


@to_thread
def _draw_hero_list(
    data: HeroListResult,
    art: BaseArt,
    avatar: Image.Image | None,
    level_img: Image.Image | None,
    icons: list[Image.Image | None],
) -> Image.Image:
    heroes = sorted(data.heroes, key=lambda item: _to_int(item.data.game_count), reverse=True)[:12]
    rows = (len(heroes) + COLS - 1) // COLS
    info = data.player_info
    body = rows * 300 + (rows - 1) * CELL_GAP if rows else 0
    height = 40 + 180 + 28 + 56 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    y = _header(
        canvas,
        40,
        avatar,
        info.name or info.nickname,
        f"{info.level} · {info.rating} 分",
        [],
        art.logo,
        level_img,
    )
    y += 28
    canvas.title((PAD, y), f"常用英雄（{len(data.heroes)}）")
    y += 56
    for index, hero in enumerate(heroes):
        column = index % COLS
        row = index // COLS
        x = PAD + column * (CELL_W + CELL_GAP)
        cell_y = y + row * (300 + CELL_GAP)
        canvas.card((x, cell_y, x + CELL_W, cell_y + 300), radius=18, fill=CARD_HI, alpha=180, outline=None)
        icon = icons[index] if index < len(icons) else None
        if icon is not None:
            canvas.paste(cover(icon, (140, 140)), (x + (CELL_W - 140) // 2, cell_y + 32), radius=16)
        canvas.text((x + 14, cell_y + 18), f"编号 {hero.hero_id}", 14, MUTED, 500, "lm")
        canvas.text((x + CELL_W // 2, cell_y + 190), canvas.fit(hero.name, 22, CELL_W - 24), 22, TEXT, 630, "mm")
        canvas.text((x + CELL_W // 2, cell_y + 222), f"{hero.data.game_count} 场", 20, GOLD, 630, "mm")
        canvas.bar(
            (x + 20, cell_y + 244, x + CELL_W - 20, cell_y + 254), _to_float(hero.data.use_percent) / 100, CRIMSON
        )
        canvas.text((x + 20, cell_y + 276), f"使用率 {hero.data.use_percent}%", 18, SUBTEXT, 500, "lm")
        canvas.text((x + CELL_W - 20, cell_y + 276), f"KD {hero.data.kd}", 18, SUBTEXT, 500, "rm")
    return canvas.image


async def hero_list_panel(data: HeroListResult, viewer: Image.Image | None = None) -> Image.Image:
    art = await base_art()
    info = data.player_info
    avatar = viewer if viewer is not None else await fetch(info.avatar)
    level_img = await fetch(info.level_img)
    heroes = sorted(data.heroes, key=lambda item: _to_int(item.data.game_count), reverse=True)[:12]
    icons = await fetch_many([item.img for item in heroes])
    return await _draw_hero_list(data, art, avatar, level_img, icons)


@to_thread
def _draw_hero(
    data: HeroStatisticResult,
    art: BaseArt,
    splash: Image.Image | None,
    hero_img: Image.Image | None,
    icons: list[Image.Image | None],
) -> Image.Image:
    stats = data.data[:8]
    matches = data.match_list[:5]
    card_h = 660
    sections: list[int] = [card_h]
    if matches:
        sections.append(_match_rows_height(matches))
    height = 40 + sum(item + 28 for item in sections) + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    y = 40
    canvas.card((PAD, y, WIDTH - PAD, y + card_h))
    splash_width = 380
    if splash is not None:
        piece = dim(cover(splash, (splash_width, card_h), "top"), 70)
        canvas.paste(piece, (PAD, y), radius=20, corners="l")
    canvas.avatar(hero_img, (PAD + 100, y + 100), 150, fallback=data.hero_name)
    canvas.draw.rectangle((PAD, y + card_h - 110, PAD + splash_width, y + card_h), fill=(0, 0, 0, 150))
    canvas.text(
        (PAD + 24, y + card_h - 76), canvas.fit(data.hero_name, 34, splash_width - 48, 700), 34, TEXT, 700, "lm"
    )
    canvas.text((PAD + 24, y + card_h - 34), canvas.fit(data.name, 22, splash_width - 48), 22, GOLD, 630, "lm")
    right_x = PAD + splash_width + 28
    right_w = WIDTH - PAD - 28 - right_x
    canvas.title((right_x, y + 28), data.hero_name or "英雄")
    chips = [_name_of(data.mode, data.battle_tid), data.season]
    chip_x = right_x
    for chip in chips:
        if not chip:
            continue
        chip_x += canvas.chip((chip_x, y + 76), chip, 20) + 12
    half_w = (right_w - 14) // 2
    canvas.card((right_x, y + 130, right_x + half_w, y + 240), radius=16, fill=CARD_HI, alpha=170, outline=None)
    canvas.text((right_x + 20, y + 150), "场次", 20, SUBTEXT, 500)
    canvas.text((right_x + 20, y + 182), data.game_count or "-", 36, TEXT, 700)
    canvas.card(
        (right_x + half_w + 14, y + 130, right_x + right_w, y + 240), radius=16, fill=CARD_HI, alpha=170, outline=None
    )
    canvas.text((right_x + half_w + 34, y + 150), "场均伤害", 20, SUBTEXT, 500)
    canvas.text((right_x + half_w + 34, y + 182), data.avg_damage or "-", 36, TEXT, 700)
    grid_top = y + 260
    for index, item in enumerate(stats):
        column = index % 2
        row = index // 2
        x = right_x + column * (half_w + 14)
        cell_y = grid_top + row * (84 + 12)
        canvas.card((x, cell_y, x + half_w, cell_y + 84), radius=14, fill=CARD_HI, alpha=150, outline=None)
        canvas.text((x + 18, cell_y + 18), canvas.fit(item.desc, 18, half_w - 36, 500), 18, SUBTEXT, 500)
        canvas.text((x + 18, cell_y + 44), canvas.fit(item.value, 26, half_w - 36, 700), 26, TEXT, 700)
    y += card_h + 28
    if matches:
        _match_rows(canvas, y, "近期对局", matches, icons, [], False)
    return canvas.image


async def hero_panel(data: HeroStatisticResult, viewer: Image.Image | None = None) -> Image.Image:
    art = await base_art()
    splash = await fetch(data.bg_img, "bg")
    hero_img = await fetch(data.hero_img)
    matches = data.match_list[:5]
    icons = await fetch_many([item.hero_avatar for item in matches])
    return await _draw_hero(data, art, splash, hero_img, icons)


@to_thread
def _draw_weapons(
    data: WeaponStatisticResult,
    art: BaseArt,
    title: str,
    icons: list[Image.Image | None],
) -> Image.Image:
    weapons = data.weapons[:10]
    body = 56 + len(weapons) * 92 if weapons else 0
    height = 40 + 96 + 28 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    canvas.title((PAD, 40), title)
    canvas.text((WIDTH - PAD, 58), f"共 {len(data.weapons)} 把武器", 22, SUBTEXT, 500, "rm")
    top = 40 + 96
    for index, weapon in enumerate(weapons):
        row_y = top + index * 92
        canvas.card((PAD, row_y, WIDTH - PAD, row_y + 80), radius=16, fill=CARD_HI, alpha=170, outline=None)
        icon = icons[index] if index < len(icons) else None
        canvas.paste(None if icon is None else brighten(icon), (PAD + 18, row_y + 16), (120, 48))
        canvas.text((PAD + 160, row_y + 24), weapon.name, 24, TEXT, 630, "lm")
        canvas.text(
            (PAD + 160, row_y + 54),
            f"场次 {weapon.data.game_count}　击杀 {weapon.data.kill_times}　最高伤害 {weapon.data.max_weapon_damage}",
            18,
            SUBTEXT,
            500,
            "lm",
        )
        canvas.text((WIDTH - PAD - 24, row_y + 24), f"场均伤害 {weapon.data.avg_damage}", 22, GOLD, 630, "rm")
        canvas.bar((PAD + 160, row_y + 68, WIDTH - PAD - 24, row_y + 74), _to_float(weapon.data.percent), CRIMSON)
    return canvas.image


async def weapon_panel(data: WeaponStatisticResult, title: str) -> Image.Image:
    art = await base_art()
    icons = await fetch_many([item.img for item in data.weapons[:10]])
    return await _draw_weapons(data, art, title, icons)


@to_thread
def _draw_friends(
    data: FriendsResult,
    art: BaseArt,
    avatars: list[Image.Image | None],
    level_icons: list[Image.Image | None],
) -> Image.Image:
    seen: set[str] = set()
    friends: list[FriendItem] = []
    for friend in data.friends:
        if friend.role_id in seen:
            continue
        seen.add(friend.role_id)
        friends.append(friend)
    friends = friends[:15]
    body = 56 + len(friends) * ROW_H - 12 if friends else 0
    height = 40 + 96 + 28 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    canvas.title((PAD, 40), "好友列表")
    canvas.text((WIDTH - PAD, 58), f"共 {len(friends)} 人", 22, SUBTEXT, 500, "rm")
    top = 40 + 96
    for index, friend in enumerate(friends):
        row_y = top + index * ROW_H
        canvas.card((PAD, row_y, WIDTH - PAD, row_y + 76), radius=16, fill=CARD_HI, alpha=170, outline=None)
        avatar = avatars[index] if index < len(avatars) else None
        canvas.avatar(avatar, (PAD + 48, row_y + 38), 52, GOLD, 3, fallback=friend.role_name)
        canvas.text((PAD + 96, row_y + 22), canvas.fit(friend.role_name, 24, 300), 24, TEXT, 630, "lm")
        canvas.text((PAD + 96, row_y + 54), canvas.fit(f"编号 {friend.role_id}", 18, 330, 500), 18, MUTED, 500, "lm")
        level_icon = level_icons[index] if index < len(level_icons) else None
        canvas.paste(level_icon, (PAD + 440, row_y + 16), (44, 44))
        canvas.text((PAD + 496, row_y + 38), friend.level_name, 22, GOLD, 630, "lm")
        canvas.text((WIDTH - PAD - 24, row_y + 38), f"{friend.rank_score} 分", 26, TEXT, 700, "rm")
    return canvas.image


async def friends_panel(data: FriendsResult) -> Image.Image:
    art = await base_art()
    seen: set[str] = set()
    friends: list[FriendItem] = []
    for friend in data.friends:
        if friend.role_id in seen:
            continue
        seen.add(friend.role_id)
        friends.append(friend)
    friends = friends[:15]
    avatars = await fetch_many([item.role_avatar or item.avatar for item in friends])
    level_icons = await fetch_many([item.level_img for item in friends])
    return await _draw_friends(data, art, avatars, level_icons)


@to_thread
def _draw_leaderboard(
    data: LeaderboardsResult,
    art: BaseArt,
    avatars: list[Image.Image | None],
    level_icons: list[Image.Image | None],
) -> Image.Image:
    users = data.user_list[:10]
    body = 56 + len(users) * ROW_H - 12 if users else 0
    height = 40 + 96 + 28 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    title = f"{_name_of(data.mode, data.battle_tid)} · {_name_of(data.types, data.boards_type)}"
    canvas.title((PAD, 40), canvas.fit(title, 28, WIDTH - PAD * 2 - 40, 700))
    canvas.text((WIDTH - PAD, 58), "TOP 10", 22, GOLD, 700, "rm")
    top = 40 + 96
    for index, user in enumerate(users):
        row_y = top + index * ROW_H
        canvas.card((PAD, row_y, WIDTH - PAD, row_y + 76), radius=16, fill=CARD_HI, alpha=170, outline=None)
        rank_color = GOLD if index < 3 else SUBTEXT
        canvas.text((PAD + 34, row_y + 38), str(index + 1), 30, rank_color, 700, "mm")
        avatar = avatars[index] if index < len(avatars) else None
        canvas.avatar(avatar, (PAD + 96, row_y + 38), 52, rank_color, 3, fallback=user.role_name)
        canvas.text((PAD + 144, row_y + 22), canvas.fit(user.role_name, 24, 230), 24, TEXT, 630, "lm")
        level_icon = level_icons[index] if index < len(level_icons) else None
        canvas.paste(level_icon, (PAD + 144, row_y + 36), (30, 30))
        canvas.text((PAD + 182, row_y + 52), canvas.fit(f"编号 {user.role_id}", 15, 300, 500), 15, MUTED, 500, "lm")
        canvas.text((PAD + 500, row_y + 26), "分数", 18, MUTED, 500, "lm")
        canvas.text((PAD + 500, row_y + 54), user.rank_score, 24, GOLD, 700, "lm")
        canvas.text((PAD + 650, row_y + 26), "胜率", 18, MUTED, 500, "lm")
        canvas.text((PAD + 650, row_y + 54), user.win_rate, 22, TEXT, 630, "lm")
        canvas.text((PAD + 790, row_y + 26), "场均伤害", 18, MUTED, 500, "lm")
        canvas.text((PAD + 790, row_y + 54), user.avg_damage, 22, TEXT, 630, "lm")
        canvas.text((WIDTH - PAD - 24, row_y + 26), "场均恢复", 18, MUTED, 500, "rm")
        canvas.text((WIDTH - PAD - 24, row_y + 54), user.avg_cure, 22, TEXT, 630, "rm")
    return canvas.image


async def leaderboard_panel(data: LeaderboardsResult) -> Image.Image:
    art = await base_art()
    users = data.user_list[:10]
    avatars = await fetch_many([item.avatar for item in users])
    level_icons = await fetch_many([item.level_img for item in users])
    return await _draw_leaderboard(data, art, avatars, level_icons)


@to_thread
def _draw_hero_leaderboard(
    data: HeroLeaderboardsResult,
    art: BaseArt,
    icons: list[Image.Image | None],
) -> Image.Image:
    heroes = data.hero_list[:10]
    body = 56 + len(heroes) * ROW_H - 12 if heroes else 0
    height = 40 + 96 + 28 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    title = f"{_name_of(data.mode, data.battle_tid)} · {_name_of(data.levels, data.level)}"
    canvas.title((PAD, 40), canvas.fit(title, 28, WIDTH - PAD * 2 - 40, 700))
    canvas.text((WIDTH - PAD, 58), "英雄选取率", 22, GOLD, 700, "rm")
    top = 40 + 96
    for index, hero in enumerate(heroes):
        row_y = top + index * ROW_H
        canvas.card((PAD, row_y, WIDTH - PAD, row_y + 76), radius=16, fill=CARD_HI, alpha=170, outline=None)
        rank_color = GOLD if index < 3 else SUBTEXT
        canvas.text((PAD + 34, row_y + 38), str(index + 1), 30, rank_color, 700, "mm")
        icon = icons[index] if index < len(icons) else None
        if icon is not None:
            canvas.paste(cover(icon, (56, 56)), (PAD + 68, row_y + 10), radius=12)
        hero_name = canvas.fit(hero.name, 24, 220)
        canvas.text((PAD + 144, row_y + 22), hero_name, 24, TEXT, 630, "lm")
        if hero.hero_id:
            canvas.text(
                (PAD + 154 + canvas.width_of(hero_name, 24), row_y + 24),
                f"编号 {hero.hero_id}",
                14,
                MUTED,
                500,
                "lm",
            )
        canvas.bar((PAD + 144, row_y + 46, PAD + 520, row_y + 58), _to_float(hero.pick_rate) / 100, CRIMSON)
        canvas.text((PAD + 540, row_y + 52), f"{hero.pick_rate}%", 22, GOLD, 700, "lm")
        canvas.text((PAD + 700, row_y + 26), "前五率", 18, MUTED, 500, "lm")
        canvas.text((PAD + 700, row_y + 54), hero.rank_le5_rate, 22, TEXT, 630, "lm")
        canvas.text((WIDTH - PAD - 24, row_y + 26), "夺冠率", 18, MUTED, 500, "rm")
        canvas.text((WIDTH - PAD - 24, row_y + 54), hero.rank_1_rate, 22, TEXT, 630, "rm")
    return canvas.image


async def hero_leaderboard_panel(data: HeroLeaderboardsResult) -> Image.Image:
    art = await base_art()
    icons = await fetch_many([item.img for item in data.hero_list[:10]])
    return await _draw_hero_leaderboard(data, art, icons)


def _trend_chart(canvas: Canvas, y: int, title: str, items: list[DayValue], color: tuple[int, int, int]) -> int:
    canvas.title((PAD, y), title)
    box = (PAD, y + 56, WIDTH - PAD, y + 296)
    values = [_to_float(item.value) for item in items]
    labels = [items[0].day, items[-1].day] if items else ["", ""]
    canvas.line_chart(box, values, labels, color)
    return y + 296


@to_thread
def _draw_trend(
    data: HeroTrendResult,
    art: BaseArt,
    hero_img: Image.Image | None,
    talent_icons: list[Image.Image | None],
) -> Image.Image:
    charts: list[tuple[str, list[DayValue], tuple[int, int, int]]] = [
        ("选取率", data.pick_rate_list, CRIMSON),
        ("前五率", data.rank_le5_rate_list, GOLD),
        ("夺冠率", data.rank_1_rate_list, JADE),
    ]
    charts = [item for item in charts if len(item[1]) > 1]
    recommends = data.imprinting_recommend[:3]
    combo_h = 56 + len(recommends) * 124 if recommends else 0
    height = 40 + 150 + sum(296 + 28 for _ in charts) + (combo_h + 28 if combo_h else 0) + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    canvas.avatar(hero_img, (PAD + 70, 40 + 70), 120, fallback=data.hero_name)
    canvas.text((PAD + 160, 40 + 30), canvas.fit(data.hero_name, 44, 520, 700), 44, TEXT, 700, "lm")
    chips = [_name_of(data.mode, data.battle_tid), _name_of(data.levels, data.level)]
    chip_x = PAD + 160
    for chip in chips:
        if not chip:
            continue
        chip_x += canvas.chip((chip_x, 40 + 84), chip, 20) + 12
    if art.logo is not None:
        logo_width = 220
        logo_height = max(1, int(art.logo.height * logo_width / art.logo.width))
        canvas.paste(art.logo, (WIDTH - PAD - logo_width, 48), (logo_width, logo_height))
    y = 40 + 150
    for title, items, color in charts:
        y = _trend_chart(canvas, y, title, items, color) + 28
    if recommends:
        canvas.title((PAD, y), "印记推荐")
        top = y + 56
        offset = 0
        for recommend in recommends:
            canvas.card((PAD, top, WIDTH - PAD, top + 110), radius=16, fill=CARD_HI, alpha=170, outline=None)
            canvas.text((PAD + 22, top + 26), f"选取率 {recommend.pick_rate}", 22, GOLD, 700, "lm")
            canvas.text((PAD + 22, top + 62), f"平均排名 {recommend.avg_rank}", 20, SUBTEXT, 500, "lm")
            icon_x = PAD + 260
            for item in recommend.imprinting_list[:6]:
                icon = talent_icons[offset] if offset < len(talent_icons) else None
                offset += 1
                canvas.paste(icon, (icon_x, top + 20), (70, 70), radius=12)
                canvas.text((icon_x + 35, top + 100), canvas.fit(item.name, 16, 120, 500), 16, MUTED, 500, "mm")
                icon_x += 124
            top += 124
        y = top + 28
    return canvas.image


async def trend_panel(data: HeroTrendResult) -> Image.Image:
    art = await base_art()
    hero_img = await fetch(data.hero_avatar)
    urls: list[str] = []
    for recommend in data.imprinting_recommend[:3]:
        urls.extend(item.img for item in recommend.imprinting_list[:6])
    icons = await fetch_many(urls)
    return await _draw_trend(data, art, hero_img, icons)


@to_thread
def _draw_follow_list(data: FollowListResult, art: BaseArt, avatars: list[Image.Image | None]) -> Image.Image:
    users = data.user_list[:15]
    body = 56 + len(users) * ROW_H - 12 if users else 0
    height = 40 + 96 + 28 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    canvas.title((PAD, 40), "关注列表")
    canvas.text((WIDTH - PAD, 58), f"共 {len(data.user_list)} 人", 22, SUBTEXT, 500, "rm")
    top = 40 + 96
    for index, user in enumerate(users):
        row_y = top + index * ROW_H
        canvas.card((PAD, row_y, WIDTH - PAD, row_y + 76), radius=16, fill=CARD_HI, alpha=170, outline=None)
        avatar = avatars[index] if index < len(avatars) else None
        canvas.avatar(avatar, (PAD + 48, row_y + 38), 52, GOLD, 3, fallback=user.role_name)
        canvas.text((PAD + 96, row_y + 22), canvas.fit(user.role_name, 24, 380), 24, TEXT, 630, "lm")
        canvas.text((PAD + 96, row_y + 54), f"编号 {user.role_id}", 18, MUTED, 500, "lm")
        canvas.text((WIDTH - PAD - 24, row_y + 38), f"区服 {user.server}", 20, SUBTEXT, 500, "rm")
    return canvas.image


async def follow_list_panel(data: FollowListResult) -> Image.Image:
    art = await base_art()
    avatars = await fetch_many([item.avatar for item in data.user_list[:15]])
    return await _draw_follow_list(data, art, avatars)


def _recent_as_match(item: RecentMatch) -> MatchItem:
    return MatchItem(
        match_id=item.match_id,
        time=item.time,
        rank=item.rank,
        kill_times=item.kill_times,
        damage=item.damage,
        cure=item.cure,
        shock_count=item.shock_count,
        total_live_time=item.total_live_time,
        rating_delta=item.rating_delta,
        battle_tid=item.battle_tid,
        hero_id=item.hero_id,
        hero_avatar=item.hero_avatar,
        map_name=item.map_name,
        teammates=list(item.teammates),
    )


@to_thread
def _draw_recent_matches(
    data: RecentMatchesResult,
    art: BaseArt,
    icons: list[Image.Image | None],
    mate_icons: list[Image.Image | None],
) -> Image.Image:
    matches = [_recent_as_match(item) for item in data.matches[:10]]
    body = _match_rows_height(matches)
    height = 40 + 96 + 28 + body + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    canvas.title((PAD, 40), "近期对局")
    canvas.text((WIDTH - PAD, 58), data.player_info.name, 22, GOLD, 630, "rm")
    if matches:
        _match_rows(canvas, 40 + 96, f"最近 {len(matches)} 场对局", matches, icons, mate_icons, True)
    return canvas.image


async def recent_matches_panel(data: RecentMatchesResult) -> Image.Image:
    art = await base_art()
    matches = [_recent_as_match(item) for item in data.matches[:10]]
    icons = await fetch_many([item.hero_avatar for item in matches])
    mate_icons = await fetch_many(_mate_urls(matches))
    return await _draw_recent_matches(data, art, icons, mate_icons)


@to_thread
def _draw_status(
    info: BasicInfoResult,
    certify: CertifyResult,
    heybox_id: str,
    art: BaseArt,
    avatar: Image.Image | None,
) -> Image.Image:
    height = 40 + 240 + 28 + 190 + 30
    canvas = Canvas(WIDTH, height, art.backdrop)
    canvas.card((PAD, 40, WIDTH - PAD, 40 + 240))
    canvas.avatar(avatar, (PAD + 110, 40 + 120), 150, fallback=info.nickname)
    canvas.text((PAD + 220, 40 + 70), canvas.fit(info.nickname or "未登录", 44, 520, 700), 44, TEXT, 700, "lm")
    canvas.text((PAD + 220, 40 + 130), f"heybox_id {heybox_id}", 24, GOLD, 630, "lm")
    canvas.text((PAD + 220, 40 + 176), "小黑盒登录态有效", 20, JADE, 500, "lm")
    if art.logo is not None:
        logo_width = 200
        logo_height = max(1, int(art.logo.height * logo_width / art.logo.width))
        canvas.paste(art.logo, (WIDTH - PAD - logo_width - 20, 40 + 30), (logo_width, logo_height))
    top = 40 + 240 + 28
    canvas.card((PAD, top, WIDTH - PAD, top + 190))
    canvas.title((PAD + 28, top + 24), "绑定角色")
    canvas.text((PAD + 28, top + 96), certify.role_name or "未绑定", 40, TEXT, 700, "lm")
    canvas.text((PAD + 28, top + 150), f"认证武器：{certify.weapon_desc or '无'}", 24, GOLD, 630, "lm")
    return canvas.image


async def status_panel(info: BasicInfoResult, certify: CertifyResult, heybox_id: str) -> Image.Image:
    art = await base_art()
    avatar = await fetch(info.avatar)
    return await _draw_status(info, certify, heybox_id, art, avatar)


__all__ = [
    "home_panel",
    "hero_panel",
    "trend_panel",
    "status_panel",
    "friends_panel",
    "weapon_panel",
    "hero_list_panel",
    "follow_list_panel",
    "match_list_panel",
    "leaderboard_panel",
    "match_detail_panel",
    "recent_matches_panel",
    "hero_leaderboard_panel",
]
