"""Render AI platform competitions, hackathons, and festivals independently from pricing."""

import re
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from compare import DISPLAY_NAMES, ranking_filter_option

BEIJING = timezone(timedelta(hours=8))
EVENTS_CSS = Path(__file__).with_name("events.css").read_text(encoding="utf-8")
EVENTS_JS = Path(__file__).with_name("events.js").read_text(encoding="utf-8")


def parse_iso(value, label):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError(f"{label} 缺少时区：{value}")
    return dt


def format_deadline(event, reference_year):
    end = parse_iso(event["endsAt"], f'{event["id"]}.endsAt')
    local = end.astimezone(BEIJING)
    if event.get("deadlineBasis") == "day":
        last_day = local - timedelta(microseconds=1)
        full = f"{last_day:%Y-%m-%d}"
        short = f"{last_day:%m-%d} 截止" if last_day.year == reference_year else f"{last_day:%Y-%m-%d} 截止"
        return full, short, "当日截止"
    full = local.strftime("%Y-%m-%d %H:%M")
    short = local.strftime("%m-%d %H:%M") if local.year == reference_year else local.strftime("%Y-%m-%d %H:%M")
    return full, short, "北京时间"


def platform_display(platform_key, platforms, external_platforms):
    if platform_key in platforms:
        return DISPLAY_NAMES.get(platform_key, platforms[platform_key].get("name", platform_key))
    if platform_key in external_platforms:
        return external_platforms[platform_key]["name"]
    raise ValueError(f"未定义的赛事平台：{platform_key}")


def platform_mark(platform_key, platforms, external_platforms, plogo):
    if platform_key in platforms:
        return plogo(platform_key, "comparison-mark")
    ext = external_platforms[platform_key]
    mono = escape(ext.get("monogram", platform_key[:2].upper()))
    color = escape(ext.get("color", "#565656"))
    return f'<i class="event-ext-mark" style="--ext-color:{color}" aria-hidden="true">{mono}</i>'


def event_row(event, categories, platforms, external_platforms, plogo, source_link, reference_year):
    eid = event["id"]
    platform_key = event["platform"]
    platform_name = platform_display(platform_key, platforms, external_platforms)
    mark = platform_mark(platform_key, platforms, external_platforms, plogo)
    cat_key = event["category"]
    if cat_key not in categories:
        raise ValueError(f"{eid} 类别无效：{cat_key}")
    cat_label = categories[cat_key]["label"]

    cutoff_full, cutoff_short, cutoff_unit = format_deadline(event, reference_year)
    starts_at = event.get("startsAt", "")
    if starts_at:
        start_dt = parse_iso(starts_at, f"{eid}.startsAt")
        end_dt = parse_iso(event["endsAt"], f"{eid}.endsAt")
        if start_dt >= end_dt:
            raise ValueError(f"{eid} 开始时间晚于或等于截止时间")

    provider_text = f"{platform_name} × {event['coHost']}" if event.get("coHost") else platform_name
    sub_line = " · ".join(filter(None, [provider_text, event.get("format", ""), f"报名{event['entryFee']}" if event.get("entryFee") else ""]))
    prize_short = event.get("prizeShort") or event["prize"]

    sources = event.get("sources", [])
    if not sources:
        raise ValueError(f"{eid} 缺少官方来源")
    primary_source = sources[0]
    primary_link = (
        f'<a class="event-primary-link" href="{escape(primary_source["url"], quote=True)}" '
        f'target="_blank" rel="noopener noreferrer">{escape(primary_source["label"])} ↗</a>'
    )
    extra_sources_html = ""
    if len(sources) > 1:
        extra_links = "".join(source_link(src["label"], src["url"]) for src in sources[1:])
        extra_sources_html = f'<div class="event-extra-sources">{extra_links}</div>'

    timeline_items = "".join(
        f'<li><b>{escape(node["date"])}</b><span>{escape(node["label"])}</span></li>'
        for node in event.get("timeline", [])
    )
    rules_items = "".join(f"<li>{escape(rule)}</li>" for rule in event.get("rules", []))

    prize_full = event.get("prizeDetail") or event["prize"]
    meta_parts = [f'核对于 {escape(event["checkedAt"])}']
    if event.get("deadlineNote"):
        meta_parts.append(escape(event["deadlineNote"]))
    meta_text = " · ".join(meta_parts)

    search_blob = " ".join(filter(None, [
        platform_name,
        event.get("coHost", ""),
        event["title"],
        cat_label,
        event.get("format", ""),
        event.get("region", ""),
        event.get("prize", ""),
        prize_short,
        event.get("prizeDetail", ""),
        event.get("summary", ""),
        event.get("specs", ""),
        event.get("tools", ""),
        event.get("eligibility", ""),
        event.get("submission", ""),
        " ".join(event.get("rules", [])),
    ]))

    panel_id = f"panel-{eid}"
    return f"""
    <article class="event-row" id="{escape(eid)}" data-event-card
             data-platform="{escape(platform_key)}"
             data-platform-name="{escape(platform_name)}"
             data-category="{escape(cat_key)}"
             data-title="{escape(event['title'])}"
             data-checked-at="{escape(event['checkedAt'])}"
             data-starts-at="{escape(starts_at)}"
             data-ends-at="{escape(event['endsAt'])}"
             data-deadline-label="{escape(cutoff_full)} ({escape(cutoff_unit)})"
             data-prize="{escape(event['prize'])}"
             data-source-url="{escape(primary_source['url'], quote=True)}"
             data-search="{escape(search_blob)}">
      <button type="button" class="event-trigger" aria-expanded="false" aria-controls="{escape(panel_id)}">
        <div class="event-main">
          {mark}
          <div class="event-title-wrap">
            <span class="event-title">{escape(event["title"])}</span>
            <span class="event-sub">{escape(sub_line)}</span>
          </div>
        </div>
        <span class="event-cat-cell">{escape(cat_label)}</span>
        <span class="event-prize-cell">{escape(prize_short)}</span>
        <div class="event-time-cell">
          <span class="event-remain" data-event-remain>征集中</span>
          <span class="event-date">{escape(cutoff_short)}</span>
        </div>
        <span class="event-chevron" aria-hidden="true"></span>
      </button>
      <div class="event-panel" id="{escape(panel_id)}" hidden>
        <p class="event-panel-intro">{escape(event["summary"])}</p>
        <div class="event-panel-grid">
          <div>
            <dl class="event-specs">
              <div><dt>奖池明细</dt><dd>{escape(prize_full)}</dd></div>
              <div><dt>作品规格</dt><dd>{escape(event["specs"])}</dd></div>
              <div><dt>工具要求</dt><dd>{escape(event["tools"])}</dd></div>
              <div><dt>参赛资格</dt><dd>{escape(event["eligibility"])}</dd></div>
              <div><dt>提交方式</dt><dd>{escape(event["submission"])}</dd></div>
            </dl>
            <ul class="event-rules">{rules_items}</ul>
          </div>
          <div class="event-panel-side">
            <div>
              <p class="event-side-label">赛程时间线</p>
              <ul class="event-timeline">{timeline_items}</ul>
            </div>
            <div class="event-panel-actions">
              {primary_link}
              <button type="button" class="event-cal-btn" data-ics-id="{escape(eid)}">导出日历 .ics</button>
            </div>
            {extra_sources_html}
            <p class="event-panel-meta">{meta_text}</p>
          </div>
        </div>
      </div>
    </article>"""


def events_view(data, platforms, plogo, source_link):
    categories = data["categories"]
    external_platforms = data.get("externalPlatforms", {})
    checked = escape(data["checkedAt"])
    reference_year = int(data["checkedAt"][:4])
    seen = set()
    used_platforms = {}
    rows = []

    for event in data["events"]:
        eid = event["id"]
        if eid in seen or re.fullmatch(r"[a-z][a-z0-9-]*", eid) is None:
            raise ValueError(f"赛事 ID 重复或无效：{eid}")
        seen.add(eid)
        pkey = event["platform"]
        used_platforms[pkey] = platform_display(pkey, platforms, external_platforms)
        rows.append(event_row(event, categories, platforms, external_platforms, plogo, source_link, reference_year))

    cat_pills = '<label><input type="radio" name="event-category" value="" checked><span>全部</span></label>'
    cat_pills += "".join(
        f'<label><input type="radio" name="event-category" value="{escape(key)}">'
        f'<span>{escape(info["label"].split(" / ")[0])}</span></label>'
        for key, info in categories.items()
    )

    plat_options = ranking_filter_option("event-platform", "", "全部平台", "显示全部平台的赛事与黑客松。", checked=True)
    plat_options = plat_options.replace('value=""', 'value="" data-label="全部平台"', 1)
    for key, name in sorted(used_platforms.items(), key=lambda item: item[1].lower()):
        tag = "站内平台" if key in platforms else "站外平台"
        opt = ranking_filter_option("event-platform", key, name, f"{tag} · 仅看 {name}。")
        opt = opt.replace(f'value="{escape(key)}"', f'value="{escape(key)}" data-label="{escape(name)}"', 1)
        plat_options += opt

    html = f"""
<main class="compare-page events-page" id="events-root" data-skip-intro>
  <header class="events-header">
    <div>
      <h1>赛事活动</h1>
      <p>记录各 AI 平台比赛、黑客松与影展的时间及规则，截稿后自动归档。</p>
    </div>
    <span class="events-updated">核对于 <time datetime="{checked}">{checked}</time></span>
  </header>

  <form class="events-bar" id="events-controls" aria-label="赛事筛选">
    <div class="events-tabs" role="group" aria-label="赛事状态">
      <button type="button" data-tab="live" aria-pressed="true">征集中 <span class="events-tab-count" data-count="live">{len(rows)}</span></button>
      <button type="button" data-tab="upcoming" aria-pressed="false" id="events-tab-upcoming" hidden>即将开赛 <span class="events-tab-count" data-count="upcoming">0</span></button>
      <button type="button" data-tab="archived" aria-pressed="false">已结束 <span class="events-tab-count" data-count="archived">0</span></button>
    </div>

    <fieldset class="events-types">
      <legend>赛事类型</legend>
      {cat_pills}
    </fieldset>

    <div class="events-bar-right">
      <label class="compare-search">
        <input id="events-search" type="search" placeholder="搜索赛事、平台或规则" aria-label="搜索赛事、平台或规则" autocomplete="off">
      </label>
      <details id="events-platform-menu" class="compare-options">
        <summary aria-controls="events-platform-panel"><span class="compare-filter-mark" aria-hidden="true"></span><span id="events-platform-scope">全部平台</span></summary>
        <div class="filter-popover" id="events-platform-panel" role="region" aria-labelledby="events-platform-title">
          <header class="filter-popover-heading">
            <h2 id="events-platform-title">按平台筛选</h2>
            <button type="button" class="filter-popover-close" aria-label="关闭筛选"></button>
          </header>
          <div class="compare-option-fields">{plat_options}</div>
        </div>
      </details>
      <button type="button" class="events-reset-link" id="events-reset" hidden>重置</button>
    </div>
  </form>

  <section class="events-ledger" aria-label="赛事列表">
    <div class="events-head" aria-hidden="true">
      <span>赛事与平台</span>
      <span>类型</span>
      <span>奖池</span>
      <span class="events-head-end">截稿时间</span>
      <span></span>
    </div>
    <div id="events-list">{"".join(rows)}</div>
    <p class="events-empty" id="events-empty" hidden>当前条件下暂无赛事。<button type="button" id="events-clear-empty">显示全部</button></p>
  </section>

  <noscript>
    <p class="events-footnote">启用 JavaScript 后可按实时时间自动区分征集中与已结束赛事，并展开查看完整规则。</p>
  </noscript>

  <p class="events-footnote">仅录赛程时间与参赛规则，不参与会员积分核算 · 点击任意一行展开完整规则、时间轴与官方链接，变动以官网公告为准。</p>
  <div class="compare-sr-only" id="events-announce" role="status"></div>
</main>
"""
    return "\n".join(line.rstrip() for line in html.splitlines()) + "\n"
