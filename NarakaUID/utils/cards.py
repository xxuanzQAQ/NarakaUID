from __future__ import annotations

from io import BytesIO

from PIL import Image

from gsuid_core.pool import to_thread

from .draw import PAD, TEXT, MUTED, WIDTH, CRIMSON, SUBTEXT, Canvas
from .assets import base_art


def _wrap(canvas: Canvas, value: str, size: int, limit: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for char in value:
        if char == "\n":
            lines.append(current)
            current = ""
            continue
        if current and canvas.width_of(f"{current}{char}", size) > limit:
            lines.append(current)
            current = char
        else:
            current = f"{current}{char}"
    if current:
        lines.append(current)
    return lines or [""]


@to_thread
def _draw_notice(title: str, message: str) -> Image.Image:
    lines = _wrap(Canvas(WIDTH, 1, None), message, 24, WIDTH - PAD * 2 - 72)[:4]
    card_h = 120 + len(lines) * 36
    canvas = Canvas(WIDTH, 40 + card_h + 30, None)
    canvas.card((PAD, 40, WIDTH - PAD, 40 + card_h))
    canvas.draw.rectangle((PAD, 40, PAD + 8, 40 + card_h), fill=CRIMSON)
    canvas.text((PAD + 36, 96), title, 34, TEXT, 700, "lm")
    for index, line in enumerate(lines):
        canvas.text((PAD + 36, 148 + index * 36), line, 24, SUBTEXT, 500, "lm")
    return canvas.image


async def notice_panel(message: str, title: str = "操作未完成") -> Image.Image:
    return await _draw_notice(title, message)


@to_thread
def _draw_login(qr: bytes, expire: int, backdrop: Image.Image | None) -> Image.Image:
    height = 40 + 90 + 28 + 520 + 30
    canvas = Canvas(WIDTH, height, backdrop)
    canvas.text((PAD, 40 + 30), "扫码登录小黑盒", 44, TEXT, 700, "lm")
    canvas.text((PAD, 40 + 78), f"使用小黑盒 App 扫一扫 · 有效期 {expire} 秒", 22, SUBTEXT, 500, "lm")
    top = 40 + 90 + 28
    canvas.card((PAD, top, WIDTH - PAD, top + 520))
    with Image.open(BytesIO(qr)) as code:
        piece = code.convert("RGB").resize((440, 440), Image.Resampling.NEAREST)
    canvas.image.paste(piece, ((WIDTH - 440) // 2, top + 40))
    canvas.text((WIDTH // 2, top + 490), "扫码后在手机端确认登录", 20, MUTED, 500, "mm")
    return canvas.image


async def login_panel(qr: bytes, expire: int) -> Image.Image:
    art = await base_art()
    return await _draw_login(qr, expire, art.backdrop)
