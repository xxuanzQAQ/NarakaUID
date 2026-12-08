# NarakaUID

永劫无间（Naraka: Bladepoint）小黑盒数据面板插件，适用于 [gsuid_core](https://github.com/Genshin-bots/gsuid_core)。

所有功能均以图片面板输出，指令前缀为 `nb`。

## 安装

将本目录放入 `gsuid_core/plugins/NarakaUID/`，重启 Core。

依赖：`httpx>=0.24.0`、`qrcode>=7.4`、`pillow>=9.0.0`，Python `>=3.11`。

## 登录

主人私聊发送 `nb登录`，使用小黑盒 App 扫描二维码并确认。

登录态保存在 `data/NarakaUID/session.json`（仅本机可读）。查询任意玩家时使用该登录态，查询者无需登录。

## 指令

| 指令 | 说明 |
| --- | --- |
| `nb帮助` | 指令帮助面板 |
| `nb信息 [role_id] [server]` | 玩家概览 |
| `nb对局 [role_id] [server]` | 最近对局 |
| `nb详情 <match_id>` | 单局详情 |
| `nb英雄 [role_id] [server]` | 常用英雄 |
| `nb英雄数据 <hero_id> [role_id] [server]` | 英雄战绩 |
| `nb武器 [role_id] [server]` | 武器统计 |
| `nb排行 [battle_tid] [boards_type]` | 排行榜 |
| `nb英雄榜 [battle_tid] [level]` | 英雄选取率榜 |
| `nb趋势 <hero_id> [battle_tid] [level]` | 英雄趋势 |
| `nb登录` / `nb登出` / `nb状态` | 主人：扫码登录 / 登出 / 登录状态 |
| `nb好友` | 主人：好友列表 |
| `nb关注列表` | 主人：已关注玩家 |
| `nb关注 <uid 或角色名> [server]` | 主人：添加关注 |
| `nb取关 <role_id> [server]` | 主人：取消关注 |
| `nb近期 <role_id> [server]` | 主人：关注玩家近期对局 |

`server` 可选 `163` `164` `166` `167` `168`；`role_id` 省略时查询登录账号自身。

## 面板约定

- 查询面板左上角头像使用**查询者本人**的平台头像（QQ 号即 QQ 头像），取不到时退回游戏内头像。
- `nb信息` / `nb对局` / `nb近期` 的「最近对局」每条对局下面挂一个次级框，记录**本局队友**及其击杀、伤害、治疗、振刀、存活。
  队友明细来自 `/heyboxpc/game/naraka/players/recent-matches/v1`，该接口只对**关注位内**的玩家开放；
  没关注时面板会自动降级成普通对局列表，并在标题右侧提示「队友明细需该玩家在关注位内」。

## 说明

本插件通过小黑盒桌面端未公开的内部接口获取数据，请求签名逻辑为逆向还原所得。

- 登录凭据仅写入本机 `data/NarakaUID/session.json`，不会上传至任何第三方服务。
- 高频调用可能触发小黑盒风控，插件内置并发上限与 60 秒响应缓存。
- 使用本插件可能与小黑盒用户协议冲突，请自行评估风险。
- 美术素材来自小黑盒与 Steam 公开 CDN，仅在本地缓存用于渲染。

## 限流与身份轮换

实测（2026-12，端点 `api.xiaoheihe.cn`）：

| 现象 | 结论 |
| --- | --- |
| 读接口 `/heyboxpc/.../following/list/v1` 连打 12 次 / 0.4s 间隔 | **完全不限流**，全部 `status=ok` |
| 写接口 `following/add`、`following/remove` | 立即返回 `{"status":"failed","msg":"操作频繁，请稍后再试"}` |
| 换 `device_id` 后重试（同 IP、同账号） | **无效**，仍然"操作频繁" |
| 响应头 | 无 `Retry-After` / `X-RateLimit-*`，纯应用层业务风控 |
| 冷却窗口 | ≥ 6 分钟仍未解除，量级更像按小时/天的操作配额 |

即：**限流挂在写操作的账号配额上**，`device_id` 维度被实测排除。请求层因此实现成可配置的身份池：

- `NarakaUID/utils/identity.py`：`device_id × 出口代理` 正交池，限流时**交替只换一维**（下次只换 IP），指数退避冷却，全池冷却时取最早解封；
- 多账号池：`identity.json` 的 `accounts` 数组，写操作被限流时切换登录态 —— 这是唯一能真正扩大写配额的手段；
- 写操作节流粒度从「全进程 2s 一次」改为「每 身份+账号 2s 一次」，多身份之间并行；
- 配置放 `data/NarakaUID/identity.json`（模板见 `identity.example.json`），或用环境变量 `NARAKA_DEVICE_IDS` / `NARAKA_PROXIES` / `NARAKA_MAX_CONCURRENCY`。

诊断脚本（不参与插件运行，判定限流维度的实测工具）：

```bash
python3 NarakaUID/utils/limitprobe.py \
  --session data/NarakaUID/session.json \
  --path /heyboxpc/game/naraka/following/add/v1 --method POST \
  --package ai-desktop.naraka-follow --body '{"nickname":"nobody_xyz","server":"163"}'
```

它会输出：阈值次数、只换 device 是否恢复、只换 IP（`--proxy`）是否恢复、冷却时长。

