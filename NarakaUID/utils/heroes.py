from __future__ import annotations

from typing import Final

from pydantic import Field

from gsuid_core.pool import to_thread

from .api import HeyboxError, HeyboxSession, get_hero_leaderboards
from .models import HeyboxModel
from .resource.RESOURCE_PATH import MAIN_PATH

HERO_CACHE_PATH = MAIN_PATH / "heroes.json"
HERO_NOT_FOUND: Final[str] = "没找到这个英雄，名字打完整一点试试"

_HEROES: list[HeroRef] | None = None
_FETCHED: bool = False


class HeroRef(HeyboxModel):
    hero_id: str = ""
    name: str = ""
    img: str = ""


class HeroCacheFile(HeyboxModel):
    heroes: list[HeroRef] = Field(default_factory=list)


@to_thread
def _read_heroes() -> list[HeroRef]:
    if not HERO_CACHE_PATH.exists():
        return []
    return HeroCacheFile.model_validate_json(HERO_CACHE_PATH.read_text(encoding="utf-8")).heroes


@to_thread
def _write_heroes(heroes: list[HeroRef]) -> None:
    HERO_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    HERO_CACHE_PATH.write_text(HeroCacheFile(heroes=heroes).model_dump_json(indent=2), encoding="utf-8")


async def _fetch_heroes(session: HeyboxSession) -> list[HeroRef]:
    global _HEROES, _FETCHED
    data = await get_hero_leaderboards(session)
    heroes = [HeroRef(hero_id=item.hero or item.hero_id, name=item.name, img=item.img) for item in data.hero_list]
    _HEROES = [hero for hero in heroes if hero.name and hero.hero_id]
    _FETCHED = True
    await _write_heroes(_HEROES)
    return _HEROES


async def roster(session: HeyboxSession) -> list[HeroRef]:
    global _HEROES
    if _HEROES is None:
        _HEROES = await _read_heroes()
    if not _HEROES and not _FETCHED:
        _HEROES = await _fetch_heroes(session)
    return _HEROES


def _match(heroes: list[HeroRef], name: str) -> HeroRef | None:
    for hero in heroes:
        if hero.name == name or hero.hero_id == name:
            return hero
    hits = [hero for hero in heroes if name in hero.name]
    if not hits:
        return None
    return min(hits, key=lambda hero: len(hero.name))


async def hero_id(session: HeyboxSession, name: str) -> str:
    if name.isdigit():
        return name
    found = _match(await roster(session), name)
    if found is None:
        found = _match(await _fetch_heroes(session), name)
    if found is None:
        raise HeyboxError(HERO_NOT_FOUND)
    return found.hero_id


async def hero_icon(session: HeyboxSession, value: str) -> str:
    for hero in await roster(session):
        if hero.hero_id == value:
            return hero.img
    return ""
