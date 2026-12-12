"""Render campaign quotes and their archived records separately from the benchmark."""

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from pathlib import Path

from compare import (
    DEFAULT_RESOLUTION, DISPLAY_NAMES, RESOLUTIONS, ranking_filter_option,
    ranking_sort_menu, ranking_table_head, ranking_view_choices,
)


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


def campaign_credits(reading, tier, period):
    if isinstance(reading, str):
        return None
    if isinstance(reading, dict):
        if reading.get("tier", tier) != tier or reading.get("period", period) != period:
            return None
        return reading["credits"]
    return reading


def campaign_capacity(quote, credits, months, double_months=0):
    monthly_credits = quote["monthlyCredits"]
    quotas = [monthly_credits * (2 if month < double_months else 1) for month in range(months)]
    if months == 12:
        for bonus in quote.get("annualCreditBonuses", []):
            start = bonus["startMonth"] - 1
            for month in range(start, min(start + bonus["months"], months)):
                quotas[month] += bonus["credits"]
    return monthly_credits // credits, sum(quota // credits for quota in quotas), sum(quotas)


def minute_cost(pay, period_clips, clip_seconds):
    return Decimal(str(pay)) * 60 / (period_clips * clip_seconds)


def quote_card(quote, currency, cash, credits, clip_seconds, double_months):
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
        monthly_credits = quote["monthlyCredits"]
        clips, period_clips, _ = campaign_capacity(quote, credits, 12, double_months)
        rest = monthly_credits - clips * credits
        monthly_capacity = f"{clips * clip_seconds / 60:g} 分钟"
        usage = f'<li><b>{tier}</b><span>每月 {clips:,} 次 · 用 {clips * credits:,} 分 · 余 {rest:,} 分</span></li>'
        if period_clips:
            unit_cost = minute_cost(annual, period_clips, clip_seconds)
            amount = cash(unit_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), currency)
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
        deadline_label = "720p 扣分优惠截至" if campaign.get("quoteDeadlineUnconfirmed") else "截至"
        deadline = (f'<span class="campaign-cutoff">{deadline_label} <time datetime="{escape(time_value)}" '
                    f'title="{escape(basis)}">{end}</time></span>')
    display = escape(DISPLAY_NAMES.get(campaign["platform"], campaign["platform"]))
    quotes = campaign.get("quotes", [])
    col = campaign.get("creditColumn", 0)
    reading = canvas["rows"][campaign["platform"]][col]
    credits = campaign_credits(reading, "", "y")
    double_months = campaign.get("doubleCreditsMonths", 0)
    quote_cards, usage_rows = [], []
    for quote in quotes:
        card, usage = quote_card(quote, platform["currency"], cash, credits, clip_seconds, double_months)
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
        allocation = ("含可核实的首年按月赠分" if double_months or any(q.get("annualCreditBonuses") for q in quotes)
                      else "使用基础积分")
        usage_detail = (
            f'<div class="campaign-usage-detail"><p>{resolution} · {clip_seconds} 秒扣 {approximate}{credits:,} 分。'
            f'每分钟成本按首年实付除以 12 个月可生成时长（{allocation}）。</p>'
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


def campaign_ranking(campaigns, platforms, canvas, plogo, cash, periods, clip_seconds, fx):
    records = []
    ranked_platforms = {}
    fx_rate = Decimal(str(fx["rate"]))
    period_info = {key: (label, months) for key, label, months, _ in periods}
    for campaign in campaigns:
        if not campaign.get("endsAt") or not campaign.get("quotes"):
            continue
        if campaign.get("quoteDeadlineUnconfirmed") and not campaign.get("quoteCheckedAt"):
            continue
        platform = campaign["platform"]
        currency = platforms[platform]["currency"]
        deadline, _ = campaign_end(campaign)
        deadline_time = deadline if campaign["deadlineBasis"] == "day" else campaign["endsAt"]
        if campaign.get("quoteDeadlineUnconfirmed"):
            checked_at = escape(campaign["quoteCheckedAt"])
            date_note = (f'首购价 {checked_at} 核对 · 截止待确认；720p 扣分至 '
                         f'<time datetime="{escape(deadline_time)}">{deadline}</time>')
        else:
            date_note = f'截至 <time datetime="{escape(deadline_time)}">{deadline}</time>'
        for resolution in RESOLUTIONS:
            column = canvas["columns"].index(f"标准版 {resolution}")
            reading = canvas["rows"][platform][column]
            if campaign.get("rankingUseListCredits") and isinstance(reading, dict) and "original" in reading:
                reading = {**reading, "credits": reading["original"], "label": "按画布划线扣分"}
            for quote in campaign["quotes"]:
                for period, price_key in (("y", "annual"), ("q", "quarterly")):
                    credits = campaign_credits(reading, quote["tier"], period)
                    if price_key not in quote or not credits:
                        continue
                    label, months = period_info[period]
                    pay = Decimal(str(quote[price_key]))
                    pay_cny = pay * fx_rate if currency == "USD" else pay
                    double_months = campaign.get("doubleCreditsMonths", 0) if period == "y" else 0
                    monthly_clips, total_clips, total_credits = campaign_capacity(quote, credits, months, double_months)
                    if not total_clips:
                        continue
                    unit = minute_cost(pay_cny, total_clips, clip_seconds)
                    evidence = (reading.get("label") or ("扣分留档" if reading.get("sourceDate") else "")
                                if isinstance(reading, dict) else "")
                    meta = " · ".join(filter(None, (label, evidence)))
                    bonus = f"<small>前 {double_months} 月积分翻倍已计入</small>" if double_months else ""
                    if period == "y" and quote.get("annualCreditBonuses"):
                        bonus = "<small>已计入首年按月赠分</small>"
                    original_pay = f"<small>{cash(pay, currency)}</small>" if currency == "USD" else ""
                    platform_name = escape(DISPLAY_NAMES.get(platform, platform))
                    key = escape(campaign["id"])
                    upfront = cash(pay_cny.quantize(Decimal("1"), rounding=ROUND_HALF_UP), "CNY")
                    rounded_unit = cash(unit.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "CNY")
                    duration = Decimal(monthly_clips * clip_seconds) / 60
                    ranked_platforms[platform] = DISPLAY_NAMES.get(platform, platform)
                    row = f"""
        <tr data-promotion-offer="{key}" data-resolution="{resolution}" data-billing="{period}" data-tier="{escape(quote["tier"])}"
            data-period-clips="{total_clips}" data-monthly-clips="{monthly_clips}"
            data-platform="{escape(platform)}" data-platform-name="{platform_name}"
            data-pay="{pay_cny}" data-capacity="{duration}" data-unit="{unit}" data-rate="{credits * 60 / clip_seconds}" hidden>
          <td>
            <div class="compare-row-identity">
              <span class="compare-rank promotion-position"></span>
              <span class="compare-brand-wrap">{plogo(platform, "comparison-mark")}</span>
              <div class="compare-provider">
                <a class="compare-result-name" href="#{key}">{platform_name}</a>
                <small><button class="compare-tier-toggle promotion-tier-toggle" type="button" aria-expanded="false" hidden>
                  {escape(quote["tier"])}<span class="compare-tier-count"></span>
                </button><span class="promotion-tier-plain">{escape(quote["tier"])}</span><span>{escape(meta)}</span></small>
                <small class="promotion-offer-window">{date_note}</small>
              </div>
            </div>
          </td>
          <td class="promotion-pay">
            <span class="compare-mobile-metric" aria-hidden="true">首期实付</span>
            <span class="compare-metric compare-metric-primary" data-bar-metric="pay"><strong>{upfront}</strong><span class="compare-meter" aria-hidden="true"><i></i></span></span>{original_pay}
          </td>
          <td class="promotion-output">
            <span class="compare-mobile-metric" aria-hidden="true">月产能</span>
            <span class="compare-metric" data-bar-metric="capacity"><strong>{monthly_clips * clip_seconds / 60:g} 分钟</strong><span class="compare-meter" aria-hidden="true"><i></i></span></span>{bonus}
          </td>
          <td class="compare-rate-cell"><span class="compare-mobile-metric" aria-hidden="true">积分/分钟</span>{credits * 60 / clip_seconds:,.0f}
            <small class="compare-membership-total">{label}共 {total_credits:,} 分</small>
          </td>
          <td class="promotion-unit">
            <span class="compare-mobile-metric" aria-hidden="true">每分钟成本</span>
            <span class="compare-metric" data-bar-metric="unit"><strong>{rounded_unit}</strong><span class="compare-meter" aria-hidden="true"><i></i></span></span>
          </td>
          <td class="compare-pick-column"><a class="compare-pick promotion-details-link" href="#{key}" aria-label="查看 {platform_name} {escape(quote["tier"])} 活动详情">详情</a></td>
        </tr>"""
                    records.append((unit, pay_cny, row))
    rows = "".join(row for _, _, row in sorted(records, key=lambda record: record[:2]))
    options = "".join(
        f'<label><input type="radio" name="promotion-resolution" value="{resolution}"'
        f'{" checked" if resolution == DEFAULT_RESOLUTION else ""}><span>{resolution}</span></label>'
        for resolution in RESOLUTIONS
    )
    platform_options = ranking_filter_option("promotion-provider", "", "全部平台", "看所有符合条件的活动档位。", checked=True)
    platform_options += "".join(
        ranking_filter_option("promotion-provider", key, name, f"仅显示 {name} 的活动。")
        for key, name in ranked_platforms.items()
    )
    coverage_rows = "".join(
        f'<li data-promotion-coverage="{escape(campaign["id"])}" hidden>'
        f'<a href="#{escape(campaign["id"])}">{escape(DISPLAY_NAMES.get(campaign["platform"], campaign["platform"]))}</a>'
        f'<span>{escape(campaign["rankingNote"])}</span></li>'
        for campaign in campaigns if campaign.get("rankingNote")
    )
    return f"""
  <section class="benchmark-page promotion-ranking" id="promotion-ranking" aria-labelledby="promotion-ranking-title">
    <header class="benchmark-board-title">
      <div><h2 id="promotion-ranking-title">限时活动性价比榜</h2>
        <p class="compare-reference"><strong>参考规格</strong><span id="promotion-reference">Seedance 2.5 · 标准版 · {DEFAULT_RESOLUTION} · 16:9 · 全能参考 · {clip_seconds} 秒/次</span></p></div>
      <div class="compare-jump-links"><a href="#campaign-current">查看活动详情</a><button type="button" data-share="promotion">复制榜单链接</button></div>
    </header>
    <form id="promotion-rank-controls" class="compare-form">
      <div class="benchmark-controls">
        <div class="compare-specs">
          <fieldset class="compare-choice compare-axis">
            <legend>会员周期</legend><div>
              <label><input name="promotion-period" type="radio" value="" checked><span>全部周期</span></label>
              <label><input name="promotion-period" type="radio" value="q"><span>季付</span></label>
              <label><input name="promotion-period" type="radio" value="y"><span>年付</span></label>
            </div>
          </fieldset>
          <fieldset class="compare-choice compare-resolution">
            <legend>分辨率</legend><div>{options}</div>
          </fieldset>
        </div>
        <div class="board-guide"><span>每家平台按当前排序展示一档。不同平台积分面值不同，比较价格请看每分钟成本。</span>
          <a id="promotion-coverage-link" href="#promotion-ranking-coverage" hidden>其他平台为何未上榜 <span aria-hidden="true">→</span></a></div>
        <div class="compare-toolbar">
          {ranking_view_choices()}
          <label class="compare-search"><input id="promotion-search" type="search" placeholder="搜索平台或档位" aria-label="搜索平台或档位" autocomplete="off"></label>
          <details id="compare-options" class="compare-options">
            <summary aria-controls="promotion-filter-panel"><span class="compare-filter-mark" aria-hidden="true"></span>筛选<span id="compare-filter-scope">全部平台</span></summary>
            <div class="filter-popover" id="promotion-filter-panel" role="region" aria-labelledby="promotion-filter-title">
              <header class="filter-popover-heading"><h2 id="promotion-filter-title">筛选活动档位</h2>
                <button type="button" class="filter-popover-close" aria-label="关闭筛选"></button></header>
              <div class="compare-option-fields">{platform_options}</div>
              <div class="filter-popover-footer"><button type="button" id="promotion-reset">重置条件</button></div>
            </div>
          </details>
          {ranking_sort_menu("按每分钟成本")}
        </div>
      </div>
      <div class="benchmark-summary" id="promotion-summary" hidden>
        <div class="compare-result-status"><div class="compare-answer"><span>最低每分钟成本</span><strong id="promotion-best-price"></strong></div>
          <div class="compare-answer-context"><b id="promotion-best-plan"></b><small id="promotion-best-context"></small></div></div>
        <a class="benchmark-summary-link" id="promotion-best-link">查看活动详情</a>
      </div>
    </form>
    <div class="compare-results">
      <header class="compare-table-head">
        <span class="compare-table-count" id="promotion-ranking-status" role="status"></span>
        <p class="compare-order" id="promotion-order"></p>
        <button id="compare-all" type="button" aria-expanded="false" aria-controls="compare-grid" hidden>查看全部档位</button>
      </header>
      <div id="compare-grid">
        <table id="promotion-rank-table" aria-label="当前活动会员档位榜" hidden>
          {ranking_table_head("详情")}
          <tbody>{rows}</tbody>
        </table>
      </div>
      <figure class="compare-bar-figure" id="promotion-chart" hidden>
        <figcaption id="promotion-chart-title"></figcaption>
        <fieldset class="compare-choice compare-frontier-mode">
          <legend>图表指标</legend><div>
            <label><input name="promotion-chart-metric" type="radio" value="pay" checked><span>首期实付</span></label>
            <label><input name="promotion-chart-metric" type="radio" value="capacity"><span>月产能</span></label>
          </div>
        </fieldset>
        <div class="compare-bars-scroll" role="region" aria-label="档位柱形图，窄屏可横向滚动" tabindex="0">
          <div class="compare-bars" id="promotion-chart-bars"></div>
        </div>
        <p class="chart-feedback">点击柱条查看对应套餐的活动详情。</p>
      </figure>
    </div>
    <p class="campaign-empty" id="promotion-rank-empty" hidden>当前没有这个规格下可核算的有效活动。可切换分辨率或查看下方的活动明细。</p>
    <section class="promotion-ranking-coverage" id="promotion-ranking-coverage" aria-labelledby="promotion-coverage-title" hidden>
      <h3 id="promotion-coverage-title">已收录活动，暂未上榜</h3>
      <ul>{coverage_rows}</ul>
    </section>
    <noscript><p>启用 JavaScript 后可根据活动截止时间查看榜单。</p></noscript>
    <div class="compare-sr-only" id="promotion-share-status" role="status"></div>
    <details class="promotion-rank-method" id="promotion-rank-method">
      <summary>计算口径与上榜条件</summary>
      <p>以整期实付除以整期可生成分钟数，每月按完整任务取整。计入 updream 翻倍额度、小云雀首年已核实的按月赠分。基础月产能按套餐基础额度计算。</p>
      <p>榜单按所选规格的画布扣分估算。小云雀首购价来自官网当日核对，截止待确认。720p 按画布划线扣分估算整年，14 天带参扣分优惠、额外赠送会员月份、返积分及邀请码奖励见活动详情。</p>
      <p>美元按 {escape(fx["asOf"])} 的快照汇率折算（1 美元 = {fx_rate} 元人民币）。首期实付显示到整元，排序使用原始精度。</p>
    </details>
  </section>
"""


def promotions_view(data, platforms, canvas, plogo, cash, source_link, table, periods, clip_seconds, fx):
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
    ranking = campaign_ranking(data["campaigns"], platforms, canvas, plogo, cash, periods, clip_seconds, fx)
    html = f"""
<main class="compare-page campaign-page" data-skip-intro>
  <header class="compare-heading">
    <div><h1>限时活动</h1>
      <p>比较活动实付、每分钟成本和月产能。截止时间为北京时间。</p>
      <p class="compare-snapshot">最近更新 <time datetime="{checked}">{checked}</time></p></div>
    <nav class="compare-jump-links" aria-label="活动页导航">
      <a href="cost.html#membership-prices">查看常规会员报价</a>
    </nav>
  </header>
  <nav class="campaign-status-nav" aria-label="按活动状态跳转">
    <a href="#promotion-ranking">性价比榜</a>
    <a href="#campaign-current">当前活动 <span data-campaign-count="active"></span></a>
    <a href="#campaign-unconfirmed" data-campaign-unconfirmed hidden>截止待确认 <span data-campaign-count="unconfirmed"></span></a>
    <a href="#campaign-history">活动归档</a>
  </nav>
  {ranking}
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
