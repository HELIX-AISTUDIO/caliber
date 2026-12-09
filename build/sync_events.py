# -*- coding: utf-8 -*-
"""
CALIBER · 赛事活动自动巡检与结构化同步脚本（纯 Python 标准库，零第三方依赖）

工作流程：
  1. 巡检 data/event-sources.json 中的官方页面，记录 HTTP 可达性、标题与文本快照。
  2. 若配置了 GEMINI_API_KEY（推荐，原生支持 Google Search Grounding 联网发现）或
     OPENAI_API_KEY（兼容任意 OpenAI 格式接口），按严格 JSON Schema 提取：
       - 已有赛事的延期、奖池调整或规则变更（updates）
       - 近期新发布的真实比赛与黑客松（additions）
  3. 对模型返回的每条建议执行强规则校验（ID、平台、分类、带时区时间、官方 URL、
     不删历史记录），拒绝任何不合格条目。
  4. 仅在有真实变更且未传 --dry-run 时写回 data/events.json，并生成 Markdown 巡检报告
     供 GitHub Actions Step Summary 与 PR 正文使用。

本地运行示例：
  python -X utf8 build/sync_events.py --dry-run --report harvest/events-sync-report.md
  python -X utf8 build/sync_events.py --fetch-only --dry-run
"""

import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
EVENTS_PATH = os.path.join(DATA_DIR, "events.json")
SOURCES_PATH = os.path.join(DATA_DIR, "event-sources.json")
PLATFORMS_PATH = os.path.join(DATA_DIR, "platforms.json")

BEIJING = timezone(timedelta(hours=8))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 CALIBER-EventMonitor/1.0"
)
BLOCKED_URL_FRAGMENTS = (
    "vertexaisearch.cloud.google.com",
    "grounding-api-redirect",
    "localhost",
    "127.0.0.1",
)
REQUIRED_ADDITION_FIELDS = (
    "id", "platform", "title", "category", "format", "entryFee",
    "endsAt", "deadlineBasis", "prize", "prizeShort", "summary",
    "specs", "tools", "eligibility", "submission", "timeline", "rules", "sources",
)
UPDATABLE_FIELDS = (
    "title", "coHost", "format", "entryFee", "region", "startsAt", "endsAt",
    "deadlineBasis", "deadlineNote", "prize", "prizeShort", "prizeDetail",
    "summary", "specs", "tools", "eligibility", "submission", "timeline",
    "rules", "sources",
)


class _TextExtractor(HTMLParser):
    """提取 HTML 标题与可见纯文本，跳过脚本与样式块。"""

    def __init__(self):
        super().__init__()
        self._skip = 0
        self._in_title = False
        self.title_parts = []
        self.text_parts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ("script", "style", "noscript", "svg", "template"):
            self._skip += 1
        elif tag == "title" and not self._skip:
            self._in_title = True

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("script", "style", "noscript", "svg", "template") and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._skip:
            return
        cleaned = " ".join(data.split())
        if not cleaned:
            return
        if self._in_title:
            self.title_parts.append(cleaned)
        else:
            self.text_parts.append(cleaned)


def load_json(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, payload):
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def today_beijing():
    return datetime.now(BEIJING).strftime("%Y-%m-%d")


def fetch_page(url, timeout=15):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            final_url = resp.geturl()
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read(350_000)
            charset = "utf-8"
            match = re.search(r"charset=([A-Za-z0-9._-]+)", content_type, re.I)
            if match:
                charset = match.group(1)
            body = raw.decode(charset, errors="replace")
            if "json" in content_type.lower():
                title = "JSON"
                text = " ".join(body.split())[:4000]
            else:
                parser = _TextExtractor()
                parser.feed(body)
                title = " ".join(parser.title_parts)[:160]
                text = " ".join(parser.text_parts)[:4000]
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
            return {
                "ok": 200 <= status < 400,
                "status": status,
                "url": url,
                "finalUrl": final_url,
                "title": title,
                "excerpt": text[:1600],
                "digest": digest,
                "error": "",
            }
    except urllib.error.HTTPError as e:
        return {
            "ok": False,
            "status": e.code,
            "url": url,
            "finalUrl": url,
            "title": "",
            "excerpt": "",
            "digest": "",
            "error": f"HTTP {e.code} {e.reason}",
        }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "status": 0,
            "url": url,
            "finalUrl": url,
            "title": "",
            "excerpt": "",
            "digest": "",
            "error": f"{e.__class__.__name__}: {e}",
        }


def is_valid_https_url(url):
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    lower = url.lower()
    if any(bad in lower for bad in BLOCKED_URL_FRAGMENTS):
        return False
    parsed = urllib.parse.urlparse(url)
    return bool(parsed.netloc and "." in parsed.netloc)


def parse_tz_iso(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def validate_sources_list(sources):
    if not isinstance(sources, list) or not sources:
        return False, "sources 必须为非空数组"
    for item in sources:
        if not isinstance(item, dict):
            return False, "sources 成员必须为对象"
        if not str(item.get("label", "")).strip():
            return False, "sources 缺少 label"
        if not is_valid_https_url(item.get("url", "")):
            return False, f"sources URL 无效或被拦截：{item.get('url')}"
    return True, ""


def validate_timeline(timeline):
    if not isinstance(timeline, list) or not timeline:
        return False, "timeline 必须为非空数组"
    for node in timeline:
        if not isinstance(node, dict):
            return False, "timeline 成员必须为对象"
        if not str(node.get("date", "")).strip() or not str(node.get("label", "")).strip():
            return False, "timeline 节点缺少 date 或 label"
    return True, ""


def validate_rules(rules):
    if not isinstance(rules, list) or not rules:
        return False, "rules 必须为非空数组"
    if not all(isinstance(r, str) and r.strip() for r in rules):
        return False, "rules 每项必须为非空字符串"
    return True, ""


def validate_addition(item, valid_platforms, valid_categories, existing_ids):
    if not isinstance(item, dict):
        return False, "条目不是对象"
    missing = [k for k in REQUIRED_ADDITION_FIELDS if not item.get(k)]
    if missing:
        return False, f"缺少必填字段：{', '.join(missing)}"
    eid = item["id"]
    if not isinstance(eid, str) or re.fullmatch(r"[a-z][a-z0-9-]*", eid) is None:
        return False, f"ID 格式不合法：{eid}"
    if eid in existing_ids:
        return False, f"ID 已存在：{eid}"
    if item["platform"] not in valid_platforms:
        return False, f"未注册平台：{item['platform']}"
    if item["category"] not in valid_categories:
        return False, f"无效分类：{item['category']}"
    if item["deadlineBasis"] not in ("exact", "day"):
        return False, f"deadlineBasis 须为 exact 或 day：{item['deadlineBasis']}"
    end_dt = parse_tz_iso(item["endsAt"])
    if end_dt is None:
        return False, f"endsAt 缺少合法 ISO 时区：{item['endsAt']}"
    if item.get("startsAt"):
        start_dt = parse_tz_iso(item["startsAt"])
        if start_dt is None or start_dt >= end_dt:
            return False, f"startsAt 无效或晚于截止时间：{item['startsAt']}"
    ok, err = validate_timeline(item["timeline"])
    if not ok:
        return False, err
    ok, err = validate_rules(item["rules"])
    if not ok:
        return False, err
    ok, err = validate_sources_list(item["sources"])
    if not ok:
        return False, err
    return True, ""


def validate_update_patch(event, patch):
    if not isinstance(patch, dict) or not patch:
        return False, "patch 为空或不是对象"
    merged = dict(event)
    applied = {}
    for key, val in patch.items():
        if key not in UPDATABLE_FIELDS:
            continue
        if val == event.get(key):
            continue
        merged[key] = val
        applied[key] = val
    if not applied:
        return False, "无实际字段变更"
    if merged.get("deadlineBasis") not in ("exact", "day"):
        return False, f"deadlineBasis 无效：{merged.get('deadlineBasis')}"
    end_dt = parse_tz_iso(merged.get("endsAt"))
    if end_dt is None:
        return False, f"endsAt 无效或缺少时区：{merged.get('endsAt')}"
    if merged.get("startsAt"):
        start_dt = parse_tz_iso(merged.get("startsAt"))
        if start_dt is None or start_dt >= end_dt:
            return False, f"startsAt 无效或晚于截止时间：{merged.get('startsAt')}"
    if "timeline" in applied:
        ok, err = validate_timeline(applied["timeline"])
        if not ok:
            return False, err
    if "rules" in applied:
        ok, err = validate_rules(applied["rules"])
        if not ok:
            return False, err
    if "sources" in applied:
        ok, err = validate_sources_list(applied["sources"])
        if not ok:
            return False, err
    return True, applied


def build_llm_prompt(events_data, valid_platforms, snapshots, today_str):
    existing_brief = [
        {
            "id": ev["id"],
            "platform": ev["platform"],
            "title": ev["title"],
            "category": ev["category"],
            "startsAt": ev.get("startsAt", ""),
            "endsAt": ev["endsAt"],
            "prizeShort": ev.get("prizeShort", ev["prize"]),
            "sources": ev["sources"],
        }
        for ev in events_data["events"]
    ]
    snap_brief = [
        {
            "platform": s["platform"],
            "name": s["name"],
            "url": s["url"],
            "status": s["fetch"]["status"],
            "title": s["fetch"]["title"],
            "excerpt": s["fetch"]["excerpt"][:900],
            "searchQuery": s.get("searchQuery", ""),
        }
        for s in snapshots
    ]
    schema_hint = {
        "updates": [
            {
                "id": "已有赛事 ID",
                "reason": "简短中文变更原因（例如官网宣布延期至 2027-01-15）",
                "patch": {
                    "endsAt": "带时区 ISO 时间，如 2027-01-16T00:00:00+08:00",
                    "deadlineNote": "说明变更依据",
                },
            }
        ],
        "additions": [
            {
                "id": "platform-slug-year（小写字母数字连字符）",
                "platform": "必须是允许列表中的平台 key",
                "coHost": "可选，无合作方则省略",
                "title": "赛事中文/官方标题",
                "category": "hackathon | contest | challenge | festival",
                "format": "如 线上 · 个人 / 团队",
                "entryFee": "如 免费",
                "region": "如 全球开放 / 中国大陆",
                "startsAt": "可选，带时区 ISO 字符串",
                "endsAt": "必填，带时区 ISO 字符串；官方只给日期时取北京时间次日零点",
                "deadlineBasis": "exact 或 day",
                "deadlineNote": "简短说明截止时间来源与时区换算",
                "prize": "完整奖池摘要",
                "prizeShort": "简短奖池（10字以内，如 $100,000 / 最高 ¥30 万）",
                "prizeDetail": "奖项构成明细",
                "summary": "1-2 句简介",
                "specs": "作品时长、画幅、格式要求",
                "tools": "平台或工具使用要求",
                "eligibility": "参赛资格",
                "submission": "投稿路径与步骤",
                "timeline": [{"date": "2026-12-10", "label": "阶段说明"}],
                "rules": ["规则要点 1", "规则要点 2"],
                "sources": [{"label": "官方活动页名称", "url": "https://真实官方直链"}],
            }
        ],
        "notes": ["未能自动确认但建议人工复核的线索（可选）"],
    }
    return (
        f"今天是 {today_str}（北京时间 UTC+8）。你是 CALIBER 网站的严谨赛事数据维护员。\n"
        "任务：基于下方提供的官方页面抓取快照（若已启用联网搜索，也可结合官方公告检索），检查：\n"
        "1) 已有赛事是否有确凿的延期、提前截止、奖池或核心规则变更（写入 updates）；\n"
        "2) 监控平台是否有尚未收录的、正在进行或即将开赛的真实创作大赛/黑客松/挑战赛/影展（写入 additions）。\n\n"
        "硬性原则（违反任意一条宁可不输出）：\n"
        "- 绝不编造日期、奖金数字或链接；无法确认精确截稿时间的比赛放入 notes，不写入 additions。\n"
        "- 严禁输出 vertexaisearch / grounding-api-redirect 等跳转链接，必须是真实可访问的 https:// 官方或主办方页面 URL。\n"
        "- 若没有任何确凿变更或新比赛，返回 {\"updates\": [], \"additions\": [], \"notes\": []}。\n"
        "- platform 只能取以下合法值：" + ", ".join(sorted(valid_platforms)) + "\n"
        "- category 只能取：" + ", ".join(sorted(events_data["categories"].keys())) + "\n"
        "- 只输出合法 JSON 对象，不要包含额外解释文字或 Markdown 围栏以外的废话。\n\n"
        "期望输出 JSON 结构示例：\n" + json.dumps(schema_hint, ensure_ascii=False, indent=2) + "\n\n"
        "当前已收录赛事清单：\n" + json.dumps(existing_brief, ensure_ascii=False, indent=2) + "\n\n"
        "本次官方源抓取快照：\n" + json.dumps(snap_brief, ensure_ascii=False, indent=2)
    )


def extract_json_object(raw_text):
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start:end + 1]
    return json.loads(text)


def call_gemini(prompt, api_key, model, enable_search):
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{urllib.parse.quote(model, safe='')}:generateContent?key={urllib.parse.quote(api_key, safe='')}"
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    if enable_search:
        payload["tools"] = [{"google_search": {}}]
    else:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    parts = data["candidates"][0]["content"]["parts"]
    text = "\n".join(p.get("text", "") for p in parts if "text" in p)
    return extract_json_object(text)


def call_openai_compat(prompt, api_key, base_url, model):
    endpoint = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "你只输出严格合法的 JSON 对象，不编造任何未经核实的网址或日期。"},
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = data["choices"][0]["message"]["content"]
    return extract_json_object(text)


def build_report(today_str, mode_label, snapshots, applied_updates, applied_additions,
                 rejected, notes, dry_run):
    lines = [
        f"## CALIBER 赛事自动巡检报告（{today_str}）",
        "",
        f"- **运行模式**：{mode_label}" + ("（演练模式 `--dry-run`，未写入文件）" if dry_run else ""),
        f"- **监控源巡检**：共检查 {len(snapshots)} 个官方入口，"
        f"成功 {sum(1 for s in snapshots if s['fetch']['ok'])} 个，"
        f"异常/受限 {sum(1 for s in snapshots if not s['fetch']['ok'])} 个",
        f"- **实质数据变更**：更新 {len(applied_updates)} 场 · 新增 {len(applied_additions)} 场"
        + (f" · 门禁拦截 {len(rejected)} 条" if rejected else ""),
        "",
    ]

    if applied_additions:
        lines.append("### 新增赛事")
        for ev in applied_additions:
            src = ev["sources"][0]["url"]
            lines.append(f"- **{ev['platform']} · {ev['title']}**（`{ev['id']}`，截稿 `{ev['endsAt']}`，{ev['prizeShort']}）— {src}")
        lines.append("")

    if applied_updates:
        lines.append("### 更新赛事")
        for upd in applied_updates:
            fields = "、".join(upd["fields"])
            lines.append(f"- **{upd['title']}**（`{upd['id']}`）：更新 {fields} — {upd['reason']}")
        lines.append("")

    if rejected:
        lines.append("### 被安全门禁拦截的候选建议")
        for item in rejected:
            lines.append(f"- `{item['target']}`：{item['reason']}")
        lines.append("")

    if notes:
        lines.append("### 待人工复核线索")
        for note in notes:
            lines.append(f"- {note}")
        lines.append("")

    lines.append("### 官方监控源可达性")
    lines.append("")
    lines.append("| 平台 | 监控源 | 状态 | 页面标题 / 备注 |")
    lines.append("|---|---|---|---|")
    for s in snapshots:
        f = s["fetch"]
        status_cell = f"HTTP {f['status']}" if f["ok"] else f"异常（{f['error']}）"
        detail = (f["title"] or f["digest"] or "-").replace("|", "\\|")
        lines.append(f"| {s['platform']} | [{s['name']}]({s['url']}) | {status_cell} | {detail} |")
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="CALIBER 赛事活动自动巡检与同步")
    parser.add_argument("--dry-run", action="store_true", help="仅巡检并输出报告，不修改 data/events.json")
    parser.add_argument("--fetch-only", action="store_true", help="仅执行官方源抓取巡检，不调用大模型抽取")
    parser.add_argument("--no-search", action="store_true", help="调用 Gemini 时禁用 Google Search Grounding")
    parser.add_argument("--report", default="", help="将 Markdown 巡检报告写入指定路径")
    parser.add_argument("--timeout", type=int, default=15, help="单个网页抓取超时秒数（默认 15）")
    args = parser.parse_args()

    events_data = load_json(EVENTS_PATH)
    sources_data = load_json(SOURCES_PATH)
    platforms_data = load_json(PLATFORMS_PATH)

    valid_platforms = set(platforms_data.keys()) | set(events_data.get("externalPlatforms", {}).keys())
    valid_categories = set(events_data.get("categories", {}).keys())
    today_str = today_beijing()

    snapshots = []
    print(f"═══ 开始巡检 {len(sources_data['sources'])} 个赛事官方源（{today_str}）═══")
    for src in sources_data["sources"]:
        result = fetch_page(src["url"], timeout=args.timeout)
        if not result["ok"] and src.get("fallbackUrls"):
            for fb in src["fallbackUrls"]:
                fb_res = fetch_page(fb, timeout=args.timeout)
                if fb_res["ok"]:
                    result = fb_res
                    break
        mark = "✓" if result["ok"] else "!"
        info = f"HTTP {result['status']}" if result["ok"] else result["error"]
        print(f"  {mark} [{src['platform']}] {src['name']} -> {info}")
        snapshots.append({**src, "fetch": result})

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    applied_updates = []
    applied_additions = []
    rejected = []
    notes = []

    if args.fetch_only:
        mode_label = "纯抓取巡检（--fetch-only）"
    elif gemini_key:
        model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        enable_search = not args.no_search
        mode_label = f"Gemini 抽取（{model}，联网搜索{'开启' if enable_search else '关闭'}）"
        prompt = build_llm_prompt(events_data, valid_platforms, snapshots, today_str)
        try:
            suggestion = call_gemini(prompt, gemini_key, model, enable_search)
        except Exception as e:  # noqa: BLE001
            print(f"  ! Gemini 调用失败：{e}", file=sys.stderr)
            notes.append(f"Gemini 抽取调用失败：{e}")
            suggestion = {}
    elif openai_key:
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
        mode_label = f"OpenAI 兼容接口抽取（{model}）"
        prompt = build_llm_prompt(events_data, valid_platforms, snapshots, today_str)
        try:
            suggestion = call_openai_compat(prompt, openai_key, base_url, model)
        except Exception as e:  # noqa: BLE001
            print(f"  ! OpenAI 接口调用失败：{e}", file=sys.stderr)
            notes.append(f"OpenAI 抽取调用失败：{e}")
            suggestion = {}
    else:
        mode_label = "基础可达性巡检（未配置 GEMINI_API_KEY / OPENAI_API_KEY，跳过智能抽取）"
        suggestion = {}

    if not args.fetch_only and isinstance(suggestion, dict) and suggestion:
        by_id = {ev["id"]: ev for ev in events_data["events"]}
        existing_ids = set(by_id.keys())

        for upd in suggestion.get("updates", []):
            if not isinstance(upd, dict) or upd.get("id") not in by_id:
                rejected.append({"target": str(upd.get("id", "unknown")), "reason": "目标赛事 ID 不存在"})
                continue
            target_ev = by_id[upd["id"]]
            ok, result = validate_update_patch(target_ev, upd.get("patch"))
            if not ok:
                rejected.append({"target": upd["id"], "reason": result})
                continue
            target_ev.update(result)
            target_ev["checkedAt"] = today_str
            applied_updates.append({
                "id": target_ev["id"],
                "title": target_ev["title"],
                "fields": sorted(result.keys()),
                "reason": str(upd.get("reason", "官网信息更新")),
            })

        for add in suggestion.get("additions", []):
            ok, reason = validate_addition(add, valid_platforms, valid_categories, existing_ids)
            if not ok:
                rejected.append({"target": str(add.get("id", "new-event")), "reason": reason})
                continue
            clean_ev = {
                k: add[k] for k in (
                    "id", "platform", "coHost", "title", "visual", "category", "format",
                    "entryFee", "region", "startsAt", "endsAt", "deadlineBasis",
                    "deadlineNote", "prize", "prizeShort", "prizeDetail", "summary",
                    "specs", "tools", "eligibility", "submission", "timeline",
                    "rules", "sources",
                ) if k in add and add[k] not in ("", None)
            }
            clean_ev["checkedAt"] = today_str
            if "region" not in clean_ev:
                clean_ev["region"] = "见规则"
            events_data["events"].insert(0, clean_ev)
            existing_ids.add(clean_ev["id"])
            applied_additions.append(clean_ev)

        for n in suggestion.get("notes", []):
            if isinstance(n, str) and n.strip():
                notes.append(n.strip())

    changed = bool(applied_updates or applied_additions)
    if changed and not args.dry_run:
        events_data["checkedAt"] = today_str
        save_json(EVENTS_PATH, events_data)
        print(f"✓ 已写入 {EVENTS_PATH}（新增 {len(applied_additions)} 场，更新 {len(applied_updates)} 场）")
    else:
        print(f"· data/events.json 无写入变更（新增 {len(applied_additions)} 场，更新 {len(applied_updates)} 场）")

    report = build_report(
        today_str, mode_label, snapshots, applied_updates,
        applied_additions, rejected, notes, args.dry_run,
    )
    if args.report:
        report_path = args.report if os.path.isabs(args.report) else os.path.join(ROOT, args.report)
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        with io.open(report_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(report)
        print(f"✓ 巡检报告已保存至 {report_path}")

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if summary_path:
        with io.open(summary_path, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n" + report + "\n")

    gh_output = os.environ.get("GITHUB_OUTPUT", "").strip()
    if gh_output:
        with io.open(gh_output, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")
            f.write(f"added={len(applied_additions)}\n")
            f.write(f"updated={len(applied_updates)}\n")


if __name__ == "__main__":
    main()
