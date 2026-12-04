"""Render campaign quotes and their archived records separately from the benchmark."""

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from pathlib import Path

from compare import DISPLAY_NAMES


BEIJING = timezone(timedelta(hours=8))
PROMOTION_CSS = Path(__file__).with_name("promotions.css").read_text(encoding="utf-8")
PROMOTION_JS = Path(__file__).with_name("promotions.js").read_text(encoding="utf-8")


def campaign_end(campaign):
    end = datetime.fromisoformat(campaign["endsAt"])
    if end.tzinfo is None:
        raise ValueError(f'{campaign["id"]} 的截止时间缺少时区')
    local = end.astimezone(BEIJING)
    if campaign["deadlineBasis"] == "day":
        last_day = local - timedelta(microseconds=1)
        return f"{last_day:%Y-%m-%d}", "官方只公布截止日期"
    return local.strftime("%Y-%m-%d %H:%M"), "按官网倒计时换算"


def quote_card(quote, currency, cash, credits, clip_seconds):
    annual = quote["annual"]
    tier = escape(quote["tier"])
    discount = (
        f'<span class="campaign-discount">减 {quote["discount"]}%</span>'
        if "discount" in quote else ""
    )
    monthly_price = annual // 12 if annual % 12 == 0 else round(annual / 12, 2)
    extra = ("季付实付", cash(quote["quarterly"], currency)) if "quarterly" in quote else (
        "月均实付", cash(monthly_price, currency))
    annual_price = f'<span data-annual-price="{annual}">{cash(annual, currency)}</span>'
    monthly_capacity = "待核实"
    price = f'<strong>{annual_price}</strong><span>首年实付</span>'
    facts = []
    usage = ""
    if credits is not None:
        clips, rest = divmod(quote["monthlyCredits"], credits)
        monthly_capacity = f"{clips * clip_seconds / 60:g} 分钟"
        usage = f'<li><b>{tier}</b><span>每月 {clips:,} 次 · 用 {clips * credits:,} 分 · 余 {rest:,} 分</span></li>'
        if clips:
            minute_cost = Decimal(str(annual)) * 60 / (12 * clips * clip_seconds)
            amount = cash(minute_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), currency)
            price = f'<strong>{amount}</strong><span>/ 分钟</span>'
            facts.append(("首年实付", annual_price))
    facts.extend([("月产能", monthly_capacity), ("每月积分", f'{quote["monthlyCredits"]:,}'), extra])
    fact_list = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in facts)
    card = f"""
      <li class="campaign-quote">
        <div class="campaign-tier"><h4>{tier}</h4>{discount}</div>
        <div class="campaign-price">{price}</div>
        <dl class="campaign-facts">{fact_list}</dl>
      </li>
    """
    return card, usage


def campaign_card(campaign, platform, canvas, plogo, cash, source_link, clip_seconds):
    key = escape(campaign["id"])
    deadline = '<span>截止时间待确认</span>'
    if campaign.get("endsAt"):
        end, basis = campaign_end(campaign)
        time_value = end if campaign["deadlineBasis"] == "day" else campaign["endsAt"]
        deadline = (f'<span class="campaign-cutoff">截至 <time datetime="{escape(time_value)}" '
                    f'title="{escape(basis)}">{end}</time></span>')
    display = escape(DISPLAY_NAMES.get(campaign["platform"], campaign["platform"]))
    quotes = campaign.get("quotes", [])
    col = campaign.get("creditColumn", 0)
    reading = canvas["rows"][campaign["platform"]][col]
    scoped = isinstance(reading, dict) and any(k in reading for k in ("tier", "period"))
    credits = None if isinstance(reading, str) or scoped else (reading["credits"] if isinstance(reading, dict) else reading)
    quote_cards, usage_rows = [], []
    for quote in quotes:
        card, usage = quote_card(quote, platform["currency"], cash, credits, clip_seconds)
        quote_cards.append(card)
        if usage:
            usage_rows.append(usage)
    pricing = (f'<ul class="campaign-quotes" data-quote-count="{len(quote_cards)}" aria-label="活动套餐">'
               + "".join(quote_cards) + "</ul>") if quote_cards else ""
    basis_bar, usage_detail = "", ""
    if usage_rows:
        approximate = "约 " if isinstance(reading, dict) and reading.get("label") == "会员示例折算" else ""
        resolution = escape(canvas["columns"][col])
        basis_bar = (
            f'<div class="campaign-basis"><span>Seedance 2.5 · {resolution} · {clip_seconds} 秒/次</span>'
            f'<span class="campaign-basis-meta"><small>单价按年付折算</small>'
            f'<strong>{approximate}{credits * 60 / clip_seconds:,.0f} 积分/分钟</strong></span></div>'
        )
        usage_detail = (
            f'<div class="campaign-usage-detail"><p>{resolution} · {clip_seconds} 秒扣 {approximate}{credits:,} 分。'
            f'每分钟成本按首年实付与 12 个月基础积分折算。</p>'
            f'<ul class="campaign-usage-list">{"".join(usage_rows)}</ul></div>'
        )
    terms = "".join(f"<li>{escape(term)}</li>" for term in campaign.get("terms", []))
    sources = [source_link(s["label"], s["url"]) for s in campaign["sources"]]
    details = ""
    if terms or usage_detail or len(sources) > 1:
        title = "适用条件与积分明细" if usage_detail else "适用条件与权益"
        term_list = f'<ul class="campaign-term-list">{terms}</ul>' if terms else ""
        extra_sources = f'<div class="campaign-related-sources">{"".join(sources[1:])}</div>' if len(sources) > 1 else ""
        details = (f'<details class="campaign-terms"><summary>{title}</summary>'
                   f'<div class="campaign-detail-body">{usage_detail}{term_list}{extra_sources}</div></details>')
    source = f'<div class="campaign-sources" aria-label="活动来源">{sources[0]}</div>'
    summary_text = escape(campaign.get("summary", ""))
    summary = f'<p class="campaign-summary">{summary_text}</p>' if summary_text else ""
    if "minimumUsdPerSecond" in campaign:
        minimum = campaign["minimumUsdPerSecond"]
        summary = (
            f'<div class="campaign-rate-card"><span>官网活动折合低至</span>'
            f'<div class="campaign-price"><strong>${60 * minimum:.2f}</strong><span>/ 分钟</span></div>'
            f'<small>{clip_seconds} 秒约 ${clip_seconds * minimum:.2f} · 官网列示 ${minimum:g}/秒</small></div>'
        )
    return f"""
    <article class="campaign-card{' campaign-wide' if len(quotes) >= 3 else ''}" id="{key}"
        data-campaign data-ends-at="{escape(campaign.get("endsAt", ""))}" aria-labelledby="{key}-title">
      <header class="campaign-top">
        <div class="campaign-identity">
          {plogo(campaign["platform"], "comparison-mark")}
          <div><p>{display}</p><h3 id="{key}-title">{escape(campaign["title"])}</h3></div>
        </div>
        <div class="campaign-deadline">
          <span data-campaign-state hidden></span>
          {deadline}
        </div>
      </header>
      {summary}
      {basis_bar}
      {pricing}
      <footer class="campaign-footer">{details}{source}</footer>
    </article>
    """


def november_archive(archive, cash, source_link, table, periods):
    policies = "".join(
        f'<tr><td>{source_link(DISPLAY_NAMES.get(s["platform"], s["platform"]), s["url"])}'
        f'<br><small>{escape(s["checkedAt"])}</small></td><td>{escape(s["detail"])}</td></tr>'
        for s in archive["policies"]
    )
    benefits = []
    for s in archive["benefits"]:
        period, months = periods[s["period"]]
        bonus = f'{s["bonusCredits"]:,} 积分' if "bonusCredits" in s else f'{s["bonusClips"]} 条 720p'
        total = s["monthlyCredits"] * months
        cost_cells = '<td colspan="2">赠片适用 720p</td>'
        marker = ""
        if "bonusCredits" in s:
            base = s["price"] * s["creditsPerClip"]
            cost = base / (total + s["bonusCredits"])
            marker = f' data-bonus-cost="{cost:.2f}"'
            cost_cells = f'<td>¥{base / total:,.2f}</td><td>¥{cost:,.2f}</td>'
        benefits.append(
            f'<tr{marker}><td>{escape(s["platform"])} {escape(s["tier"])}<br>'
            f'<small>{s["monthlyCredits"]:,} 积分/月</small></td><td>{period}</td>'
            f'<td>{cash(s["price"], "CNY")}</td><td>{bonus}</td>{cost_cells}</tr>'
        )
    return f"""
  <details class="campaign-legacy" id="november-archive">
    <summary>查看 11 月活动留档</summary>
    <div class="dbody">
      {table([("平台与采集日期", None), ("当时的活动及政策", None)], policies, "tw records-table")}
      <h3>留档赠送权益的单条成本估算</h3>
      <p>使用当时留档的订阅价格、月积分与 480p 扣分。赠片规格见各行。</p>
      {table([("平台与档位", None), ("周期", None), ("留档实付", None), ("赠送", None),
              ("基础成本 / 条", None), ("计入赠送 / 条", None)], "".join(benefits), "tw records-table")}
    </div>
  </details>
    """


def promotions_view(data, platforms, canvas, plogo, cash, source_link, table, periods, clip_seconds):
    seen = set()
    cards = []
    for campaign in data["campaigns"]:
        key = campaign["id"]
        if key in seen or re.fullmatch(r"[a-z][a-z0-9-]*", key) is None:
            raise ValueError(f"活动 ID 重复或无效：{key}")
        seen.add(key)
        cards.append(campaign_card(campaign, platforms[campaign["platform"]], canvas, plogo, cash, source_link, clip_seconds))
    archive = november_archive(
        data["novemberArchive"], cash, source_link, table,
        {key: (label, months) for key, label, months, _ in periods},
    )
    checked = escape(data["checkedAt"])
    html = f"""
<main class="compare-page campaign-page" data-skip-intro>
  <header class="compare-heading">
    <div><h1>限时活动</h1>
      <p>比较活动实付、每分钟成本和月产能。截止时间为北京时间。</p>
      <p class="compare-snapshot">核对于 <time datetime="{checked}">{checked}</time></p></div>
    <nav class="compare-jump-links" aria-label="活动页导航">
      <a href="cost.html#membership-prices">查看常规会员报价</a>
    </nav>
  </header>
  <nav class="campaign-status-nav" aria-label="按活动状态跳转">
    <a href="#campaign-current">当前活动 <span data-campaign-count="active"></span></a>
    <a href="#campaign-unconfirmed" data-campaign-unconfirmed hidden>截止待确认 <span data-campaign-count="unconfirmed"></span></a>
    <a href="#campaign-history">活动归档</a>
  </nav>
  <section id="campaign-current" aria-labelledby="campaign-live-title">
    <div class="campaign-section-head">
      <h2 id="campaign-live-title">已核对的活动</h2>
    </div>
    <div id="campaign-live" class="campaign-grid">{"".join(cards)}</div>
    <p id="campaign-empty" class="campaign-empty" hidden>当前没有仍在公布期限内的活动。历次报价可在下方查阅。</p>
  </section>
  <section id="campaign-unconfirmed" aria-labelledby="campaign-unconfirmed-title" hidden>
    <div class="campaign-section-head"><h2 id="campaign-unconfirmed-title">截止时间待确认</h2></div>
    <div class="campaign-grid"></div>
  </section>
  <section id="campaign-history" aria-labelledby="campaign-history-title">
    <div class="campaign-section-head"><h2 id="campaign-history-title">活动归档</h2></div>
    <div id="campaign-expired" class="campaign-grid" hidden></div>
    {archive}
  </section>
</main>
    """
    return "\n".join(line.rstrip() for line in html.splitlines()) + "\n"
