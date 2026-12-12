"""Render AI platform competitions, hackathons, and festivals independently from pricing."""

import re
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from compare import DISPLAY_NAMES, ranking_filter_option

BEIJING = timezone(timedelta(hours=8))
EVENTS_CSS = Path(__file__).with_name("events.css").read_text(encoding="utf-8")
EVENTS_JS = Path(__file__).with_name("events.js").read_text(encoding="utf-8")

CLOCK_SVG = (
    '<svg class="arena-ico" viewBox="0 0 16 16" width="12" height="12" fill="none" aria-hidden="true">'
    '<circle cx="8" cy="8" r="6.25" stroke="currentColor" stroke-width="1.45"/>'
    '<path d="M8 4.6v3.5l2.3 1.4" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/>'
    "</svg>"
)
TROPHY_SVG = (
    '<svg class="arena-ico arena-ico-gold" viewBox="0 0 16 16" width="12" height="12" fill="none" aria-hidden="true">'
    '<path d="M5 2.75h6v3.3a3 3 0 1 1-6 0v-3.3Z" stroke="currentColor" stroke-width="1.35"/>'
    '<path d="M5 4H3.25a1.5 1.5 0 0 0 0 3H5M11 4h1.75a1.5 1.5 0 0 1 0 3H11M8 9.05v3.2M5.5 13.25h5" '
    'stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"/>'
    "</svg>"
)
GEM_SVG = (
    '<svg class="arena-ico arena-ico-gem" viewBox="0 0 16 16" width="12" height="12" fill="none" aria-hidden="true">'
    '<path d="M4.6 3h6.8l2.35 3.1L8 13.25 2.25 6.1 4.6 3Z" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"/>'
    '<path d="M2.5 6.1h11" stroke="currentColor" stroke-width="1.2"/>'
    "</svg>"
)
ARROW_SVG = (
    '<svg class="arena-go-ico" viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden="true">'
    '<path d="M4.75 11.25 11.25 4.75M6 4.75h5.25V10" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/>'
    "</svg>"
)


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
        short = f"{last_day:%m-%d}" if last_day.year == reference_year else f"{last_day:%Y-%m-%d}"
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
    return f'<i class="arena-ext-mark" style="--ext-color:{color}" aria-hidden="true">{mono}</i>'


def event_card(event, order_index, categories, platforms, external_platforms, source_link, reference_year):
    eid = event["id"]
    platform_key = event["platform"]
    platform_name = platform_display(platform_key, platforms, external_platforms)
    cat_key = event["category"]
    if cat_key not in categories:
        raise ValueError(f"{eid} 类别无效：{cat_key}")
    cat_label = categories[cat_key]["label"].split(" / ")[0]

    cutoff_full, cutoff_short, cutoff_unit = format_deadline(event, reference_year)
    date_badge = "" if event.get("alwaysLive") else (
        f'<time class="arena-date" datetime="{escape(event["endsAt"])}">{escape(cutoff_short)} 截稿</time>'
    )
    starts_at = event.get("startsAt", "")
    if starts_at:
        start_dt = parse_iso(starts_at, f"{eid}.startsAt")
        end_dt = parse_iso(event["endsAt"], f"{eid}.endsAt")
        if start_dt >= end_dt:
            raise ValueError(f"{eid} 开始时间晚于或等于截止时间")

    cover = event.get("cover", "")
    if not cover or not cover.startswith("img/events/"):
        raise ValueError(f"{eid} 缺少本地海报 cover 路径：{cover}")

    rewards = [r.strip() for r in event.get("rewards", []) if r and r.strip()][:2]
    if not rewards:
        rewards = [event.get("prizeShort") or event["prize"]]
    rewards_html = "".join(
        f'<span class="arena-reward">{TROPHY_SVG if idx == 0 else GEM_SVG}<span>{escape(label)}</span></span>'
        for idx, label in enumerate(rewards)
    )

    always_live = "true" if event.get("alwaysLive") else "false"
    ongoing_label = event.get("ongoingLabel") or "进行中"
    provider_text = f"{platform_name} × {event['coHost']}" if event.get("coHost") else platform_name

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
        " ".join(rewards),
        event.get("prizeDetail", ""),
        event.get("summary", ""),
        event.get("specs", ""),
        event.get("tools", ""),
        event.get("eligibility", ""),
        event.get("submission", ""),
        " ".join(event.get("rules", [])),
    ]))

    return f"""
      <article class="arena-card" id="{escape(eid)}" data-event-card
               data-platform="{escape(platform_key)}"
               data-platform-name="{escape(platform_name)}"
               data-category="{escape(cat_key)}"
               data-order="{order_index}"
               data-title="{escape(event['title'])}"
               data-provider="{escape(provider_text)}"
               data-cat-label="{escape(cat_label)}"
               data-format="{escape(event.get('format', ''))}"
               data-fee="{escape(event.get('entryFee', ''))}"
               data-starts-at="{escape(starts_at)}"
               data-ends-at="{escape(event['endsAt'])}"
               data-always-live="{always_live}"
               data-ongoing-label="{escape(ongoing_label)}"
               data-deadline-label="{escape(cutoff_full)} ({escape(cutoff_unit)})"
               data-prize="{escape(event['prize'])}"
               data-cover="{escape(cover, quote=True)}"
               data-source-url="{escape(primary_source['url'], quote=True)}"
               data-search="{escape(search_blob)}">
        <img class="arena-cover" src="{escape(cover, quote=True)}" alt="" loading="lazy" decoding="async">
        <span class="arena-scrim" aria-hidden="true"></span>
        <button type="button" class="arena-hit" data-open-event="{escape(eid)}"
                aria-haspopup="dialog" aria-label="查看 {escape(event['title'])} 规则与赛程"></button>
        <div class="arena-top">
          <span class="arena-status">{CLOCK_SVG}<span data-event-remain>{escape(ongoing_label)}</span></span>
          {date_badge}
        </div>
        <div class="arena-bottom">
          <h3 class="arena-title">{escape(event["title"])}</h3>
          <div class="arena-foot-row">
            <div class="arena-rewards">{rewards_html}</div>
            <a class="arena-go" href="{escape(primary_source['url'], quote=True)}"
               target="_blank" rel="noopener noreferrer"
               title="前往官方页：{escape(primary_source['label'])}"
               aria-label="前往 {escape(event['title'])} 官方活动页">{ARROW_SVG}</a>
          </div>
        </div>
        <template data-event-detail>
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
        </template>
      </article>"""


def events_view(data, platforms, plogo, source_link):
    categories = data["categories"]
    external_platforms = data.get("externalPlatforms", {})
    platform_hubs = data.get("platformHubs", {})
    checked = escape(data["checkedAt"])
    reference_year = int(data["checkedAt"][:4])

    seen = set()
    used_platforms = {}
    cards_by_platform = {}
    total_cards = 0

    for idx, event in enumerate(data["events"]):
        eid = event["id"]
        if eid in seen or re.fullmatch(r"[a-z][a-z0-9-]*", eid) is None:
            raise ValueError(f"赛事 ID 重复或无效：{eid}")
        seen.add(eid)
        pkey = event["platform"]
        used_platforms[pkey] = platform_display(pkey, platforms, external_platforms)
        card_html = event_card(event, idx, categories, platforms, external_platforms, source_link, reference_year)
        cards_by_platform.setdefault(pkey, []).append(card_html)
        total_cards += 1

    ordered_platforms = []
    for pkey in data.get("platformOrder", []):
        if pkey in cards_by_platform and pkey not in ordered_platforms:
            ordered_platforms.append(pkey)
    for pkey in cards_by_platform:
        if pkey not in ordered_platforms:
            ordered_platforms.append(pkey)

    shelves_html = []
    for pkey in ordered_platforms:
        pname = used_platforms[pkey]
        mark = platform_mark(pkey, platforms, external_platforms, plogo)
        hub = platform_hubs.get(pkey)
        hub_html = ""
        if hub and hub.get("url"):
            hub_label = hub.get("label") or f"{pname} 官方活动"
            hub_html = (
                f'<a class="platform-shelf-hub" href="{escape(hub["url"], quote=True)}" '
                f'target="_blank" rel="noopener noreferrer">{escape(hub_label)} ↗</a>'
            )
        slug = re.sub(r"[^a-z0-9]+", "-", pkey.lower()).strip("-") or pkey.encode("utf-8").hex()
        shelves_html.append(f"""
    <section class="platform-shelf" data-platform-shelf="{escape(pkey)}" aria-labelledby="shelf-title-{escape(slug)}">
      <header class="platform-shelf-head">
        <div class="platform-shelf-brand">
          <span class="platform-shelf-mark">{mark}</span>
          <h2 id="shelf-title-{escape(slug)}">{escape(pname)}</h2>
          <span class="platform-shelf-count" data-shelf-count="{escape(pkey)}">{len(cards_by_platform[pkey])}</span>
        </div>
        {hub_html}
      </header>
      <div class="arena-grid" data-shelf-grid="{escape(pkey)}">{"".join(cards_by_platform[pkey])}</div>
    </section>""")

    cat_pills = '<label><input type="radio" name="event-category" value="" checked><span>全部</span></label>'
    cat_pills += "".join(
        f'<label><input type="radio" name="event-category" value="{escape(key)}">'
        f'<span>{escape(info["label"].split(" / ")[0])}</span></label>'
        for key, info in categories.items()
    )

    plat_options = ranking_filter_option("event-platform", "", "全部平台", "显示全部官方平台的赛事与黑客松。", checked=True)
    plat_options = plat_options.replace('value=""', 'value="" data-label="全部平台"', 1)
    for key in ordered_platforms:
        name = used_platforms[key]
        tag = "站内平台" if key in platforms else "站外平台"
        opt = ranking_filter_option("event-platform", key, name, f"{tag} · 仅看 {name} 活动排。")
        opt = opt.replace(f'value="{escape(key)}"', f'value="{escape(key)}" data-label="{escape(name)}"', 1)
        plat_options += opt

    html = f"""
<main class="compare-page events-page" id="events-root" data-skip-intro>
  <header class="events-header">
    <div>
      <h1>赛事活动</h1>
      <p>按平台查看创作大赛、黑客松与影展。点击海报查看赛程和规则，截稿时间为北京时间。</p>
    </div>
    <span class="events-updated">核对于 <time datetime="{checked}">{checked}</time></span>
  </header>

  <form class="events-bar" id="events-controls" aria-label="赛事筛选">
    <div class="events-tabs" role="group" aria-label="活动状态">
      <button type="button" data-tab="live" aria-pressed="true">当前活动 <span class="events-tab-count" data-count="live">{total_cards}</span></button>
      <button type="button" data-tab="archived" aria-pressed="false">往期活动 <span class="events-tab-count" data-count="archived">0</span></button>
    </div>

    <fieldset class="events-types">
      <legend>赛事类型</legend>
      {cat_pills}
    </fieldset>

    <div class="events-bar-right">
      <label class="compare-search">
        <input id="events-search" type="search" placeholder="搜索活动、平台或奖励" aria-label="搜索活动、平台或奖励" autocomplete="off">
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

  <div class="events-results-head">
    <span id="events-match" role="status"></span>
    <button type="button" id="events-soon" aria-pressed="false">72 小时内截稿</button>
  </div>
  <div class="platform-shelves" id="events-list">{"".join(shelves_html)}</div>
  <p class="events-empty" id="events-empty" hidden>当前条件下暂无赛事。<button type="button" id="events-clear-empty">显示全部</button></p>

  <dialog class="event-dialog" id="event-dialog" aria-labelledby="event-dialog-title">
    <header class="event-dialog-banner" id="event-dialog-banner">
      <img class="event-dialog-cover" id="event-dialog-cover" src="img/events/tapnow-xhs-short-film-2026.webp" alt="">
      <span class="event-dialog-scrim" aria-hidden="true"></span>
      <div class="event-dialog-head">
        <span id="event-dialog-mark"></span>
        <div>
          <p class="event-dialog-kicker" id="event-dialog-kicker"></p>
          <h2 id="event-dialog-title"></h2>
          <p class="event-dialog-sub" id="event-dialog-sub"></p>
        </div>
      </div>
      <button type="button" class="event-dialog-close" id="event-dialog-close" aria-label="关闭规则详情">×</button>
    </header>
    <div class="event-dialog-body" id="event-dialog-body"></div>
  </dialog>

  <noscript>
    <p class="events-footnote">启用 JavaScript 后可按实时时间自动区分当前活动与往期活动，并点击卡片查看完整规则与赛程。</p>
  </noscript>

  <p class="events-footnote">仅录赛程时间与参赛规则，不参与会员积分核算 · 封面与数据均取自各平台官方活动页，赛程变动以官网公告为准。</p>
  <div class="compare-sr-only" id="events-announce" role="status"></div>
</main>
"""
    return "\n".join(line.rstrip() for line in html.splitlines()) + "\n"
