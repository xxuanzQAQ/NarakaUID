"""小黑盒限流策略探测（一次性诊断脚本，不被插件主流程 import）。

目标：判定服务端限流到底挂在哪个维度上 —— device_id / 出口 IP / 登录态(pkey) / 组合。

用法：
    # 未登录端点（只能验证连通与上限，登录前会被 login 短路）
    python3 NarakaUID/utils/limitprobe.py

    # 带登录态探测（读插件落盘的 session.json，只打印字段名，不打印凭据）
    python3 NarakaUID/utils/limitprobe.py --session /root/gsuid_core/data/NarakaUID/session.json \
        --path /account/basic_info/ --n 10 --gap 0.5

    # 同时验证 IP 维度（需要第二个出口）
    python3 NarakaUID/utils/limitprobe.py --session <session.json> \
        --path /account/basic_info/ --proxy socks5://127.0.0.1:1080

判读只看三件事：
    1. 同身份连续请求到第几次开始回 "频繁"   → 阈值
    2. 命中限流后只换 device_id 能否立刻恢复  → device 维度是否敏感
    3. 命中限流后只换出口 IP 能否立刻恢复     → IP 维度是否敏感
"""

from __future__ import annotations

import sys
import json
import time
import uuid
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
from sign import common_params  # noqa: E402

BASE_URL = "https://api.xiaoheihe.cn"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "HeyboxDesktop/2.15.25 Chrome/130.0.0.0 Safari/537.36"
)
LIMIT_WORDS = ("频繁", "过快", "too many", "rate limit")


def _client(proxy: str | None) -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(15.0),
        headers={"User-Agent": UA, "Accept": "application/json"},
        proxy=proxy,
        follow_redirects=True,
    )


def _load_session(path: str) -> tuple[str, dict[str, str]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    heybox_id = str(data.get("heybox_id") or "")
    cookies = {str(k): str(v) for k, v in (data.get("cookies") or {}).items()}
    print(f"登录态: heybox_id={heybox_id} cookie字段={list(cookies)}（不打印凭据值）")
    header = "; ".join(f"{name}={value}" for name, value in cookies.items())
    return heybox_id, ({"Cookie": header} if header else {})


def _probe(
    client: httpx.Client,
    path: str,
    device_id: str,
    *,
    heybox_id: str = "",
    headers: dict[str, str] | None = None,
    method: str = "GET",
    package: str = "",
    body: dict | None = None,
) -> dict:
    params = common_params(path, heybox_id=heybox_id, device_id=device_id, extension_package=package)
    started = time.monotonic()
    try:
        if method.upper() == "POST":
            response = client.post(f"{BASE_URL}{path}", params=params, headers=headers or {}, json=body or {})
        else:
            response = client.get(f"{BASE_URL}{path}", params=params, headers=headers or {})
    except httpx.HTTPError as exc:
        return {"ok": False, "http": 0, "msg": f"HTTP_ERROR {exc}", "limited": False, "ms": 0}
    elapsed = int((time.monotonic() - started) * 1000)
    text = response.text
    limited = response.status_code == 429 or (
        response.status_code == 200
        and any(word in text for word in LIMIT_WORDS)
        and '"status":"ok"' not in text.replace(" ", "")
    )
    msg = ""
    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            msg = f"status={payload.get('status')} msg={str(payload.get('msg'))[:50]}"
    except json.JSONDecodeError:
        msg = text[:80]
    return {
        "ok": response.status_code == 200,
        "http": response.status_code,
        "msg": msg,
        "limited": limited,
        "ms": elapsed,
    }


def _log(tag: str, result: dict) -> None:
    mark = "🔴LIMIT" if result["limited"] else ("🟢OK" if result["ok"] else "⚪FAIL")
    print(f"  [{tag}] {mark} http={result['http']} {result['ms']}ms {result['msg']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="小黑盒限流维度探测")
    parser.add_argument("--path", default="/account/basic_info/", help="探测端点")
    parser.add_argument("--method", default="GET", help="GET / POST")
    parser.add_argument("--package", default="", help="x_extension_package，例如 ai-desktop.naraka-follow")
    parser.add_argument("--body", default="", help='POST body（JSON），例如 {"nickname":"xxx","server":"163"}')
    parser.add_argument("--n", type=int, default=12, help="同身份连续请求次数")
    parser.add_argument("--gap", type=float, default=0.5, help="请求间隔秒")
    parser.add_argument("--proxy", default="", help="第二出口代理，用于测 IP 维度")
    parser.add_argument("--wait", type=float, default=30.0, help="冷却观察等待秒数")
    parser.add_argument("--session", default="", help="插件 session.json 路径（带登录态探测）")
    args = parser.parse_args()

    heybox_id, auth_headers = ("", {})
    if args.session:
        heybox_id, auth_headers = _load_session(args.session)

    device_a = uuid.uuid4().hex
    device_b = uuid.uuid4().hex
    print(f"探测端点: {BASE_URL}{args.path}")
    print(f"device_A={device_a[:8]}…  device_B={device_b[:8]}…")
    print(f"代理: {args.proxy or '(直连)'}\n")

    def hit(client: httpx.Client, device: str) -> dict:
        return _probe(
            client,
            args.path,
            device,
            heybox_id=heybox_id,
            headers=auth_headers,
            method=args.method,
            package=args.package,
            body=json.loads(args.body) if args.body else None,
        )

    with _client(None) as direct:
        print(f"[1] 同一身份（同 device / 同出口 IP）连打 {args.n} 次，找限流阈值")
        threshold = 0
        limited_count = 0
        for index in range(1, args.n + 1):
            result = hit(direct, device_a)
            _log(f"{index:02d}", result)
            if result["limited"]:
                limited_count += 1
                if not threshold:
                    threshold = index
                if limited_count >= 2:
                    break
            time.sleep(args.gap)

        if not threshold:
            print(f"\n  => {args.n} 次内未触发限流：该端点阈值 > {args.n} 次 / {args.gap}s 间隔。")
            print("     可加大 --n 或缩小 --gap 继续压，直到出现 '频繁'。")
            return 0

        print(f"\n  => 阈值：同身份第 {threshold} 次开始被限流\n")

        print("[2] 只换 device_id，出口 IP 不变（判定 device 维度是否敏感）")
        time.sleep(0.4)
        result = hit(direct, device_b)
        _log("devB", result)
        verdict = "✅ device_id 维度敏感：换 device 立刻恢复" if not result["limited"] else "❌ 换 device 无效"
        print(f"  => {verdict}\n")

        if args.proxy:
            print(f"[3] 只换出口 IP（{args.proxy}），device_id 不变")
            time.sleep(0.4)
            with _client(args.proxy) as via_proxy:
                result = hit(via_proxy, device_a)
            _log("ipB", result)
            verdict = "✅ IP 维度敏感：换出口立刻恢复" if not result["limited"] else "❌ 换 IP 无效"
            print(f"  => {verdict}\n")
        else:
            print("[3] 跳过（没给 --proxy，无法只换 IP 测试）\n")

        print(f"[4] 原身份等待 {args.wait:.0f}s 后重试（估算冷却窗口）")
        time.sleep(args.wait)
        result = hit(direct, device_a)
        _log("wait", result)
        print(
            f"  => 冷却 > {args.wait:.0f}s（窗口更长，按指数退避处理）"
            if result["limited"]
            else f"  => 冷却 ≤ {args.wait:.0f}s（轮换间隔可据此设定）"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
