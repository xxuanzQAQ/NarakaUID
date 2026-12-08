from __future__ import annotations

from pydantic import Field, BaseModel, ConfigDict


class HeyboxModel(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True, extra="ignore")


class Response(HeyboxModel):
    status: str = ""
    msg: str = ""


class OperationResult(HeyboxModel):
    state: str = ""
    btn_desc: str = ""
    update_time: str = ""


class OperationResponse(Response):
    result: OperationResult = Field(default_factory=OperationResult)


class KeyValue(HeyboxModel):
    key: str = ""
    value: str = ""


class StatItem(HeyboxModel):
    desc: str = ""
    value: str = ""
    grade: str = ""


class ScoreItem(HeyboxModel):
    name: str = ""
    score: str = ""


class PlayerInfo(HeyboxModel):
    name: str = ""
    nickname: str = ""
    avatar: str = ""
    rating: str = ""
    level: str = ""
    level_img: str = ""
    lv: str = ""
    game_id: str = ""


class ScoreInfo(HeyboxModel):
    composite_score: str = ""
    score_grade: str = ""
    score_list: list[ScoreItem] = Field(default_factory=list)
    stats: list[StatItem] = Field(default_factory=list)


class TeammateInfo(HeyboxModel):
    role_id: str = ""
    role_name: str = ""
    kill_times: str = ""
    damage: str = ""
    hero_name: str = ""
    hero_avatar: str = ""
    cure: str = ""
    shock_count: str = ""
    total_live_time: str = ""


class MatchItem(HeyboxModel):
    match_id: str = ""
    time: str = ""
    rank: str = ""
    total_users_count: str = ""
    battle_tid: str = ""
    play_mode: str = ""
    play_num: str = ""
    hero_id: str = ""
    hero_avatar: str = ""
    bg_color: str = ""
    rating: str = ""
    rating_delta: str = ""
    kill_times: str = ""
    damage: str = ""
    grade: str = ""
    scene: str = ""
    map_name: str = ""
    cure: str = ""
    shock_count: str = ""
    total_live_time: str = ""
    teammates: list[TeammateInfo] = Field(default_factory=list)


class RecentRank(HeyboxModel):
    match_id: str = ""
    rank: str = ""


class ScoreLineItem(HeyboxModel):
    level_img: str = ""
    day: str = ""
    value: str = ""
    level: str = ""


class HeroData(HeyboxModel):
    game_count: str = ""
    percent: str = ""
    use_percent: str = ""
    avg_damage: str = ""
    rank_1_rate: str = ""
    kd: str = ""


class HeroItem(HeyboxModel):
    hero_id: str = ""
    name: str = ""
    img: str = ""
    data: HeroData = Field(default_factory=HeroData)


class WeaponData(HeyboxModel):
    round: str = ""
    game_count: str = ""
    percent: str = ""
    avg_damage: str = ""
    max_weapon_damage: str = ""
    weapon_damage: str = ""
    max_kill: str = ""
    kill_times: str = ""
    avg_kill: str = ""
    dead: str = ""
    weapon_head_shot_count: str = ""
    weapon_avg_kill_damage: str = ""


class WeaponItem(HeyboxModel):
    weapon_id_id: str = ""
    weapon_id: str = ""
    name: str = ""
    img: str = ""
    data: WeaponData = Field(default_factory=WeaponData)


class FriendItem(HeyboxModel):
    index: str = ""
    heybox_id: str = ""
    username: str = ""
    avatar: str = ""
    role_id: str = ""
    server: str = ""
    role_name: str = ""
    role_avatar: str = ""
    rank_score: str = ""
    level_name: str = ""
    level_img: str = ""


class HomeResult(HeyboxModel):
    bind_account: str = ""
    server: str = ""
    server_desc: str = ""
    battle_tid: str = ""
    season: str = ""
    message: str = ""
    owner: str = ""
    role_id: str = ""
    certified: str = ""
    recent_avg_rank: str = ""
    player_info: PlayerInfo = Field(default_factory=PlayerInfo)
    score_info: ScoreInfo = Field(default_factory=ScoreInfo)
    mode: list[KeyValue] = Field(default_factory=list)
    seasons: list[KeyValue] = Field(default_factory=list)
    overview: list[StatItem] = Field(default_factory=list)
    matches: list[MatchItem] = Field(default_factory=list)
    recent_ranks: list[RecentRank] = Field(default_factory=list)
    score_line: list[ScoreLineItem] = Field(default_factory=list)
    heroes: list[HeroItem] = Field(default_factory=list)
    weapons: list[WeaponItem] = Field(default_factory=list)
    friends: list[FriendItem] = Field(default_factory=list)


class HomeResponse(Response):
    result: HomeResult = Field(default_factory=HomeResult)


class MatchListResult(HeyboxModel):
    player_info: PlayerInfo = Field(default_factory=PlayerInfo)
    match_list: list[MatchItem] = Field(default_factory=list)


class MatchListResponse(Response):
    result: MatchListResult = Field(default_factory=MatchListResult)


class DetailWeapon(HeyboxModel):
    name: str = ""
    img: str = ""
    per: str = ""
    damage: str = ""
    kill_times: str = ""


class SoulItem(HeyboxModel):
    name: str = ""
    img: str = ""
    bg: str = ""


class ImprintingItem(HeyboxModel):
    name: str = ""
    img: str = ""
    count: str = ""


class TagItem(HeyboxModel):
    name: str = ""
    img: str = ""
    desc: str = ""


class TeamPlayer(HeyboxModel):
    model_config = ConfigDict(coerce_numbers_to_str=True, extra="ignore", populate_by_name=True)

    role_id: str = ""
    server: str = ""
    server_id: str = ""
    role_name: str = ""
    is_self: bool = Field(default=False, alias="self")
    damage: str = ""
    per: str = ""
    cure: str = ""
    kill: str = ""
    shock: str = ""
    win_count: str = ""


class Team(HeyboxModel):
    rank: str = ""
    players: list[TeamPlayer] = Field(default_factory=list)


class MatchDetailResult(HeyboxModel):
    name: str = ""
    avatar: str = ""
    level: str = ""
    level_img: str = ""
    bg_img: str = ""
    play_mode: str = ""
    play_num: str = ""
    battle_tid: str = ""
    scene: str = ""
    map_name: str = ""
    time: str = ""
    rank: str = ""
    rating: str = ""
    rating_delta: str = ""
    grade: str = ""
    weapon_list: list[DetailWeapon] = Field(default_factory=list)
    soul_item_list: list[SoulItem] = Field(default_factory=list)
    imprinting_sequence_list: list[ImprintingItem] = Field(default_factory=list)
    all_team: list[Team] = Field(default_factory=list)
    data: list[StatItem] = Field(default_factory=list)
    tags: list[TagItem] = Field(default_factory=list)


class MatchDetailResponse(Response):
    result: MatchDetailResult = Field(default_factory=MatchDetailResult)


class HeroListResult(HeyboxModel):
    player_info: PlayerInfo = Field(default_factory=PlayerInfo)
    heroes: list[HeroItem] = Field(default_factory=list)


class HeroListResponse(Response):
    result: HeroListResult = Field(default_factory=HeroListResult)


class HeroStatisticResult(HeyboxModel):
    owner: str = ""
    bind_account: str = ""
    season: str = ""
    battle_tid: str = ""
    hero_name: str = ""
    hero_img: str = ""
    name: str = ""
    bg_img: str = ""
    color: str = ""
    color_opacity: str = ""
    game_count: str = ""
    avg_damage: str = ""
    mode: list[KeyValue] = Field(default_factory=list)
    data: list[StatItem] = Field(default_factory=list)
    match_list: list[MatchItem] = Field(default_factory=list)


class HeroStatisticResponse(Response):
    result: HeroStatisticResult = Field(default_factory=HeroStatisticResult)


class WeaponStatisticResult(HeyboxModel):
    owner: str = ""
    weapons: list[WeaponItem] = Field(default_factory=list)


class WeaponStatisticResponse(Response):
    result: WeaponStatisticResult = Field(default_factory=WeaponStatisticResult)


class FriendsResult(HeyboxModel):
    friends: list[FriendItem] = Field(default_factory=list)


class FriendsResponse(Response):
    result: FriendsResult = Field(default_factory=FriendsResult)


class RankUser(HeyboxModel):
    role_id: str = ""
    server: str = ""
    role_name: str = ""
    avatar: str = ""
    level: str = ""
    level_img: str = ""
    rank_score: str = ""
    win_rate: str = ""
    avg_damage: str = ""
    avg_cure: str = ""
    kill_times: str = ""
    game_count: str = ""


class LeaderboardsResult(HeyboxModel):
    battle_tid: str = ""
    boards_type: str = ""
    mode: list[KeyValue] = Field(default_factory=list)
    types: list[KeyValue] = Field(default_factory=list)
    user_list: list[RankUser] = Field(default_factory=list)


class LeaderboardsResponse(Response):
    result: LeaderboardsResult = Field(default_factory=LeaderboardsResult)


class HeroRankItem(HeyboxModel):
    hero: str = ""
    hero_id: str = ""
    name: str = ""
    img: str = ""
    pick_rate: str = ""
    percent: str = ""
    rank_le5_rate: str = ""
    rank_1_rate: str = ""


class HeroLeaderboardsResult(HeyboxModel):
    battle_tid: str = ""
    level: str = ""
    boards_type: str = ""
    mode: list[KeyValue] = Field(default_factory=list)
    levels: list[KeyValue] = Field(default_factory=list)
    types: list[KeyValue] = Field(default_factory=list)
    hero_list: list[HeroRankItem] = Field(default_factory=list)


class HeroLeaderboardsResponse(Response):
    result: HeroLeaderboardsResult = Field(default_factory=HeroLeaderboardsResult)


class DayValue(HeyboxModel):
    day: str = ""
    value: str = ""


class ImprintingRecommend(HeyboxModel):
    pick_rate: str = ""
    avg_rank: str = ""
    imprinting_list: list[ImprintingItem] = Field(default_factory=list)


class HeroTrendResult(HeyboxModel):
    hero_name: str = ""
    hero_avatar: str = ""
    hero_img: str = ""
    hero_url: str = ""
    battle_tid: str = ""
    level: str = ""
    mode: list[KeyValue] = Field(default_factory=list)
    levels: list[KeyValue] = Field(default_factory=list)
    pick_rate_list: list[DayValue] = Field(default_factory=list)
    rank_le5_rate_list: list[DayValue] = Field(default_factory=list)
    rank_1_rate_list: list[DayValue] = Field(default_factory=list)
    imprinting_recommend: list[ImprintingRecommend] = Field(default_factory=list)


class HeroTrendResponse(Response):
    result: HeroTrendResult = Field(default_factory=HeroTrendResult)


class CertifyResult(HeyboxModel):
    role_name: str = ""
    weapon_desc: str = ""
    alter_msg: str = ""


class CertifyResponse(Response):
    result: CertifyResult = Field(default_factory=CertifyResult)


class BasicInfoResult(HeyboxModel):
    nickname: str = ""
    avatar: str = ""


class BasicInfoResponse(Response):
    result: BasicInfoResult = Field(default_factory=BasicInfoResult)


class FollowUser(HeyboxModel):
    role_id: str = ""
    server: str = ""
    role_name: str = ""
    avatar: str = ""


class FollowListResult(HeyboxModel):
    user_list: list[FollowUser] = Field(default_factory=list)


class FollowListResponse(Response):
    result: FollowListResult = Field(default_factory=FollowListResult)


class RecentTeammate(TeammateInfo):
    pass


class RecentMatch(HeyboxModel):
    match_id: str = ""
    time: str = ""
    rank: str = ""
    kill_times: str = ""
    damage: str = ""
    cure: str = ""
    shock_count: str = ""
    total_live_time: str = ""
    rating_delta: str = ""
    battle_tid: str = ""
    hero_id: str = ""
    hero_name: str = ""
    hero_avatar: str = ""
    map_name: str = ""
    teammates: list[RecentTeammate] = Field(default_factory=list)


class RecentMatchesResult(HeyboxModel):
    wait_update: bool = False
    data_updated_at: str = ""
    player_info: PlayerInfo = Field(default_factory=PlayerInfo)
    matches: list[RecentMatch] = Field(default_factory=list)


class RecentMatchesResponse(Response):
    result: RecentMatchesResult = Field(default_factory=RecentMatchesResult)


class QrCreateResult(HeyboxModel):
    qr: str = ""
    expire: int = 120


class QrCreateResponse(Response):
    result: QrCreateResult = Field(default_factory=QrCreateResult)


class QrStateResult(HeyboxModel):
    error: str = ""
    heyboxid: str = ""
    nickname: str = ""
    avatar: str = ""


class QrStateResponse(Response):
    result: QrStateResult = Field(default_factory=QrStateResult)
