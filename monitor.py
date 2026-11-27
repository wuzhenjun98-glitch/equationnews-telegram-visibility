import json
import os
import re
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

import requests

API = "https://api.eqn.news/public/v1"
STATE_PATH = Path("state.json")
CHANNELS = [
    "main", "tradfi", "binance", "korea", "pricechange",
    "oi", "major", "tier2", "tier3", "alpha", "cz",
    "elon", "earn", "hl", "tfmoves",
]
CHANNEL_LABELS = {
    "main": "方程式新闻", "tradfi": "传统金融", "binance": "币安公告",
    "korea": "韩国交易所", "pricechange": "价格异动", "oi": "OI与价格异动",
    "major": "加密重大行情", "tier2": "二线交易所", "tier3": "三线交易所",
    "alpha": "Binance Alpha", "cz": "CZ/何一", "elon": "马斯克",
    "earn": "理财提醒", "hl": "Hyperliquid", "tfmoves": "美股重大行情",
}
HIGH_WORDS = ("hack", "exploit", "暂停", "漏洞", "被盗", "清算", "破产", "制裁",
              "监管", "诉讼", "下架", "delist", "暂停提现", "暂停充提")
MED_WORDS = ("上线", "上币", "listing", "解锁", "unlock", "融资", "launch",
             "主网上线", "空投", "airdrop", "oi", "暴涨", "暴跌", "异动")

def load_state():
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            print("WARNING: state.json unreadable; starting a fresh baseline.")
    return {"initialized": False, "seen": []}

def save_state(state):
    # Keep a bounded deduplication window.
    state["seen"] = list(dict.fromkeys(state.get("seen", [])))[-3000:]
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

def get_text(value):
    """Extract readable Chinese-first text from variable AI field shapes."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n".join(filter(None, (get_text(x) for x in value)))
    if isinstance(value, dict):
        preferred = []
        for key in ("zh", "zh-CN", "summary", "text", "content", "overview", "en"):
            if key in value:
                part = get_text(value[key])
                if part:
                    preferred.append(part)
        if preferred:
            return "\n".join(dict.fromkeys(preferred))
        return "\n".join(filter(None, (get_text(v) for v in value.values() if isinstance(v, (str, list)))))
    return str(value)

def classify(item, channel):
    blob = " ".join([
        str(item.get("zh", "")), str(item.get("en", "")),
        get_text((item.get("ai") or {}).get("summary") if isinstance(item.get("ai"), dict) else ""),
        get_text((item.get("ai") or {}).get("overview") if isinstance(item.get("ai"), dict) else ""),
    ]).lower()
    if any(w.lower() in blob for w in HIGH_WORDS):
        return "S级 · 高风险/重大事件"
    if channel in ("binance", "korea", "pricechange", "oi", "major") or any(w.lower() in blob for w in MED_WORDS):
        return "A级 · 重点关注"
    return "B级 · 新闻更新"

def telegram_send(session, token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    # Telegram text limit is 4096 characters; leave room for safety.
    payload = {"chat_id": chat_id, "text": text[:3900], "disable_web_page_preview": True}
    response = session.post(url, json=payload, timeout=20)
    response.raise_for_status()
    data = response.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram API error: {data}")

def format_item(item, channel):
    title = (item.get("zh") or item.get("en") or item.get("title") or "（无标题）").strip()
    ai = item.get("ai") if isinstance(item.get("ai"), dict) else {}
    summary = get_text(ai.get("summary"))
    overview = get_text(ai.get("overview"))
    # Avoid dumping long multi-language objects into Telegram.
    summary = summary[:700]
    overview = overview[:900]
    link = item.get("url") or (f"https://eqn.news/main/{item.get('no')}" if item.get("no") else "")
    coins = item.get("coins") or item.get("coins_included") or []
    if isinstance(coins, str):
        coins = [coins]
    coin_line = ", ".join(str(x) for x in coins[:12]) if coins else "未识别"
    timestamp = item.get("time") or item.get("timestamp") or ""
    if isinstance(timestamp, (int, float)):
        timestamp = datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    parts = [
        f"【EquationNews｜{classify(item, channel)}】",
        f"频道：{CHANNEL_LABELS.get(channel, channel)}",
        f"标题：{title}",
        f"关联币种：{coin_line}",
    ]
    if timestamp:
        parts.append(f"时间：{timestamp}")
    if summary:
        parts.append(f"\nAI摘要：\n{summary}")
    if overview:
        parts.append(f"\nAI总览：\n{overview}")
    if link:
        parts.append(f"\n原文：{link}")
    parts.append("\n提示：AI内容可能有误；分级为关键词规则，不构成投资建议。")
    return "\n".join(parts)

def main():
    token = os.environ.get("TG_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TG_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise SystemExit("Missing TG_BOT_TOKEN or TG_CHAT_ID GitHub Secrets.")

    state = load_state()
    seen = set(str(x) for x in state.get("seen", []))
    session = requests.Session()
    session.headers.update({"User-Agent": "EquationNewsTelegramMonitor/1.0"})

    fresh = []
    for idx, channel in enumerate(CHANNELS):
        url = f"{API}/news"
        response = session.get(url, params={"channel": channel, "limit": 50}, timeout=25)
        response.raise_for_status()
        payload = response.json()
        items = payload.get("items", []) if isinstance(payload, dict) else []
        for item in items:
            no = item.get("no")
            if no is None:
                continue
            key = str(no)
            if key not in seen:
                fresh.append((item, channel, key))
                seen.add(key)
        # Stay comfortably below the provider's stated request frequency.
        if idx < len(CHANNELS) - 1:
            time.sleep(1.05)

    # The first run establishes a baseline instead of flooding the user with
    # up to 750 historical items.
    if not state.get("initialized"):
        state["initialized"] = True
        state["seen"] = list(seen)
        save_state(state)
        print(f"Baseline initialized with {len(seen)} recent story IDs; no messages sent.")
        return

    # Newest first; duplicate stories appearing in multiple channels are sent once.
    fresh.sort(key=lambda row: str(row[0].get("time", "")), reverse=True)
    # Limit one workflow execution to avoid flooding; leftovers remain unseen
    # only if they are not marked below.
    sent_keys = []
    for item, channel, key in fresh[:35]:
        telegram_send(session, token, chat_id, format_item(item, channel))
        sent_keys.append(key)
        time.sleep(0.4)

    # Mark all discovered IDs as seen to prevent repeated alerts. If >35 new
    # items arrive in one poll, report the excess count in a compact digest.
    if len(fresh) > 35:
        telegram_send(
            session, token, chat_id,
            f"【EquationNews】本轮发现 {len(fresh)} 条新快讯，已逐条推送前 35 条；"
            f"其余 {len(fresh)-35} 条已记录以避免重复轰炸。请打开各频道查看完整列表。"
        )

    state["seen"] = list(seen)
    save_state(state)
    print(f"Fetched 15 channels; discovered {len(fresh)} new stories; sent {len(sent_keys)}.")

if __name__ == "__main__":
    main()
