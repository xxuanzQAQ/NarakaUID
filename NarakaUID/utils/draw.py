from __future__ import annotations

from typing import Final
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageStat, ImageChops, ImageFilter

from gsuid_core.utils.fonts.fonts import core_font

WIDTH: Final[int] = 1080
PAD: Final[int] = 36
GAP: Final[int] = 24

INK: Final[tuple[int, int, int]] = (13, 14, 19)
CARD: Final[tuple[int, int, int]] = (24, 26, 34)
CARD_HI: Final[tuple[int, int, int]] = (34, 37, 49)
LINE: Final[tuple[int, int, int]] = (58, 62, 78)
GOLD: Final[tuple[int, int, int]] = (227, 184, 102)
CRIMSON: Final[tuple[int, int, int]] = (200, 50, 43)
TEXT: Final[tuple[int, int, int]] = (236, 238, 245)
SUBTEXT: Final[tuple[int, int, int]] = (170, 176, 194)
MUTED: Final[tuple[int, int, int]] = (112, 118, 136)
JADE: Final[tuple[int, int, int]] = (92, 201, 139)

GRADE_COLORS: Final[dict[str, tuple[int, int, int]]] = {
    "S": (255, 200, 87),
    "A": (242, 104, 74),
    "B": (79, 168, 245),
    "C": (92, 201, 139),
    "D": (138, 147, 166),
}


@lru_cache(maxsize=64)
def font(size: int, weight: int = 630) -> ImageFont.FreeTypeFont:
    return core_font(size, weight=float(weight))


def grade_color(grade: str) -> tuple[int, int, int]:
    if grade in GRADE_COLORS:
        return GRADE_COLORS[grade]
    return SUBTEXT


def parse_color(value: str) -> tuple[int, int, int] | None:
    parts = [part.strip() for part in value.strip().strip("()").split(",")]
    if len(parts) < 3:
        return None
    try:
        red, green, blue = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None
    return (max(0, min(255, red)), max(0, min(255, green)), max(0, min(255, blue)))


def _shade(width: int, height: int, top: int, bottom: int) -> Image.Image:
    ramp = Image.new("L", (1, height))
    last = max(1, height - 1)
    ramp.putdata([top + (bottom - top) * index // last for index in range(height)])
    return ramp.resize((width, height), Image.Resampling.BILINEAR)


def build_backdrop(art: Image.Image | None, width: int, height: int) -> Image.Image:
    if art is None:
        base = Image.new("RGB", (width, height), INK)
    else:
        source = art.convert("RGB")
        scale = max(width / source.width, height / source.height)
        resized = source.resize(
            (max(1, int(source.width * scale)), max(1, int(source.height * scale))),
            Image.Resampling.LANCZOS,
        )
        left = (resized.width - width) // 2
        top = (resized.height - height) // 2
        base = resized.crop((left, top, left + width, top + height))
    small = base.resize((max(1, width // 4), max(1, height // 4)), Image.Resampling.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(5))
    base = small.resize((width, height), Image.Resampling.BILINEAR)
    shade = _shade(width, height, 150, 238)
    return Image.composite(Image.new("RGB", (width, height), INK), base, shade)


def _mask(size: tuple[int, int], radius: int, corners: str = "ltrb") -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    width, height = size
    if "l" not in corners:
        draw.rectangle((0, 0, radius, height), fill=255)
    if "r" not in corners:
        draw.rectangle((width - radius - 1, 0, width, height), fill=255)
    if "t" not in corners:
        draw.rectangle((0, 0, width, radius), fill=255)
    if "b" not in corners:
        draw.rectangle((0, height - radius - 1, width, height), fill=255)
    return mask


def cover(image: Image.Image, size: tuple[int, int], align: str = "center") -> Image.Image:
    scale = max(size[0] / image.width, size[1] / image.height)
    resized = image.resize(
        (max(1, int(image.width * scale)), max(1, int(image.height * scale))),
        Image.Resampling.LANCZOS,
    )
    left = (resized.width - size[0]) // 2
    top = 0 if align == "top" else (resized.height - size[1]) // 2
    return resized.crop((left, top, left + size[0], top + size[1]))


def dim(image: Image.Image, alpha: int) -> Image.Image:
    piece = image.convert("RGBA")
    return Image.alpha_composite(piece, Image.new("RGBA", piece.size, (*INK, alpha)))


def brighten(image: Image.Image) -> Image.Image:
    piece = image.convert("RGBA")
    small = piece.resize((48, 48), Image.Resampling.BILINEAR)
    alpha = small.getchannel("A")
    alpha_mean = ImageStat.Stat(alpha).mean[0]
    if alpha_mean <= 0:
        return piece
    weighted = ImageChops.multiply(small.convert("RGB"), Image.merge("RGB", (alpha, alpha, alpha)))
    luminance = sum(ImageStat.Stat(weighted).mean) / 3 / alpha_mean * 255
    if luminance >= 96:
        return piece
    inverted = ImageChops.invert(piece.convert("RGB"))
    inverted.putalpha(piece.getchannel("A"))
    return inverted


class Canvas:
    def __init__(self, width: int, height: int, backdrop: Image.Image | None = None) -> None:
        self.width = width
        self.height = height
        self.image = build_backdrop(backdrop, width, height)
        self.draw = ImageDraw.Draw(self.image, "RGBA")

    def card(
        self,
        box: tuple[int, int, int, int],
        radius: int = 20,
        fill: tuple[int, int, int] = CARD,
        alpha: int = 205,
        outline: tuple[int, int, int] | None = LINE,
        width: int = 2,
    ) -> None:
        self.draw.rounded_rectangle(
            box,
            radius=radius,
            fill=(*fill, alpha),
            outline=None if outline is None else (*outline, 255),
            width=width,
        )

    def text(
        self,
        xy: tuple[int, int],
        value: str,
        size: int,
        fill: tuple[int, int, int] = TEXT,
        weight: int = 630,
        anchor: str = "la",
    ) -> None:
        self.draw.text(xy, value, font=font(size, weight), fill=fill, anchor=anchor)

    def width_of(self, value: str, size: int, weight: int = 630) -> int:
        return int(font(size, weight).getlength(value))

    def fit(self, value: str, size: int, limit: int, weight: int = 630) -> str:
        if self.width_of(value, size, weight) <= limit:
            return value
        low = 0
        high = len(value)
        while low < high:
            middle = (low + high + 1) // 2
            if self.width_of(f"{value[:middle]}…", size, weight) <= limit:
                low = middle
            else:
                high = middle - 1
        return f"{value[:low]}…"

    def title(self, xy: tuple[int, int], value: str) -> None:
        x, y = xy
        self.draw.rectangle((x, y + 5, x + 6, y + 29), fill=CRIMSON)
        self.text((x + 20, y), value, 28, TEXT, 700)

    def paste(
        self,
        image: Image.Image | None,
        xy: tuple[int, int],
        size: tuple[int, int] | None = None,
        radius: int = 0,
        corners: str = "ltrb",
    ) -> None:
        if image is None:
            return
        piece = image.convert("RGBA")
        if size is not None and (piece.width, piece.height) != size:
            piece = piece.resize(size, Image.Resampling.LANCZOS)
        if radius:
            piece.putalpha(ImageChops.multiply(piece.getchannel("A"), _mask(piece.size, radius, corners)))
        self.image.paste(piece, xy, piece)

    def avatar(
        self,
        image: Image.Image | None,
        center: tuple[int, int],
        diameter: int,
        ring: tuple[int, int, int] = GOLD,
        ring_width: int = 4,
        fallback: str = "",
    ) -> None:
        cx, cy = center
        radius = diameter // 2
        outer = radius + ring_width
        self.draw.ellipse((cx - outer, cy - outer, cx + outer, cy + outer), fill=ring)
        self.draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=INK)
        if image is None:
            if fallback:
                self.text((cx, cy), fallback[0], int(diameter * 0.44), SUBTEXT, 700, "mm")
            return
        piece = image.convert("RGBA").resize((diameter, diameter), Image.Resampling.LANCZOS)
        mask = Image.new("L", (diameter, diameter), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, diameter - 1, diameter - 1), fill=255)
        piece.putalpha(ImageChops.multiply(piece.getchannel("A"), mask))
        self.image.paste(piece, (cx - radius, cy - radius), piece)

    def bar(
        self,
        box: tuple[int, int, int, int],
        ratio: float,
        fill: tuple[int, int, int],
        track: tuple[int, int, int] = LINE,
    ) -> None:
        x0, y0, x1, y1 = box
        radius = (y1 - y0) // 2
        self.draw.rounded_rectangle(box, radius=radius, fill=track)
        if ratio <= 0:
            return
        length = max(4, int((x1 - x0) * min(1.0, ratio)))
        self.draw.rounded_rectangle((x0, y0, x0 + length, y1), radius=min(radius, length // 2), fill=fill)

    def ring(
        self,
        center: tuple[int, int],
        radius: int,
        width: int,
        ratio: float,
        fill: tuple[int, int, int],
        track: tuple[int, int, int] = LINE,
    ) -> None:
        cx, cy = center
        box = (cx - radius, cy - radius, cx + radius, cy + radius)
        self.draw.arc(box, 0, 360, fill=track, width=width)
        if ratio > 0:
            self.draw.arc(box, -90, -90 + 360 * min(1.0, ratio), fill=fill, width=width)

    def chip(
        self,
        xy: tuple[int, int],
        value: str,
        size: int = 22,
        fill: tuple[int, int, int] = CARD_HI,
        color: tuple[int, int, int] = SUBTEXT,
        padding: int = 14,
    ) -> int:
        x, y = xy
        width = self.width_of(value, size) + padding * 2
        height = size + 16
        self.draw.rounded_rectangle((x, y, x + width, y + height), radius=height // 2, fill=fill)
        self.text((x + padding, y + height // 2), value, size, color, 630, "lm")
        return width

    def badge(self, center: tuple[int, int], value: str, size: int = 26) -> None:
        cx, cy = center
        color = grade_color(value)
        half = size // 2 + 8
        self.draw.rounded_rectangle(
            (cx - half, cy - half, cx + half, cy + half),
            radius=8,
            fill=(*color, 40),
            outline=color,
            width=2,
        )
        self.text((cx, cy), value, size, color, 700, "mm")

    def line_chart(
        self,
        box: tuple[int, int, int, int],
        values: list[float],
        labels: list[str],
        color: tuple[int, int, int] = GOLD,
    ) -> None:
        x0, y0, x1, y1 = box
        if len(values) < 2:
            return
        low = min(values)
        high = max(values)
        span = high - low or 1.0
        self.card(box, radius=16, alpha=170)
        plot_left = x0 + 28
        plot_right = x1 - 28
        plot_top = y0 + 40
        plot_bottom = y1 - 44
        for index in range(5):
            line_y = plot_top + (plot_bottom - plot_top) * index // 4
            self.draw.line((plot_left, line_y, plot_right, line_y), fill=(*LINE, 110), width=1)
        count = len(values)
        points: list[tuple[int, int]] = []
        for index, value in enumerate(values):
            point_x = plot_left + (plot_right - plot_left) * index // (count - 1)
            point_y = plot_bottom - int((value - low) / span * (plot_bottom - plot_top))
            points.append((point_x, point_y))
        polygon = [(points[0][0], plot_bottom), *points, (points[-1][0], plot_bottom)]
        self.draw.polygon(polygon, fill=(*color, 38))
        self.draw.line(points, fill=color, width=4, joint="curve")
        step = max(1, count // 8)
        for point_x, point_y in points[::step]:
            self.draw.ellipse((point_x - 5, point_y - 5, point_x + 5, point_y + 5), fill=color)
        self.text((plot_left, y0 + 12), f"{high:.0f}", 18, SUBTEXT, 500, "la")
        self.text((plot_left, plot_bottom - 20), f"{low:.0f}", 18, SUBTEXT, 500, "la")
        self.text((plot_left, plot_bottom + 12), labels[0], 18, MUTED, 500, "la")
        self.text((plot_right, plot_bottom + 12), labels[-1], 18, MUTED, 500, "ra")
