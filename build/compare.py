"""Cost comparison calculator for the main visitor flow."""
import json
from html import escape
from pathlib import Path


def membership_anchor(platform):
    return "membership-" + {"即梦": "jimeng", "小云雀": "xiaoyunque",
                            "RunningHub RHTV": "runninghub-rhtv"}.get(platform, platform.lower())


DISPLAY_NAMES = {"libtv": "LibTV", "Tapnow": "TapNow"}
RESOLUTIONS = ("480p", "720p")
DEFAULT_RESOLUTION = RESOLUTIONS[0]


def leaderboard_cta(href, label):
    return (
        f'<a class="benchmark-primary" href="{escape(href)}">{escape(label)}'
        '<i aria-hidden="true"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14m-7-7 7 7-7 7"/></svg></i></a>'
    )


def ranking_filter_option(group, value, title, description, *, checked=False, mark=""):
    icon = f'<i class="comparison-mark {escape(mark)}" aria-hidden="true"></i>' if mark else ""
    return (f'<label class="filter-option"><input type="radio" name="{group}" value="{escape(value)}"'
            f'{" checked" if checked else ""}><span class="filter-option-face">{icon}'
            f'<span class="filter-option-copy"><strong>{escape(title)}</strong><small>{escape(description)}</small></span>'
            f'<i class="filter-check" aria-hidden="true"></i></span></label>')


def ranking_view_choices():
    return """<fieldset class="compare-choice compare-rank-view" id="compare-rank-view">
        <legend>榜单视图</legend>
        <div>
          <label><input type="radio" name="rank-view" value="table" checked><span>榜单</span></label>
          <label><input type="radio" name="rank-view" value="chart"><span>价格与产能</span></label>
        </div>
      </fieldset>"""


def ranking_sort_menu(label):
    options = "".join(
        f'<button type="button" data-order="{key}" data-direction="{direction}" aria-pressed="false">'
        f'<span class="filter-option-copy"><strong>{title}</strong><small>{description}</small></span>'
        f'<i class="filter-check" aria-hidden="true"></i></button>'
        for key, direction, title, description in (
            ("pay", "asc", "首期实付最低", "优先查看本周期付款最少的方案。"),
            ("pay", "desc", "首期实付最高", "优先查看本周期付款最多的方案。"),
            ("capacity", "desc", "月产能最高", "每月可生成时长最多的方案排在前面。"),
            ("capacity", "asc", "月产能最低", "每月可生成时长最少的方案排在前面。"),
            ("rate", "asc", "积分/分钟最低", "单分钟积分消耗最少的方案排在前面。"),
            ("rate", "desc", "积分/分钟最高", "单分钟积分消耗最多的方案排在前面。"),
            ("unit", "asc", "每分钟成本最低", "优先查看每分钟生成成本最低的方案。"),
            ("unit", "desc", "每分钟成本最高", "优先查看每分钟生成成本最高的方案。"),
        )
    )
    return f"""
      <details class="compare-options board-sort" id="board-sort">
        <summary aria-controls="board-sort-panel">排名 <b id="board-sort-label">{escape(label)}</b></summary>
        <div class="filter-popover" id="board-sort-panel" role="region" aria-labelledby="board-sort-title">
          <header class="filter-popover-heading"><h2 id="board-sort-title">排名方式</h2>
            <button class="filter-popover-close" type="button" aria-label="关闭排名方式"></button></header>
          <div class="board-sort-options">{options}</div>
          <div class="filter-popover-footer"><small>排序适用于当前条件下符合要求的档位。</small></div>
        </div>
      </details>"""


def ranking_table_head(action):
    return f"""<thead><tr>
          <th scope="col"><span class="compare-identity-head"><span>排名</span><span>平台与档位</span></span></th>
          <th scope="col"><button type="button" data-sort="pay" aria-label="按首期实付排序">首期实付</button></th>
          <th scope="col"><button type="button" data-sort="capacity" aria-label="按月产能排序">月产能</button></th>
          <th scope="col"><button type="button" data-sort="rate" aria-label="按积分/分钟排序">积分/分钟</button></th>
          <th scope="col"><button type="button" data-sort="unit" aria-label="按每分钟成本排序"><span class="compare-unit-label">每分钟成本</span><span class="compare-unit-short" aria-hidden="true">¥/分钟</span></button></th>
          <th scope="col" class="compare-pick-column">{escape(action)}</th>
        </tr></thead>"""


def compare_dataset(rows, readings, periods, colors, logos, records_page, upfront_periods, clip_seconds, updated):
    plans = []
    for index, row in enumerate(rows):
        plat = row["plat"]
        plans.append({
            "id": index,
            "key": f"{plat}/{row['tier']}/{row['monthly']}",
            "platform": plat,
            "tier": row["tier"],
            "anchor": membership_anchor(plat),
            "videoExampleSeconds": row.get("videoExampleSeconds"),
            "quoteDates": row.get("quoteDates", {}),
            "renewals": row.get("renewals", {}),
            "currency": row.get("cur"),
            "periods": {key: [p["payCNY"], p["cr"]] for key, p in row["byP"].items()},
        })
    return {"updated": updated, "plans": plans, "readings": readings, "names": DISPLAY_NAMES, "colors": colors, "logos": logos,
            "upfrontPeriods": upfront_periods, "clipSeconds": clip_seconds,
            "recordsPage": records_page, "periods": {key: [label, months] for key, label, months, _ in periods}}


def compare_view(rows, readings, updated, periods, colors, logos, upfront_periods, clip_seconds, records_page="",
                 workspace=False, price_examples=None):
    platforms = list(readings)
    dataset = compare_dataset(rows, readings, periods, colors, logos, records_page, upfront_periods, clip_seconds, updated)
    if price_examples:
        dataset["priceExamples"] = price_examples
    plans = dataset["plans"]
    data = json.dumps(dataset, ensure_ascii=False).replace("<", "\\u003c")
    reference = (f'<p class="compare-reference"><strong>参考规格</strong>'
                 f'<span data-video-reference>Seedance 2.5 · 标准版 · {DEFAULT_RESOLUTION} · '
                 f'16:9 · 全能参考 · {clip_seconds} 秒/次</span></p>')
    resolution_options = "".join(
        f'<label><input type="radio" name="resolution" value="{index}"'
        f'{" checked" if label == DEFAULT_RESOLUTION else ""}><span>{label}</span></label>'
        for index, label in enumerate(RESOLUTIONS)
    )
    period_options = "".join(
        ranking_filter_option("period", key, label, f"比较 {months} 个月的首期实付。", checked=key == "m")
        for key, label, months, _ in periods
    )
    # Icons belong to the comparison criteria. View tabs use text alone.
    def criterion(path, label):
        return (f'<span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                f'stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" '
                f'aria-hidden="true"><path d="{path}"/></svg>{label}</span>')

    volume = criterion("M4 20v-5m5 5v-9m5 9V8m5 12V4", "按月用量")
    budget = criterion("M3 7h18v12H3z M3 7V5l15-2v4 M16 11h5v4h-5z", "按预算")
    standard = criterion("M3 6h18v12H3z M3 10h18 M8 6l-3 4m9-4-3 4m9-4-3 4", "标准版")
    flash = criterion("m14 2-10 12h7l-1 8 10-13h-7z", "Flash")
    sample = criterion("M6 3H3v4m15-4h3v4M3 17v4h4m14-4v4h-4 M9 8l7 4-7 4z", "样片模式")
    mode_choices = f"""
          <label><input type="radio" name="mode" value="target" checked>{volume}</label>
          <label><input type="radio" name="mode" value="budget">{budget}</label>
"""
    platform_marks = "".join(
        f'<i class="comparison-mark {escape(logos[name])}" title="{escape(DISPLAY_NAMES.get(name, name))}"></i>'
        for name in platforms
    )
    mode_fields = """<fieldset class="compare-choice">
      <legend>计算方式</legend>
      <div><label><input type="radio" name="mode" value="target" checked><span>按月用量</span></label>
      <label><input type="radio" name="mode" value="budget"><span>按预算</span></label></div>
    </fieldset>""" if workspace else ""
    heading = f"""
  <header class="compare-heading workspace-heading">
    <nav class="workspace-links" aria-label="相关页面">
      <a class="workspace-back" id="compare-selection-back" href="index.html">返回成本榜</a>
      <a class="workspace-quotes" href="{records_page}#membership-prices">会员报价</a>
    </nav>
    <div class="workspace-title">
      <div>
        <div class="workspace-title-line"><h1>会员方案对比</h1><span id="workspace-title-count">已选 0 / 4</span></div>
        <p>同一规格下比较实付、产能和每分钟成本。</p>
      </div>
      <div class="workspace-result-actions" id="workspace-result-actions" hidden>
        <button type="button" id="workspace-edit" aria-controls="workspace-picker" aria-expanded="false">调整档位</button>
        <button type="button" data-share="selected" hidden>复制对比链接</button>
      </div>
    </div>
  </header>
""" if workspace else f"""
  <header id="cost" class="benchmark-heading">
    <div class="benchmark-intro">
      <h1>生成一分钟视频<br>各平台要花多少钱</h1>
      <p class="benchmark-intro-copy">按每月用量找最低实付，<span>或输入预算看能生成多少分钟。</span></p>
      {reference}
      <nav class="benchmark-intro-links" aria-label="开始比较">
        {leaderboard_cta("#benchmark-board", "查看完整榜单")}
        {leaderboard_cta("promotions.html#promotion-ranking", "限时活动榜单")}
        <a href="?mode=budget#benchmark-board" data-start-budget>按预算选会员</a>
        <a href="glossary.html#scope">计算口径</a>
      </nav>
      <div class="benchmark-sample">
        <div class="benchmark-platform-marks" aria-hidden="true">{platform_marks}</div>
        <p><span>{len(platforms)} 家平台</span><span> · {len(plans)} 个会员档位</span><span> · <time datetime="{updated}">{updated} 更新</time></span></p>
      </div>
    </div>
    <figure class="benchmark-profile" aria-labelledby="profile-title" hidden>
      <figcaption>
        <div>
          <h2 id="profile-title">每月 15 分钟的首期实付</h2>
          <p id="profile-scope"></p>
        </div>
        <button type="button" id="profile-toggle" aria-expanded="false" aria-controls="profile-calculation" hidden>积分明细</button>
      </figcaption>
      <div id="profile-rows" class="profile-rows"></div>
      <div id="profile-calculation" class="profile-calculation" hidden>
        <dl id="profile-metrics"></dl>
        <a href="{records_page}#canvas-comparison">查看画布扣分依据</a>
      </div>
      <p class="profile-note"><span>按 {clip_seconds} 秒完整任务折算</span> <a id="profile-evidence" hidden>报价来源</a></p>
    </figure>
  </header>
"""
    overview = "" if workspace else f"""
  <section class="benchmark-overview" id="benchmark-overview" aria-label="成本总览">
    <div class="overview-usage">
      <header><h2 id="overview-usage-title">常用月用量</h2><p id="overview-scope"></p></header>
      <div id="overview-cases" class="overview-cases"></div>
      <button type="button" class="overview-expand" aria-expanded="false" aria-controls="overview-providers">平台总览</button>
    </div>
    <div class="overview-panel overview-providers" id="overview-providers" hidden>
      <header><h2 id="overview-provider-title">各平台达标档位</h2><a href="#benchmark-board">完整榜单</a></header>
      <div id="overview-platforms" class="overview-platforms"></div>
    </div>
  </section>
  <header class="benchmark-board-title" id="benchmark-board">
    <div><h2>会员档位榜</h2>{reference}</div>
    <div class="compare-jump-links">
      <a href="#compare-frontier">价格与产能分析</a>
      <button type="button" data-share="table">复制榜单链接</button>
    </div>
  </header>
"""
    board_mode = "" if workspace else f"""
      <fieldset class="compare-choice compare-mode-choice">
        <legend>计算方式</legend>
        <div>{mode_choices}</div>
      </fieldset>
"""
    summary = "" if workspace else """
    <div class="benchmark-summary">
      <div class="compare-result-status" id="compare-status" role="status" tabindex="-1"></div>
      <a class="benchmark-summary-link" id="compare-answer-link" hidden>查看会员报价</a>
    </div>
"""
    rank_toolbar = "" if workspace else f"""
      {ranking_view_choices()}
      <label class="compare-search">
        <input type="search" id="compare-search" aria-label="搜索平台" placeholder="搜索平台" autocomplete="off">
      </label>
"""
    board_note = "" if workspace else """
      <div class="board-guide"><span id="board-guidance">按月用量选档，点平台下方的档位可展开明细。</span>
        <a href="glossary.html#scope">计算口径说明 <span aria-hidden="true">→</span></a></div>"""
    sort_menu = "" if workspace else ranking_sort_menu("按实付")
    tabs = [("period", "会员周期"), ("amount", "用量条件")]
    platform_fields = ""
    if not workspace:
        tabs.append(("platform", "平台"))
        choices = ranking_filter_option("provider", "", "全部平台", f"比较收录的 {len(platforms)} 家平台。", checked=True)
        for name in platforms:
            count = sum(plan["platform"] == name for plan in plans)
            choices += ranking_filter_option("provider", name, DISPLAY_NAMES.get(name, name), f"收录 {count} 个会员档位。",
                                              mark=logos[name])
        platform_fields = f'<div id="filter-platform" role="tabpanel" aria-labelledby="tab-platform" hidden>{choices}</div>'
    filter_tabs = "".join(
        f'<button type="button" role="tab" id="tab-{key}" aria-controls="filter-{key}" '
        f'aria-selected="{str(key == "period").lower()}" tabindex="{0 if key == "period" else -1}">{label}</button>'
        for key, label in tabs
    )
    picked = """
    <aside id="compare-picked" class="workspace-tray" aria-labelledby="workspace-tray-title" hidden>
      <div class="workspace-tray-head">
        <h2 id="workspace-tray-title">已选方案</h2>
        <span id="compare-picked-count" role="status" aria-label="已选 0 档，共可选 4 档">0 / 4</span>
      </div>
      <div class="workspace-tray-actions">
        <button type="button" id="compare-picked-clear" hidden>清空</button>
        <button type="button" id="compare-picked-open" aria-controls="compare-selection" disabled>查看对比<i class="workspace-arrow" aria-hidden="true"></i></button>
      </div>
    </aside>
""" if workspace else """
    <div id="compare-picked" class="compare-picked" hidden>
      <div id="compare-picked-plans" class="compare-picked-plans" aria-label="已选档位"></div>
      <span id="compare-picked-count" role="status"></span>
      <button type="button" id="compare-picked-clear">清空</button>
      <button type="button" id="compare-picked-open">并排比较</button>
    </div>
"""
    record_links = f"""
    <nav class="compare-record-links compare-result-links" aria-label="核对价格与来源">
      <a href="{records_page}#membership-prices">会员报价</a>
      <a href="{records_page}#canvas-comparison">画布扣分</a>
      <a href="promotions.html">限时活动</a>
      <a href="{records_page}#pricing-evidence">采集截图</a>
    </nav>
"""
    tools = f"""
  <form id="compare-form" class="compare-form">
{heading}
{overview}
    <div class="benchmark-controls">
    <div class="compare-specs">
{board_mode}
      <fieldset id="compare-model" class="compare-choice compare-axis">
        <legend>生成模式</legend>
        <div>
          <label><input type="radio" name="model" value="0" checked>{standard}</label>
          <label><input type="radio" name="model" value="2">{flash}</label>
          <label><input type="radio" name="model" value="4">{sample}</label>
        </div>
      </fieldset>
      <fieldset class="compare-choice compare-resolution">
        <legend>分辨率</legend>
        <div>{resolution_options}</div>
      </fieldset>
    </div>
{board_note}
    <div class="compare-toolbar">
{rank_toolbar}
      <details id="compare-options" class="compare-options">
        <summary aria-controls="compare-filter-panel"><span class="compare-filter-mark" aria-hidden="true"></span>{'调整条件' if workspace else '筛选'}<span id="compare-filter-scope"></span></summary>
        <div id="compare-filter-panel" class="filter-popover" role="region" aria-labelledby="compare-filter-title">
          <header class="filter-popover-heading">
            <h2 id="compare-filter-title">{'调整对比条件' if workspace else '筛选会员档位'}</h2>
            <button type="button" class="filter-popover-close" aria-label="关闭筛选"></button>
          </header>
          <div class="filter-tabs" role="tablist" aria-label="筛选条件">{filter_tabs}</div>
          <div class="compare-option-fields">
            <div id="filter-period" role="tabpanel" aria-labelledby="tab-period">{period_options}</div>
            <div id="filter-amount" role="tabpanel" aria-labelledby="tab-amount" hidden>
{mode_fields}
      <div id="compare-target-panel" class="compare-amount">
        <div class="compare-volume-pair">
        <label class="compare-field" for="compare-target"><span class="filter-caption">每月时长</span>
          <span class="compare-input-unit">
            <input id="compare-target" type="number" inputmode="decimal" min="0.01" max="{10000 * clip_seconds / 60:g}" step="0.01" value="15" aria-describedby="compare-target-estimate compare-amount-error" required>
            <span aria-hidden="true">分钟/月</span>
          </span>
        </label>
        <label class="compare-field" for="compare-clips"><span class="filter-caption">每月条数</span>
          <span class="compare-input-unit">
            <input id="compare-clips" type="number" inputmode="numeric" min="1" max="10000" step="1" value="{15 * 60 // clip_seconds}" aria-describedby="compare-target-estimate compare-amount-error" required>
            <span aria-hidden="true">条/月</span>
          </span>
        </label>
        </div>
        <div class="compare-presets" aria-label="常用月用量">
          <button type="button" data-target="5" aria-pressed="false">5 分钟</button>
          <button type="button" data-target="15" aria-pressed="true">15 分钟</button>
          <button type="button" data-target="30" aria-pressed="false">30 分钟</button>
        </div>
        <p id="compare-target-estimate" class="compare-target-estimate"></p>
      </div>
      <div id="compare-budget-panel" class="compare-amount" hidden>
        <label class="compare-field" for="compare-budget"><span class="filter-caption">本周期总预算</span>
          <span class="compare-input-unit">
            <input id="compare-budget" type="number" inputmode="decimal" min="1" max="1000000" step="0.01" value="1000" aria-describedby="compare-amount-error" required disabled>
            <span aria-hidden="true">元</span>
          </span>
        </label>
        <div class="compare-presets" aria-label="常用周期预算">
          <button type="button" data-budget="300" aria-pressed="false">¥300</button>
          <button type="button" data-budget="1000" aria-pressed="true">¥1,000</button>
          <button type="button" data-budget="3000" aria-pressed="false">¥3,000</button>
        </div>
      </div>
            <p id="compare-amount-error" class="compare-amount-error" hidden></p>
            </div>
{platform_fields}
          </div>
          <div class="filter-popover-footer">
              <small>更改条件后自动重算。</small>
              <button id="compare-reset" type="button" aria-label="重置所有榜单条件">重置条件</button>
          </div>
        </div>
      </details>
{sort_menu}
    </div>
    </div>
{summary}
  </form>
"""
    rank = f"""
  <section id="compare-results" class="compare-results" aria-labelledby="compare-results-title">
    <header class="compare-table-head">
      <h2 id="compare-results-title" class="compare-sr-only">会员档位</h2>
      <span class="compare-table-count" id="matched-count"></span>
      <p id="compare-order" class="compare-order"></p>
      <button id="compare-all" type="button" aria-expanded="false" aria-controls="compare-grid" hidden>查看全部档位</button>
    </header>
    <figure id="compare-bar-figure" class="compare-bar-figure" hidden>
      <figcaption id="compare-bar-label"></figcaption>
      <div class="compare-bars-scroll" role="region" aria-label="档位柱形图，窄屏可横向滚动" tabindex="0"><div id="compare-bars" class="compare-bars"></div></div>
      <p id="compare-bar-feedback" class="chart-feedback">指向或聚焦柱条查看档位数据。点选可跳到榜单中的对应档位。</p>
    </figure>
    <div id="compare-grid">
      <table aria-label="符合规格的会员方案">
        {ranking_table_head("对比")}
        <tbody id="compare-rows"></tbody>
      </table>
    </div>
{picked}
    <p id="compare-coverage" class="compare-coverage"></p>
    <p id="compare-calc-note" class="compare-calc-note"></p>
{record_links}
    <noscript><p>启用 JavaScript 可以实时计算。<a href="cycles.html#allperiod">查看固定规格的完整对比表</a></p></noscript>
  </section>
  <section id="compare-frontier" class="compare-frontier" aria-labelledby="compare-frontier-title" hidden>
    <header class="compare-result-head">
      <h2 id="compare-frontier-title">价格与产能分析</h2>
      <fieldset class="compare-choice compare-frontier-mode">
        <legend>横轴</legend>
        <div>
          <label><input type="radio" name="frontier-metric" value="spend" checked><span>首期实付</span></label>
          <label><input type="radio" name="frontier-metric" value="unit"><span>满产每分钟成本</span></label>
        </div>
      </fieldset>
    </header>
    <p id="compare-frontier-note"></p>
    <div id="compare-chart-platforms" class="compare-chart-platforms" role="group" aria-label="图上平台"></div>
    <div class="compare-frontier-layout">
      <figure class="compare-frontier-chart">
        <figcaption>月产能（分钟）</figcaption>
        <div id="compare-frontier-y" class="compare-frontier-y" aria-hidden="true"></div>
        <div id="compare-frontier-plot" class="compare-frontier-plot" role="group" aria-label="可点击的会员档位散点"></div>
        <div id="compare-frontier-x" class="compare-frontier-x" aria-hidden="true"></div>
        <div id="compare-frontier-axis" class="compare-frontier-axis"></div>
      </figure>
      <p class="compare-frontier-key" aria-label="图例"><span>同等支出或单价下的最高月产能</span><span>当前档位中位数</span></p>
      <p id="compare-frontier-feedback" class="chart-feedback">指向或聚焦散点预览数据。点选可固定档位明细。</p>
    </div>
    <div id="compare-point-detail" class="compare-point-detail" aria-live="polite" hidden></div>
    <details class="compare-frontier-data">
      <summary id="compare-frontier-count">图中档位</summary>
      <div id="compare-frontier-list" class="compare-frontier-list" aria-label="图中档位"></div>
    </details>
  </section>
"""
    picker = f"""
    <section id="workspace-picker" class="workspace-picker" aria-labelledby="workspace-picker-title">
      <div id="workspace-shortcuts" class="workspace-shortcuts" role="group" aria-label="选择对比方式"></div>
      <header class="workspace-picker-heading">
        <div>
          <h2 id="workspace-picker-title">选择会员档位</h2>
          <p id="workspace-picker-scope"></p>
        </div>
      </header>
      <div id="compare-picked-plans" class="workspace-tray-plans" aria-label="已选档位"></div>
      <div class="workspace-picker-tools">
        <label class="compare-search workspace-search">
          <input id="workspace-search" type="search" aria-label="搜索平台、档位或积分" placeholder="搜索平台、档位或积分" autocomplete="off">
        </label>
        <details class="workspace-platform-filter" id="workspace-platform-filter">
          <summary><span id="workspace-platform-label">全部平台</span></summary>
          <div id="workspace-platforms" class="workspace-platforms" role="group" aria-label="按平台筛选"></div>
        </details>
      </div>
      <p id="workspace-picker-error" class="workspace-picker-error" role="status" hidden></p>
      <div class="workspace-list-head">
        <p id="workspace-plan-status" class="workspace-plan-status" role="status"></p>
        <label class="workspace-qualified"><input id="workspace-qualified" type="checkbox">只看达标档位</label>
        <button type="button" id="workspace-plan-more" class="workspace-plan-more" aria-controls="workspace-plan-grid" aria-expanded="false" hidden>显示全部档位</button>
        <button type="button" id="workspace-search-clear" class="workspace-plan-more" hidden>清除筛选</button>
      </div>
      <div id="workspace-plan-grid" class="workspace-plan-grid" aria-label="可选档位"></div>
      <noscript><p>启用 JavaScript 后可选择档位。<a href="cycles.html#allperiod">查看会员档位表</a></p></noscript>
    </section>
{picked}
"""
    selection = f"""
{picker}
  <section id="compare-selection" class="compare-selection" aria-labelledby="compare-selection-title" hidden>
    <header>
      <div>
        <h2 id="compare-selection-title" tabindex="-1">对比结果</h2>
        <p id="compare-selection-scope"></p>
      </div>
    </header>
    <fieldset class="compare-choice workspace-result-views" id="workspace-result-views">
      <legend class="compare-sr-only">对比指标</legend>
      <div>
        <label><input type="radio" name="result-view" value="overview" checked><span>成本概览</span></label>
        <label><input type="radio" name="result-view" value="credits"><span>积分与产能</span></label>
        <label><input type="radio" name="result-view" value="all"><span>完整明细</span></label>
      </div>
    </fieldset>
    <section class="workspace-difference" id="workspace-difference" aria-labelledby="workspace-difference-title">
      <header>
        <h3 id="workspace-difference-title">与基准档位相比</h3>
        <fieldset class="compare-choice workspace-baseline">
          <legend>基准档位</legend>
          <div id="workspace-baseline-options"></div>
        </fieldset>
      </header>
      <div id="workspace-difference-values" class="workspace-difference-values"></div>
    </section>
    <p id="compare-selection-swipe" class="compare-selection-swipe" hidden>横向滑动查看其余档位。</p>
    <div id="compare-selection-table" class="compare-selection-scroll" role="region" aria-label="所选档位的费用与积分" tabindex="0"></div>
    <p id="compare-calc-note" class="compare-calc-note"></p>
{record_links}
  </section>
"""
    html = f"""
<main id="compare-tool" class="compare-page{' compare-workspace' if workspace else ' benchmark-page'}" data-skip-intro>
{tools}
{selection if workspace else rank}
  <div id="compare-share-status" class="compare-sr-only" role="status"></div>
</main>
"""
    js = (COMPARE_JS.replace("__COMPARE_CHARTS__", COMPARE_CHARTS)
          .replace("__COMPARE_OVERVIEW__", COMPARE_OVERVIEW)
          .replace("__COMPARE_PICKER__", COMPARE_PICKER)
          .replace("__COMPARE_OFFER__", COMPARE_OFFER)
          .replace("__COMPARE_DATA__", data))
    return html, js


def membership_budget_view(dataset):
    def choices(name, caption, options, selected):
        radios = "".join(
            f'<label><input type="radio" name="{name}" value="{escape(value)}"'
            f'{" checked" if value == selected else ""}><span>{escape(label)}</span></label>'
            for value, label in options
        )
        return (f'<fieldset class="compare-choice member-{name}-control">'
                f'<legend>{caption}</legend><div>{radios}</div></fieldset>')

    model_choice = choices("model", "生成模式", [("0", "标准版"), ("2", "Flash"), ("4", "样片模式")], "0")
    resolution_choice = choices("res", "分辨率", [(str(i), label) for i, label in enumerate(RESOLUTIONS)],
                                str(RESOLUTIONS.index(DEFAULT_RESOLUTION)))
    period_choice = choices("period", "会员周期", [(key, label) for key, (label, _) in dataset["periods"].items()], "m")
    metric_choice = choices("metric", "比较指标", [("capacity", "月产能"), ("unit", "每分钟成本")], "capacity")
    html = f"""
  <div class="membership-dashboard" id="member-budgets">
    <section class="membership-figure" aria-labelledby="member-chart-title">
      <header><h2 id="member-chart-title">三种预算下能生成多少分钟</h2>
        <p class="compare-reference"><strong>参考规格</strong><span id="member-reference">Seedance 2.5 · 标准版 · {DEFAULT_RESOLUTION} · 16:9 · 全能参考 · {dataset["clipSeconds"]} 秒/次</span></p>
        <p id="member-figure-note"></p>
      </header>
      <form class="member-controls" id="member-controls">
        {model_choice}
        {resolution_choice}
        {period_choice}
        {metric_choice}
      </form>
      <figure class="member-bars" id="member-bars" aria-label="按预算分组的会员比较"></figure>
      <p id="member-chart-hint" class="member-chart-hint">指向或聚焦柱条查看档位数据。点选可按预算和平台筛选套餐。</p>
      <p class="member-chart-method">分钟数按完整任务的累计时长计算，周期合计见各档明细。</p>
    </section>
    <section id="member-picker" class="member-picker" aria-labelledby="member-picker-title">
      <header><h2 id="member-picker-title">按预算选会员</h2>
        <p>按首期实付筛选每月至少能生成 1 条的档位。一次到账的套餐另列整期用量。</p>
      </header>
      <div class="member-picker-layout">
        <aside class="member-rail" aria-label="套餐筛选">
          <label class="member-custom">预算上限（元）<input id="member-amount" type="number" inputmode="decimal"
            value="1000" min="1" max="1000000" step="0.01" required></label>
          <div id="member-bands" class="member-filter-items" role="group" aria-label="常用预算"></div>
          <h3>平台</h3>
          <div id="member-providers" class="member-filter-items" role="group" aria-label="预算内的平台"></div>
        </aside>
        <div class="member-results">
          <div class="member-results-head">
            <p id="member-status" class="member-status" role="status"></p>
            <button id="member-expand" type="button" aria-controls="member-plans" aria-expanded="false" hidden>查看全部档位</button>
          </div>
          <div id="member-plans" class="member-plans"></div>
          <div id="member-picks" class="member-picks" hidden>
            <span id="member-pick-count" role="status"></span><button id="member-clear" type="button">清空</button>
            <a id="member-compare" hidden>查看对比</a>
          </div>
        </div>
      </div>
    </section>
  </div>
"""
    js = (COMPARE_BUDGET.replace("__COMPARE_OFFER__", COMPARE_OFFER)
          .replace("__MEMBERSHIP_LEDGER__", MEMBERSHIP_LEDGER)
          .replace("__COMPARE_DATA__", json.dumps(dataset, ensure_ascii=False).replace("<", "\\u003c")))
    return html, js


def membership_ledger_js(dataset):
    data = json.dumps(dataset, ensure_ascii=False).replace("<", "\\u003c")
    return f"\n(() => {{\n  const data = {data};\n{COMPARE_OFFER}\n{MEMBERSHIP_LEDGER}\n  bindMembershipLedger()();\n}})();\n"


COMPARE_CSS = Path(__file__).with_name("compare_style.css").read_text(encoding="utf-8")
COMPARE_CHARTS = Path(__file__).with_name("compare_charts.js").read_text(encoding="utf-8")
COMPARE_OVERVIEW = Path(__file__).with_name("compare_overview.js").read_text(encoding="utf-8")
COMPARE_PICKER = Path(__file__).with_name("compare_picker.js").read_text(encoding="utf-8")
COMPARE_BUDGET = Path(__file__).with_name("compare_budget.js").read_text(encoding="utf-8")
MEMBERSHIP_LEDGER = Path(__file__).with_name("membership_ledger.js").read_text(encoding="utf-8")
RECORD_CHOICES_JS = Path(__file__).with_name("record_choices.js").read_text(encoding="utf-8")
COMPARE_OFFER = r"""
  const countText = value => value.toLocaleString('zh-CN');
  const pointsText = value => countText(value) + ' 分';
  const upfrontMoney = new Intl.NumberFormat('zh-CN', {
    style: 'currency', currency: 'CNY', maximumFractionDigits: 0,
  });
  const minuteScale = 60 / data.clipSeconds;
  const perMinute = perClipValue => perClipValue * minuteScale;
  const outputMinutes = clips => clips * data.clipSeconds / 60;
  const tasksForMinutes = minutes => Math.ceil(minutes * minuteScale);
  const minuteDuration = minutes => countText(minutes) + ' 分钟';
  const minutesText = clips => minuteDuration(outputMinutes(clips));
  const minuteCreditsText = credits => countText(perMinute(credits)) + ' 积分/分钟';
  const referenceText = spec => 'Seedance 2.5 · ' + spec + ' · 16:9 · 全能参考 · ' + data.clipSeconds + ' 秒/次';

  function allowanceAt(plan, periodKey) {
    const pricing = plan.periods[periodKey];
    if (!pricing) return null;
    const [pay, monthlyCredits] = pricing;
    const [periodLabel, months] = data.periods[periodKey];
    const upfront = (data.upfrontPeriods[plan.platform] || []).includes(periodKey);
    return {pay, monthlyCredits, periodLabel, months, upfront, periodCredits: monthlyCredits * months};
  }

  // 月用量与月预算榜均要求每月可持续完成至少一条。整期零散产能仍可在报价表查阅。
  const monthlyViable = offer => offer.capacity > 0;
  const costForClips = (offer, count) => Math.round(offer.pay * 100) * 60 / (count * data.clipSeconds * 100);
  const fullMinuteCost = offer => costForClips(offer, offer.periodCapacity);
  const periodOnly = offer => offer.upfront && offer.periodCapacity > 0 && !monthlyViable(offer);
  const periodOnlyText = offer => offer.periodLabel + '共 ' + countText(offer.periodCapacity) + ' 条，无法每月生成 1 条';

  function priceNote(plan, periodKey) {
    const quoted = plan.quoteDates[periodKey];
    return quoted && quoted < data.updated ? quoted.slice(5) + ' 留档价' : '';
  }

  function renewalText(plan, periodKey) {
    const price = plan.renewals[periodKey];
    return price == null ? '' : (plan.currency === 'USD' ? '$' : '¥') + countText(price);
  }

  function readingFor(plan, spec, periodKey) {
    const reading = data.readings[plan.platform][spec];
    if ((reading.tier && reading.tier !== plan.tier) || (reading.period && reading.period !== periodKey)) {
      return '该档位及周期的扣分待核实';
    }
    return reading;
  }

  function offerAt(plan, spec, periodKey) {
    const reading = readingFor(plan, spec, periodKey);
    const allowance = allowanceAt(plan, periodKey);
    if (!allowance || typeof reading === 'string') return null;
    const creditsPerClip = typeof reading === 'number' ? reading : reading.credits;
    const capacity = Math.floor(allowance.monthlyCredits / creditsPerClip);
    const spent = capacity * creditsPerClip;
    const periodCapacity = allowance.upfront
      ? Math.floor(allowance.periodCredits / creditsPerClip) : capacity * allowance.months;
    const periodSpent = periodCapacity * creditsPerClip;
    return {plan, ...allowance, capacity, creditsPerClip, spent, remaining:allowance.monthlyCredits - spent,
      priceNote:priceNote(plan, periodKey),
      periodCapacity, periodSpent, periodRemaining:allowance.periodCredits - periodSpent,
      sourceDate:reading.date || reading.sourceDate,
      sourceLabel:reading.label || (reading.sourceDate ? '留档' : ''), sourceDetail:reading.detail || ''};
  }

  function allowanceText(allowance) {
    return (allowance.upfront ? '月均 ' : '每月 ') + pointsText(allowance.monthlyCredits);
  }

  function periodUsageText(offer) {
    const mode = offer.upfront ? '一次到账' : '合计';
    return offer.periodLabel + mode + ' ' + pointsText(offer.periodCredits) + ' · ' + minutesText(offer.periodCapacity)
      + '（' + countText(offer.periodCapacity) + ' 条）· 用 ' + pointsText(offer.periodSpent)
      + ' · 余 ' + pointsText(offer.periodRemaining);
  }
""".strip("\n")


COMPARE_JS = r"""
(function(){
  const root = document.getElementById('compare-tool');
  const form = document.getElementById('compare-form');
  const result = document.getElementById('compare-status');
  const answerLink = document.getElementById('compare-answer-link');
  const filterScope = document.getElementById('compare-filter-scope');
  const table = document.getElementById('compare-grid');
  const rows = document.getElementById('compare-rows');
  const coverage = document.getElementById('compare-coverage');
  const order = document.getElementById('compare-order');
  const title = document.getElementById('compare-results-title');
  const calcNote = document.getElementById('compare-calc-note');
  const sortButtons = table?.querySelectorAll('[data-sort]') || [];
  const model = form.elements.namedItem('model');
  const resolution = form.elements.namedItem('resolution');
  const period = form.elements.namedItem('period');
  const mode = form.elements.namedItem('mode');
  const target = document.getElementById('compare-target');
  const clips = document.getElementById('compare-clips');
  let invalidClips = false;
  const targetEstimate = document.getElementById('compare-target-estimate');
  const budget = document.getElementById('compare-budget');
  const targetPanel = document.getElementById('compare-target-panel');
  const budgetPanel = document.getElementById('compare-budget-panel');
  const amountError = document.getElementById('compare-amount-error');
  const platform = form.elements.namedItem('provider');
  const search = document.getElementById('compare-search');
  const showAll = document.getElementById('compare-all');
  const rankView = document.getElementById('compare-rank-view');
  const chartView = rankView?.querySelector('[value=chart]');
  const selection = document.getElementById('compare-selection');
  const workspace = Boolean(selection);
  const selectionTitle = document.getElementById('compare-selection-title');
  const selectionScope = document.getElementById('compare-selection-scope');
  const selectionTable = document.getElementById('compare-selection-table');
  const selectionSwipe = document.getElementById('compare-selection-swipe');
  const selectionBack = document.getElementById('compare-selection-back');
  const shareSelection = root.querySelector('[data-share=selected]');
  const shareStatus = document.getElementById('compare-share-status');
  const pickedBar = document.getElementById('compare-picked');
  const pickedPlans = document.getElementById('compare-picked-plans');
  const pickedCount = document.getElementById('compare-picked-count');
  const pickedOpen = document.getElementById('compare-picked-open');
  const pickedClear = document.getElementById('compare-picked-clear');
  const picked = new Set();
  const rowPlans = new Map();
  const pickLimit = 4;
  const presets = form.querySelectorAll('[data-target], [data-budget]');
  const data = __COMPARE_DATA__;
  const money = new Intl.NumberFormat('zh-CN', {style:'currency', currency:'CNY', trailingZeroDisplay:'stripIfInteger'});
  const perClip = new Intl.NumberFormat('zh-CN', {style:'currency', currency:'CNY'});
  const query = new URLSearchParams(location.search);
  const defaultMode = query.get('mode') === 'budget' ? 'budget' : 'target';
  const nameOf = platformName => data.names[platformName] || platformName;
  const matchesPlatform = name => (!platform.value || platform.value === name)
    && nameOf(name).toLowerCase().includes(search.value.trim().toLowerCase());
  const sortMenu = document.getElementById('board-sort');
  const sortLabel = document.getElementById('board-sort-label');
  const orderChoices = sortMenu?.querySelectorAll('[data-order]');
  const sortLabels = {pay:'实付', capacity:'产能', rate:'积分/分钟', unit:'每分钟成本'};
  let includeAll = false;
  let sort = null;
  let expandedTierPlatform = '';
  __COMPARE_CHARTS__
  __COMPARE_OVERVIEW__
  __COMPARE_OFFER__
  __COMPARE_PICKER__
  mode.value = defaultMode;
  for (const [key, group] of [['model', model], ['res', resolution], ['period', period]]) {
    const value = query.get(key);
    if ([...group].some(input => input.value === value)) group.value = value;
  }
  const initialAmount = defaultMode === 'budget' ? budget : target;
  initialAmount.disabled = false;
  let savedAmount = query.get(defaultMode === 'budget' ? 'amount' : 'minutes');
  if (defaultMode === 'target' && savedAmount === null && query.has('amount')) {
    const legacyTasks = Number(query.get('amount'));
    if (Number.isInteger(legacyTasks) && legacyTasks > 0) savedAmount = String(outputMinutes(legacyTasks));
  }
  if (savedAmount !== null) {
    const value = initialAmount.value;
    initialAmount.value = savedAmount;
    if (!initialAmount.validity.valid) initialAmount.value = value;
  }
  if (platform && [...platform].some(option => option.value === query.get('platform'))) platform.value = query.get('platform');
  if (search) search.value = query.get('q') || '';
  if (chartView && query.get('view') === 'chart') chartView.checked = true;
  includeAll = query.get('all') === '1';
  for (const key of query.getAll('tier').slice(0, Object.keys(data.readings).length)) {
    const plan = data.plans.find(item => item.key === key);
    if (plan) rowPlans.set(plan.platform, plan.id);
  }
  for (const key of query.getAll('plan').slice(0, pickLimit)) {
    const plan = data.plans.find(item => item.key === key);
    if (plan) picked.add(plan.id);
  }
  if (workspace) workspaceEditing = picked.size < 2 || location.hash === '#workspace-picker';
  if (table) table.dataset.mode = mode.value;
  const [sortFromLink, sortDirection] = (query.get('sort') || '').split('-');
  if (Object.hasOwn(sortLabels, sortFromLink) && ['asc', 'desc'].includes(sortDirection)) {
    sort = {key:sortFromLink, descending:sortDirection === 'desc'};
  }

  const returningToBudget = workspace && query.get('from') === 'member';

  function stateLink(toWorkspace, keepPicks) {
    const byBudget = mode.value === 'budget';
    const input = byBudget ? budget : target;
    const path = toWorkspace && !workspace ? 'compare.html'
      : (!toWorkspace && workspace ? (returningToBudget ? 'cost.html' : 'index.html') : location.pathname);
    const link = new URL(path, location.href);
    link.search = new URLSearchParams({model:model.value, res:resolution.value,
      period:period.value, mode:mode.value,
      [byBudget ? 'amount' : 'minutes']:input.validity.valid ? input.value : input.defaultValue});
    const provider = platform?.value ?? query.get('platform');
    const keyword = search?.value.trim() ?? query.get('q');
    if (provider) link.searchParams.set('platform', provider);
    if (keyword) link.searchParams.set('q', keyword);
    if (sort) link.searchParams.set('sort', sort.key + (sort.descending ? '-desc' : '-asc'));
    const chart = chartView ? chartView.checked : query.get('view') === 'chart';
    if (chart) link.searchParams.set('view', 'chart');
    if (!toWorkspace && !returningToBudget) {
      if (!chart) link.searchParams.set('view', 'table');
      link.hash = 'benchmark-board';
    }
    if (includeAll) link.searchParams.set('all', '1');
    for (const id of rowPlans.values()) link.searchParams.append('tier', data.plans[id].key);
    if (keepPicks) {
      for (const id of picked) link.searchParams.append('plan', data.plans[id].key);
    }
    if (returningToBudget) {
      if (toWorkspace) link.searchParams.set('from', 'member');
      else {
        link.hash = 'member-picker';
        link.searchParams.set('mode', 'budget');
        link.searchParams.set('amount', budget.valueAsNumber >= 1 && budget.valueAsNumber <= 1000000
          ? budget.value : budget.defaultValue);
      }
    }
    if (workspace && toWorkspace) {
      link.hash = location.hash;
      const view = resultViews.querySelector(':checked').value;
      if (view !== 'overview') link.searchParams.set('result', view);
      if (picked.has(baselineId)) link.searchParams.set('base', data.plans[baselineId].key);
    }
    return link;
  }

  // 已分享的旧版榜单链接也进入新的对比页。
  if (!workspace && picked.size >= 2 && !['table', 'chart'].includes(query.get('view'))) {
    location.replace(stateLink(true, true));
    return;
  }

  async function copyLink(button) {
    const link = stateLink(workspace, workspace);
    if (workspace) link.hash = 'compare-selection';
    try {
      await navigator.clipboard.writeText(link.href);
      shareStatus.textContent = button.textContent = '链接已复制';
    } catch {
      history.replaceState(null, '', link);
      shareStatus.textContent = button.textContent = '链接已放在地址栏';
    }
    setTimeout(() => { button.textContent = button.dataset.share === 'selected' ? '复制对比链接' : '复制榜单链接'; }, 2800);
  }

  function suggest(label, apply){
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'compare-suggestion';
    button.textContent = label;
    button.addEventListener('click', () => {
      apply();
      render();
      result.focus({preventScroll:true});
    });
    result.append(button);
  }

  function compactMetricLabel(text) {
    const caption = document.createElement('span');
    caption.className = 'compare-mobile-metric';
    caption.setAttribute('aria-hidden', 'true');
    caption.textContent = text;
    return caption;
  }

  function addMetric(row, key, caption, label, value, max, primary) {
    const cell = row.insertCell();
    const metric = document.createElement('span');
    metric.className = 'compare-metric';
    metric.dataset.barMetric = key;
    const number = document.createElement('span');
    number.textContent = label;
    metric.append(number);
    if (value !== null) {
      const track = document.createElement('span');
      track.className = 'compare-meter';
      track.setAttribute('aria-hidden', 'true');
      const bar = document.createElement('i');
      bar.style.width = (value / max * 100) + '%';
      metric.classList.toggle('compare-metric-primary', primary);
      track.append(bar);
      metric.append(track);
    }
    cell.append(compactMetricLabel(caption), metric);
    return cell;
  }

  function appendCapacityUsage(cell, offer) {
    const usage = document.createElement('small');
    usage.className = 'compare-credit-usage';
    for (const text of ['满产 ' + countText(offer.capacity) + ' 条', '用 ' + pointsText(offer.spent), '余 ' + pointsText(offer.remaining)]) {
      const value = document.createElement('span');
      value.textContent = text;
      usage.append(value);
    }
    cell.append(usage);
  }

  function recordHref(plan, overrides = {}) {
    const byBudget = mode.value === 'budget';
    const input = byBudget ? budget : target;
    const scope = new URLSearchParams({model:model.value, res:resolution.value, period:period.value,
      mode:mode.value, [byBudget ? 'amount' : 'minutes']:input.validity.valid ? input.value : input.defaultValue, ...overrides});
    return data.recordsPage + '?' + scope + '#' + (plan?.anchor || 'membership-prices');
  }

  function planPick(offer) {
    const pick = document.createElement('button');
    pick.type = 'button';
    pick.className = 'compare-pick';
    pick.dataset.pickPlan = offer.plan.id;
    pick.setAttribute('aria-label', '对比 ' + planName(offer) + '，' + allowanceText(offer));
    return pick;
  }

  function targetBalance(offer, count) {
    const delta = offer.monthlyCredits - count * offer.creditsPerClip;
    return (delta < 0 ? '还差 ' : '达标余 ') + pointsText(Math.abs(delta));
  }

  function appendTierPanel(current, alternatives, panelId, displayUnit, targetCount) {
    const detailRow = rows.insertRow();
    detailRow.id = panelId;
    detailRow.className = 'compare-tier-expansion';
    detailRow.hidden = expandedTierPlatform !== current.plan.platform;
    const cell = detailRow.insertCell();
    cell.colSpan = 6;
    const panel = document.createElement('section');
    panel.className = 'compare-tier-panel';
    const header = document.createElement('header');
    const heading = document.createElement('h3');
    heading.id = panelId + '-title';
    heading.textContent = nameOf(current.plan.platform) + ' · 会员档位';
    const review = document.createElement('button');
    review.type = 'button';
    review.className = 'compare-tier-review';
    review.dataset.tierReview = '';
    header.append(heading, review);
    if (targetCount !== null) {
      const goal = document.createElement('p');
      goal.className = 'compare-tier-goal';
      goal.textContent = '每月 ' + countText(targetCount) + ' 条 × ' + data.clipSeconds + ' 秒 = '
        + minutesText(targetCount) + '，每条 ' + pointsText(current.creditsPerClip)
        + '，共需 ' + pointsText(targetCount * current.creditsPerClip) + '。';
      header.append(goal);
    }
    const list = document.createElement('div');
    list.className = 'compare-tier-options';
    list.setAttribute('role', 'table');
    list.setAttribute('aria-labelledby', heading.id);
    const columns = ['会员档位', '首期实付', '月产能', '每分钟成本', '对比'];
    const labels = document.createElement('div');
    labels.className = 'compare-tier-line compare-tier-labels';
    labels.setAttribute('role', 'row');
    for (const label of columns) {
      const title = document.createElement('span');
      title.setAttribute('role', 'columnheader');
      title.textContent = label;
      labels.append(title);
    }
    list.append(labels);
    for (const offer of alternatives) {
      const active = current.plan.id === offer.plan.id;
      const credits = allowanceText(offer) + ' · ' + data.clipSeconds + ' 秒扣 ' + pointsText(offer.creditsPerClip);
      const line = document.createElement('div');
      line.className = 'compare-tier-line';
      line.classList.toggle('is-current', active);
      line.setAttribute('role', 'row');
      const identity = document.createElement('div');
      identity.className = 'compare-tier-identity';
      identity.setAttribute('role', 'rowheader');
      const show = document.createElement('button');
      show.type = 'button';
      show.className = 'compare-tier-name';
      show.dataset.tierPlan = offer.plan.id;
      show.textContent = offer.plan.tier;
      show.setAttribute('aria-label', '在榜单显示 ' + planName(offer) + '，' + credits);
      show.setAttribute('aria-current', String(active));
      const points = document.createElement('span');
      points.className = 'compare-tier-points';
      points.textContent = credits;
      identity.append(show);
      if (active) {
        const badge = document.createElement('span');
        badge.className = 'compare-tier-current';
        badge.textContent = '当前展示';
        identity.append(badge);
      }
      identity.append(points);
      line.append(identity);
      const values = [upfrontMoney.format(offer.pay), minutesText(offer.capacity), displayUnit(offer)];
      values.forEach((value, index) => {
        const metric = document.createElement('span');
        metric.className = 'compare-tier-metric';
        metric.setAttribute('role', 'cell');
        metric.dataset.label = columns[index + 1];
        metric.textContent = value;
        if (index === 0) {
          const renewal = renewalText(offer.plan, period.value);
          const note = document.createElement('small');
          note.className = 'compare-credit-usage';
          if (renewal) {
            const next = document.createElement('span');
            next.textContent = '续费 ' + renewal;
            note.append(next);
          }
          const date = document.createElement('span');
          date.textContent = offer.plan.quoteDates[period.value].slice(5) + ' 报价';
          date.title = offer.plan.quoteDates[period.value];
          note.append(date);
          metric.append(note);
        }
        if (index === 1) {
          if (periodOnly(offer)) {
            const annual = document.createElement('small');
            annual.className = 'compare-credit-usage';
            annual.textContent = periodOnlyText(offer);
            metric.append(annual);
          } else appendCapacityUsage(metric, offer);
        }
        if (index === 2 && targetCount !== null) {
          const balance = document.createElement('small');
          balance.className = 'compare-credit-usage';
          balance.textContent = targetBalance(offer, targetCount);
          metric.append(balance);
        }
        line.append(metric);
      });
      const actions = document.createElement('div');
      actions.className = 'compare-tier-pick';
      actions.setAttribute('role', 'cell');
      actions.append(planPick(offer));
      line.append(actions);
      list.append(line);
    }
    panel.append(header, list);
    cell.append(panel);
  }

  function setTierPanel(platformName) {
    expandedTierPlatform = platformName;
    for (const toggle of rows.querySelectorAll('[data-tier-toggle]')) {
      const expanded = toggle.dataset.tierToggle === platformName;
      toggle.setAttribute('aria-expanded', String(expanded));
      toggle.closest('tr').classList.toggle('compare-tier-open', expanded);
      document.getElementById(toggle.getAttribute('aria-controls')).hidden = !expanded;
    }
  }

  function syncPicks(){
    pickedBar.hidden = picked.size === 0;
    pickedCount.textContent = picked.size === 1 ? '已选 1 档，再选 1 档即可对比' : '已选 ' + picked.size + ' / ' + pickLimit + ' 档';
    pickedOpen.disabled = picked.size < 2;
    pickedPlans.replaceChildren();
    for (const id of picked) {
      const plan = data.plans[id];
      const label = nameOf(plan.platform) + ' ' + plan.tier;
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.dataset.removePlan = id;
      remove.textContent = label + ' ×';
      const credits = plan.periods[period.value]?.[1] ?? Object.values(plan.periods)[0][1];
      remove.setAttribute('aria-label', '移除 ' + label + '，' + credits.toLocaleString('zh-CN') + ' 分档');
      pickedPlans.append(remove);
    }
    for (const button of rows?.querySelectorAll('[data-pick-plan]') || []) {
      const active = picked.has(Number(button.dataset.pickPlan));
      button.setAttribute('aria-pressed', String(active));
      button.disabled = !active && picked.size >= pickLimit;
    }
    for (const review of rows?.querySelectorAll('[data-tier-review]') || []) {
      review.disabled = picked.size < 2;
      review.textContent = review.disabled ? '选两档后对比' : '对比所选档位';
    }
  }

  function syncSelectionScroll() {
    selectionSwipe.hidden = selectionTable.scrollWidth <= selectionTable.clientWidth + 1;
  }

  function renderSelection(spec, scope, fits, minuteCost, reasonFor, issue, targetCount){
    selectionScope.textContent = scope;
    const ready = picked.size >= 2 && !issue;
    selection.hidden = !ready;
    shareSelection.hidden = !ready;
    syncWorkspaceView(ready);
    selectionTable.replaceChildren();
    if (!ready) return;

    const choices = [...picked].map(id => workspacePlan(data.plans[id], spec));
    const grid = document.createElement('table');
    grid.setAttribute('aria-label', '档位并排对比');
    grid.dataset.choices = choices.length;
    grid.style.setProperty('--comparison-width', (78 + choices.length * 121) + 'px');
    const header = grid.createTHead().insertRow();
    const metricHead = document.createElement('th');
    metricHead.scope = 'col';
    metricHead.textContent = '指标';
    header.append(metricHead);
    for (const {plan, quote, offer} of choices) {
      const cell = document.createElement('th');
      cell.scope = 'col';
      const identity = document.createElement('div');
      identity.className = 'compare-selection-provider';
      const name = document.createElement('a');
      name.href = recordHref(plan);
      name.textContent = nameOf(plan.platform);
      const tier = document.createElement('small');
      tier.textContent = [plan.tier, priceNote(plan, period.value), offer?.sourceLabel].filter(Boolean).join(' · ');
      const status = document.createElement('small');
      if (!quote) status.textContent = '无' + data.periods[period.value][0];
      else if (offer && !fits(offer)) status.textContent = reasonFor(offer);
      identity.append(platformLogo({plan}), name);
      cell.append(identity, tier);
      if (status.textContent) cell.append(status);
      header.append(cell);
    }
    const metrics = [
      ['pay', '首期实付', ({quote}) => quote ? upfrontMoney.format(quote[0]) : '—', ({quote}) => quote?.[0]],
      ['unit', '每分钟成本', ({offer}) => offer ? (fits(offer) ? perClip.format(minuteCost(offer)) : reasonFor(offer)) : '—',
        ({offer}) => offer && fits(offer) ? minuteCost(offer) : null],
      ['clip-cost', data.clipSeconds + ' 秒成本', ({offer}) => offer && fits(offer) ? perClip.format(minuteCost(offer) / minuteScale) : '—'],
      ['credits', '基础积分', ({plan}) => {
        const allowance = allowanceAt(plan, period.value);
        return allowance ? allowanceText(allowance) : '—';
      }],
      ['rate', '每分钟积分', ({reading}) => typeof reading === 'string' ? reading : countText(perMinute(reading.credits ?? reading))],
      ['reading', data.clipSeconds + ' 秒扣分', ({reading}) => typeof reading === 'string' ? '—' : pointsText(reading.credits ?? reading)],
      ['capacity', '月产能', ({offer}) => offer ? minutesText(offer.capacity) + '（' + countText(offer.capacity) + ' 条）' : '—',
        ({offer}) => offer?.capacity],
      ['spent', '做满用分/月', ({offer}) => offer ? pointsText(offer.spent) : '—'],
      ['remaining', '做满余分/月', ({offer}) => offer ? pointsText(offer.remaining) : '—'],
    ];
    if (targetCount !== null) {
      metrics.splice(6, 0, ['target-spent', '目标需分/月', ({offer}) =>
        offer ? pointsText(targetCount * offer.creditsPerClip) : '—']);
    }
    if (period.value !== 'm') {
      metrics.push(['period', '全周期额度与产能', ({plan, offer}) => {
        if (offer) return periodUsageText(offer);
        const allowance = allowanceAt(plan, period.value);
        return allowance ? '基础额度 ' + pointsText(allowance.periodCredits) : '—';
      }]);
    }
    if (choices.some(({plan}) => renewalText(plan, period.value))) {
      metrics.splice(1, 0, ['renewal', '续费原币价', ({plan}) => renewalText(plan, period.value) || '—']);
    }
    metrics.push(['quoted', '报价日期', ({plan}) => plan.quoteDates[period.value] || '—']);
    const body = grid.createTBody();
    for (const [metric, label, format, valueOf] of metrics) {
      const row = body.insertRow();
      row.dataset.metric = metric;
      const heading = document.createElement('th');
      heading.scope = 'row';
      heading.textContent = label;
      row.append(heading);
      const values = valueOf ? choices.map(valueOf).filter(Number.isFinite) : [];
      const min = Math.min(...values);
      const max = Math.max(...values);
      const best = metric === 'capacity' ? max : min;
      for (const choice of choices) {
        const cell = row.insertCell();
        cell.append(pickerNode('span', 'workspace-result-value', format(choice)));
        if (values.length > 1 && min !== max && valueOf(choice) === best) {
          cell.append(pickerNode('small', 'workspace-result-best', metric === 'capacity' ? '最高' : '最低'));
        }
      }
    }
    selectionTable.append(grid);
    renderWorkspaceDifference(choices, fits, minuteCost);
    filterResultMetrics();
  }

  const filterTabs = [...form.querySelectorAll('.filter-tabs [role=tab]')];
  const amountTab = document.getElementById('tab-amount');
  function selectFilterTab(selected) {
    for (const tab of filterTabs) {
      const active = tab === selected;
      tab.tabIndex = active ? 0 : -1;
      tab.setAttribute('aria-selected', String(active));
      document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
    }
  }
  filterTabs.forEach((tab, index) => {
    tab.addEventListener('click', () => selectFilterTab(tab));
    tab.addEventListener('keydown', event => {
      const next = {Home:0, End:filterTabs.length - 1, ArrowLeft:index - 1, ArrowRight:index + 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      const selected = filterTabs[(next + filterTabs.length) % filterTabs.length];
      selectFilterTab(selected);
      selected.focus();
    });
  });
  function render(){
    const byBudget = mode.value === 'budget';
    const byChart = Boolean(chartView?.checked);
    const input = byBudget ? budget : target;
    const amount = input.valueAsNumber;
    const targetTasks = byBudget ? null : tasksForMinutes(amount);
    const generated = byBudget ? null : outputMinutes(targetTasks);
    const cycle = data.periods[period.value];
    const spec = Number(model.value) + Number(resolution.value);
    const specName = form.querySelector('[name=model]:checked + span').textContent
      + (resolution.value === '0' ? ' · 480p' : ' · 720p');
    const targetLabel = minuteDuration(amount) + '/月';
    const scenario = byBudget ? money.format(amount) + ' 预算' :
      targetLabel + ' · ' + countText(targetTasks) + ' 条' + (generated > amount ? '（按 ' + minuteDuration(generated) + ' 计）' : '');
    for (const label of root.querySelectorAll('[data-video-reference]')) label.textContent = referenceText(specName);
    const available = new Set();
    const excluded = [];
    const offers = [];
    clips.disabled = target.disabled = targetPanel.hidden = byBudget;
    if (target.value && target.validity.valid) invalidClips = false;
    if (!byBudget && !invalidClips) {
      const count = target.validity.valid ? String(targetTasks) : '';
      if (clips.value !== count) clips.value = count;
    }
    budget.disabled = budgetPanel.hidden = !byBudget;
    amountTab.textContent = byBudget ? '预算条件' : '用量条件';
    const issue = !byBudget && invalidClips ? '请输入 1 至 10,000 的整数条数。'
      : input.validity.valid ? '' : (byBudget ? '请输入 ¥1 至 ¥1,000,000 的预算，最多保留两位小数。'
      : '请输入 0.01 至 ' + countText(Number(target.max)) + ' 分钟，最多保留两位小数。');
    clips.setAttribute('aria-invalid', String(!byBudget && invalidClips));
    target.setAttribute('aria-invalid', String(!byBudget && !invalidClips && Boolean(issue)));
    budget.setAttribute('aria-invalid', String(byBudget && Boolean(issue)));
    amountError.hidden = !issue;
    amountError.textContent = issue;
    filterScope.textContent = cycle[0] + (issue ? '' : ' · ' + (byBudget ? scenario : targetLabel + ' · ' + countText(targetTasks) + ' 条'));
    targetEstimate.textContent = !issue && !byBudget
      ? '每条 ' + data.clipSeconds + ' 秒，' + countText(targetTasks) + ' 条共 ' + minuteDuration(generated) + (generated > amount ? '（不足一条按整条计）。' : '。')
      : '';
    for (const preset of presets) {
      const activeValue = preset.dataset.budget ? budget.valueAsNumber : target.valueAsNumber;
      preset.setAttribute('aria-pressed', String(Number(preset.dataset.budget || preset.dataset.target) === activeValue));
    }
    calcNote.textContent = (byBudget ? '预算按未取整的实付金额筛选，每分钟成本按整期满产时长计算。' : '目标时长按完整任务向上取整，每分钟成本按实际生成时长计算。')
      + '按单账号、首期报价和基础积分估算，续费与首购价可能不同。' + (cycle[1] > 1 ? '月发额度逐月取整，一次到账按全期取整。' : '')
      + '当前限时权益见活动页。';
    const fits = byBudget ? offer => monthlyViable(offer) && offer.pay <= amount
      : offer => offer.capacity >= targetTasks;
    const minuteCost = byBudget ? fullMinuteCost : offer => costForClips(offer, targetTasks * offer.months);
    const reasonFor = offer => byBudget && offer.pay > amount ? '超预算'
      : periodOnly(offer) ? '月均不足 1 条' : byBudget ? '额度不足' : '未达用量';
    if (workspace) {
      selectionBack.href = stateLink(false, true);
      if (returningToBudget) selectionBack.textContent = '返回按预算选会员';
      const scope = specName + ' · ' + cycle[0] + (issue ? '' : ' · ' + scenario);
      renderSelection(spec, scope, fits, minuteCost, reasonFor, issue, targetTasks);
      renderWorkspacePicker(spec, scope, byBudget, fits, issue);
      syncWorkspaceTray(spec);
      if (!issue) {
        const link = stateLink(true, true);
        if (link.href !== location.href) history.replaceState(null, '', link);
      }
      return;
    }
    const pageTitle = byBudget ? '预算产能榜' : '视频生成成本榜';
    title.textContent = pageTitle;
    document.getElementById('board-guidance').textContent = byBudget
      ? '按整期实付筛选，每月至少能完成 1 条。每分钟成本按整期满产时长折算。'
      : '每条 ' + data.clipSeconds + ' 秒，可按时长或条数筛选。每个平台默认推荐满足用量、首期实付最低的档位。';
    const matchedCount = document.getElementById('matched-count');
    matchedCount.textContent = '';
    document.querySelector('[data-share=table]').disabled = Boolean(issue);
    const promoLink = document.querySelector('.benchmark-intro-links a[href*="promotions"]');
    const promoUrl = new URL('promotions.html', location.href);
    if (resolution.value === '1') promoUrl.searchParams.set('res', '720p');
    promoUrl.hash = 'promotion-ranking';
    promoLink.href = promoUrl.href;
    if (table.dataset.mode !== mode.value) sort = null;
    table.dataset.mode = mode.value;
    const sortKey = sort?.key ?? (byBudget ? 'capacity' : 'pay');
    const descending = sort?.descending ?? byBudget;
    sortLabel.textContent = '按' + sortLabels[sortKey];
    for (const button of orderChoices) {
      button.setAttribute('aria-pressed', String(button.dataset.order === sortKey &&
        (button.dataset.direction === 'desc') === descending));
    }
    for (const button of sortButtons) {
      const th = button.closest('th');
      if (button.dataset.sort === sortKey) th.setAttribute('aria-sort', descending ? 'descending' : 'ascending');
      else th.removeAttribute('aria-sort');
    }
    rows.textContent = '';
    coverage.textContent = '';
    order.textContent = '';
    table.hidden = true;
    showAll.hidden = true;
    answerLink.hidden = true;
    clearCharts();
    for (const [name, cells] of Object.entries(data.readings)) {
      if (!matchesPlatform(name)) continue;
      const reading = cells[spec];
      if (typeof reading === 'string') {
        const detail = data.priceExamples?.[name] ? '当前规格扣分待核实，另有 720p 活动参考' : reading;
        excluded.push(nameOf(name) + '（' + detail + '）');
        continue;
      }
      available.add(name);
    }
    for (const plan of data.plans) {
      if (!available.has(plan.platform)) continue;
      const offer = offerAt(plan, spec, period.value);
      if (offer) offers.push(offer);
    }
    const providers = new Set(offers.map(offer => offer.plan.platform));
    for (const name of available.keys()) {
      if (!providers.has(name)) {
        const reading = data.readings[name][spec];
        const restriction = [reading.tier, data.periods[reading.period]?.[0]].filter(Boolean).join(' ');
        const detail = restriction ? specName + ' 仅有 ' + restriction + ' 估算' : '无' + cycle[0];
        excluded.push(nameOf(name) + '（' + detail + '）');
      }
    }
    const rankBy = byBudget ? (a,b) => b.capacity - a.capacity || a.pay - b.pay
      : (a,b) => a.pay - b.pay || b.capacity - a.capacity;
    if (issue) {
      drawOverview(offers, new Map(), rankBy, byBudget, {spec, specName, cycle, amount, targetTasks, issue});
      result.textContent = issue;
      syncPicks();
      pickedOpen.disabled = true;
      return;
    }
    const matched = offers.filter(fits).sort(rankBy);
    const best = matched[0];
    const highestCapacity = Math.max(0, ...offers.map(offer => offer.capacity));
    result.textContent = '';
    if (best) {
      const lead = document.createElement('div');
      lead.className = 'compare-answer';
      const label = document.createElement('span');
      label.textContent = byBudget ? '预算内最多可做' : '达标首期最低';
      const answer = document.createElement('strong');
      answer.textContent = byBudget ? minutesText(best.capacity) + '/月' : upfrontMoney.format(best.pay);
      lead.append(label, answer);
      const context = document.createElement('div');
      context.className = 'compare-answer-context';
      const scope = document.createElement('b');
      scope.className = 'compare-answer-scope';
      scope.textContent = scenario + ' · ' + cycle[0];
      const caption = document.createElement('small');
      caption.textContent = nameOf(best.plan.platform) + ' ' + best.plan.tier
        + (byBudget ? ' · 实付 ' + upfrontMoney.format(best.pay) : '')
        + (best.priceNote ? ' · ' + best.priceNote : '')
        + (best.sourceLabel ? ' · ' + best.sourceLabel : '');
      const usage = document.createElement('small');
      usage.className = 'compare-answer-credits';
      usage.textContent = perClip.format(minuteCost(best)) + '/分钟 · ' + minuteCreditsText(best.creditsPerClip) + ' · '
        + (byBudget ? '做满用 ' + pointsText(best.spent) : countText(targetTasks) + ' 条需 ' + pointsText(targetTasks * best.creditsPerClip))
        + '/月';
      context.append(scope, caption, usage);
      result.append(lead, context);
      answerLink.href = recordHref(best.plan);
      answerLink.hidden = false;
    } else if (search.value.trim() && !available.size && !excluded.length) {
      result.textContent = '没有匹配的平台。';
      suggest('清除搜索', () => { search.value = ''; });
    } else {
      const paidPlans = offers.filter(monthlyViable);
      if (paidPlans.length && byBudget) {
        const entryPrice = Math.min(...paidPlans.map(offer => offer.pay));
        result.textContent = '当前预算内暂无可出片的档位。';
        suggest('用最低预算 ' + money.format(entryPrice) + ' 重算', () => { budget.value = entryPrice; });
      } else if (highestCapacity && !byBudget) {
        result.textContent = '当前规格的单账号产能低于你输入的用量。';
        suggest('按最高产能 ' + minutesText(highestCapacity) + '/月重算', () => { target.value = outputMinutes(highestCapacity); });
      } else {
        result.textContent = '这个组合暂无可计算的方案。';
        if (spec === 5) {
          suggest('切到 480p', () => { resolution.value = '0'; });
        }
      }
    }
    const platformLeaders = new Map();
    for (const offer of matched) {
      if (!platformLeaders.has(offer.plan.platform)) platformLeaders.set(offer.plan.platform, offer);
    }
    const platformOffers = new Map();
    for (const offer of offers) {
      const alternatives = platformOffers.get(offer.plan.platform) || [];
      alternatives.push(offer);
      platformOffers.set(offer.plan.platform, alternatives);
    }
    const valueOf = sortKey === 'unit' ? minuteCost
      : sortKey === 'rate' ? offer => perMinute(offer.creditsPerClip)
      : offer => offer[sortKey];
    const direction = descending ? -1 : 1;
    const tableCompare = sort
      ? (a, b) => (valueOf(a) - valueOf(b)) * direction || rankBy(a, b)
      : rankBy;
    const sortedMatched = sort ? matched.slice().sort(tableCompare) : matched;
    // 排序只调整展示顺序，不改变同一平台满足用量的最低价选择。
    const shortList = [...platformLeaders.values()].map(leader =>
      platformOffers.get(leader.plan.platform).find(offer => offer.plan.id === rowPlans.get(leader.plan.platform)) || leader);
    const ranked = includeAll ? sortedMatched : shortList.filter(fits).sort(tableCompare);
    showAll.hidden = byChart || offers.length === platformLeaders.size;
    showAll.setAttribute('aria-expanded', String(includeAll));
    showAll.textContent = includeAll ? '收起完整档位' : '查看全部 ' + offers.length + ' 个档位';
    const displayed = [...ranked, ...(includeAll ? offers : shortList).filter(offer => !fits(offer)).sort(rankBy)];
    const payMax = Math.max(1, ...displayed.map(offer => offer.pay));
    const volumeMax = Math.max(1, ...displayed.map(offer => offer.capacity));
    const unitMax = Math.max(1, ...ranked.map(minuteCost));
    matchedCount.textContent = platformLeaders.size + ' 家平台 · ' + matched.length + ' 档' + (byBudget ? '在预算内' : '达标');
    order.textContent = displayed.length ? sortLabels[sortKey] + (descending ? '从高到低' : '从低到高') : '';
    displayed.forEach((offer, index) => {
      const tr = rows.insertRow();
      tr.classList.toggle('compare-ineligible', index >= ranked.length);
      tr.dataset.chartPlan = offer.plan.id;
      tr.tabIndex = -1;
      const title = tr.insertCell();
      const identity = document.createElement('div');
      identity.className = 'compare-row-identity';
      const provider = document.createElement('div');
      provider.className = 'compare-provider';
      const rank = document.createElement('span');
      rank.className = 'compare-rank';
      rank.textContent = index < ranked.length ? String(index + 1).padStart(2, '0') : '—';
      const name = document.createElement('a');
      name.className = 'compare-result-name';
      name.href = recordHref(offer.plan);
      name.textContent = nameOf(offer.plan.platform);
      name.setAttribute('aria-label', '查看 ' + name.textContent + ' 的会员价格');
      const detail = document.createElement('small');
      const alternatives = platformOffers.get(offer.plan.platform);
      const related = includeAll || byChart ? [offer] : alternatives;
      const hasChoices = related.length > 1;
      const tier = document.createElement(hasChoices ? 'button' : 'span');
      const panelId = 'compare-tier-' + offer.plan.id;
      tier.textContent = offer.plan.tier;
      if (hasChoices) {
        const expanded = expandedTierPlatform === offer.plan.platform;
        tier.type = 'button';
        tier.className = 'compare-tier-toggle';
        tier.dataset.tierToggle = offer.plan.platform;
        tier.setAttribute('aria-label', name.textContent + ' ' + offer.plan.tier + '，' + alternatives.length + ' 个档位');
        tier.setAttribute('aria-expanded', String(expanded));
        tier.setAttribute('aria-controls', panelId);
        tr.classList.toggle('compare-tier-open', expanded);
        const count = document.createElement('span');
        count.className = 'compare-tier-count';
        count.textContent = '· ' + alternatives.length + ' 个档位';
        tier.append(count);
      }
      detail.append(tier);
      if (!hasChoices) {
        const breakdown = document.createElement('details');
        breakdown.className = 'compare-task-detail';
        const summary = document.createElement('summary');
        summary.textContent = '积分明细';
        const value = document.createElement('small');
        value.textContent = allowanceText(offer) + ' · ' + data.clipSeconds + ' 秒扣 '
          + pointsText(offer.creditsPerClip)
          + (byBudget ? '' : ' · 目标 ' + countText(targetTasks) + ' 条需 ' + pointsText(targetTasks * offer.creditsPerClip)
            + ' · ' + targetBalance(offer, targetTasks)) + ' · 满产用 ' + pointsText(offer.spent) + ' · 余 ' + pointsText(offer.remaining);
        const renewal = renewalText(offer.plan, period.value);
        value.textContent += ' · ' + offer.plan.quoteDates[period.value] + ' 报价' + (renewal ? ' · 续费 ' + renewal : '');
        breakdown.append(summary, value);
        detail.append(breakdown);
      }
      provider.append(name);
      if (offer.priceNote) {
        const note = document.createElement('span');
        note.className = 'compare-archive-detail';
        note.textContent = offer.priceNote;
        note.title = offer.plan.quoteDates[period.value] + ' 的历史报价，当前结算价格待复核';
        provider.append(note);
      }
      if (offer.sourceDate) {
        const archive = document.createElement('span');
        archive.className = 'compare-archive-detail';
        archive.textContent = offer.sourceLabel;
        archive.title = [offer.sourceLabel, offer.sourceDate, offer.sourceDetail].filter(Boolean).join(' · ');
        archive.setAttribute('aria-label', archive.title);
        provider.append(archive);
      }
      provider.append(detail);
      const brand = document.createElement('span');
      brand.className = 'compare-brand-wrap';
      brand.append(platformLogo(offer));
      identity.append(rank, brand, provider);
      title.append(identity);
      const matchedOffer = index < ranked.length;
      const unit = matchedOffer ? minuteCost(offer) : null;
      addMetric(tr, 'pay', '首期实付', upfrontMoney.format(offer.pay), offer.pay, payMax, true);
      addMetric(tr, 'capacity', '月产能', minutesText(offer.capacity), offer.capacity, volumeMax, false);
      const rateCell = tr.insertCell();
      rateCell.className = 'compare-rate-cell';
      const membershipTotal = document.createElement('small');
      membershipTotal.className = 'compare-membership-total';
      membershipTotal.textContent = offer.periodLabel + '共 ' + pointsText(offer.periodCredits);
      rateCell.append(compactMetricLabel('积分/分钟'), countText(perMinute(offer.creditsPerClip)), membershipTotal);
      addMetric(tr, 'unit', '每分钟成本', matchedOffer ? perClip.format(unit) : reasonFor(offer),
        unit, unitMax, false);
      const pickCell = tr.insertCell();
      pickCell.className = 'compare-pick-column';
      pickCell.append(planPick(offer));
      if (hasChoices) {
        appendTierPanel(offer, related, panelId, option => fits(option) ? perClip.format(minuteCost(option)) : reasonFor(option), targetTasks);
      }
    });
    table.hidden = byChart || !displayed.length;
    syncPicks();
    const short = [...providers].filter(name => !matched.some(offer => offer.plan.platform === name));
    const notes = [];
    if (short.length) notes.push(short.map(nameOf).join('、') + (byBudget ? ' 在当前预算内暂无每月可出片档位' : ' 的单账号档位未达用量'));
    for (const offer of offers.filter(periodOnly)) {
      if (!byBudget || offer.pay <= amount) notes.push(planName(offer) + ' ' + periodOnlyText(offer));
    }
    if (excluded.length) notes.push('当前未计入：' + excluded.join('、'));
    coverage.textContent = notes.join('。') + (notes.length ? '。' : '');
    drawOverview(offers, platformLeaders, rankBy, byBudget, {spec, specName, cycle, amount, targetTasks});
    renderCharts(offers, ranked, byBudget, targetTasks);
  }
  form.addEventListener('submit', event => event.preventDefault());
  form.addEventListener('change', event => {
    if (['mode', 'model', 'resolution', 'period'].includes(event.target.name)) {
      rowPlans.clear();
      expandedTierPlatform = '';
    }
    render();
  });
  root.querySelector('[data-start-budget]')?.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    mode.value = 'budget';
    rowPlans.clear();
    selectFilterTab(amountTab);
    render();
    document.getElementById('benchmark-board').scrollIntoView({behavior:'instant'});
    document.getElementById('compare-options').open = true;
    budget.focus({preventScroll:true});
  });
  sortMenu?.addEventListener('click', event => {
    const option = event.target.closest('[data-order]');
    if (!option) return;
    sort = {key:option.dataset.order, descending:option.dataset.direction === 'desc'};
    sortMenu.open = false;
    render();
    sortMenu.querySelector('summary').focus({preventScroll:true});
  });
  table?.addEventListener('click', event => {
    const button = event.target.closest('[data-sort]');
    if (!button) return;
    const key = button.dataset.sort;
    const current = button.closest('th').getAttribute('aria-sort');
    sort = {key, descending: current ? current === 'ascending' : key === 'capacity'};
    render();
  });
  root.addEventListener('click', event => {
    const button = event.target.closest('[data-share]');
    if (button) copyLink(button);
  });
  rows?.addEventListener('click', event => {
    const toggle = event.target.closest('[data-tier-toggle]');
    if (toggle) {
      const platformName = toggle.dataset.tierToggle;
      setTierPanel(platformName === expandedTierPlatform ? '' : platformName);
      return;
    }
    const displayTier = event.target.closest('[data-tier-plan]');
    if (displayTier) {
      if (displayTier.getAttribute('aria-current') === 'true') return;
      const plan = data.plans[Number(displayTier.dataset.tierPlan)];
      rowPlans.set(plan.platform, plan.id);
      render();
      const renewed = rows.querySelector('[data-tier-plan="' + plan.id + '"]');
      renewed?.focus();
      return;
    }
    if (event.target.closest('[data-tier-review]')) {
      pickedOpen.click();
      return;
    }
    const button = event.target.closest('[data-pick-plan]');
    if (!button) return;
    const id = Number(button.dataset.pickPlan);
    if (picked.has(id)) picked.delete(id);
    else if (picked.size < pickLimit) picked.add(id);
    syncPicks();
  });
  rows?.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    const toggle = rows.querySelector('[data-tier-toggle][aria-expanded="true"]');
    if (!toggle) return;
    const panel = document.getElementById(toggle.getAttribute('aria-controls'));
    if (!toggle.contains(event.target) && !panel.contains(event.target)) return;
    setTierPanel('');
    toggle.focus({preventScroll:true});
  });
  pickedOpen.addEventListener('click', () => {
    if (picked.size < 2) return;
    if (workspace) showWorkspaceResult();
    else location.assign(stateLink(true, true));
  });
  pickedClear.addEventListener('click', () => {
    picked.clear();
    render();
    (workspace ? pickerSearch : result).focus();
  });
  pickedPlans.addEventListener('click', event => {
    const button = event.target.closest('[data-remove-plan]');
    if (!button) return;
    picked.delete(Number(button.dataset.removePlan));
    render();
    if (workspace) (pickedPlans.querySelector('button') || pickerSearch).focus();
    else (pickedBar.hidden ? result : pickedClear).focus({preventScroll:true});
  });
  if (workspace) {
    bindWorkspacePicker();
    new ResizeObserver(syncSelectionScroll).observe(selectionTable);
  }
  showAll?.addEventListener('click', () => {
    includeAll = !includeAll;
    expandedTierPlatform = '';
    render();
  });
  clips.addEventListener('input', () => {
    invalidClips = !clips.validity.valid;
    target.value = invalidClips ? '' : String(outputMinutes(clips.valueAsNumber));
    rowPlans.clear();
    render();
  });
  [target, budget, search].filter(Boolean).forEach(input => input.addEventListener('input', () => {
    if (input === target) invalidClips = false;
    if (input !== search) rowPlans.clear();
    render();
  }));
  form.addEventListener('click', event => {
    const preset = event.target.closest('[data-target], [data-budget]');
    if (!preset) return;
    if (preset.dataset.budget) budget.value = preset.dataset.budget;
    else target.value = preset.dataset.target;
    rowPlans.clear();
    render();
  });
  document.getElementById('compare-reset').addEventListener('click', () => {
    form.reset();
    mode.value = defaultMode;
    includeAll = false;
    sort = null;
    rowPlans.clear();
    expandedTierPlatform = '';
    render();
  });
  render();
})();
"""


DISCLOSURE_JS = r"""
(function(){
  const recordPanels = document.getElementById('record-panels');
  const recordLinks = document.querySelectorAll('#record-sections a');
  const sections = recordPanels ? [...recordPanels.children] : [];
  const query = new URLSearchParams(location.search);
  if (recordPanels && (location.hash === '#compare-results'
      || (!location.hash && ['mode', 'minutes', 'amount', 'model', 'plan', 'sort', 'period', 'q', 'platform', 'all', 'tier', 'res'].some(key => query.has(key))))) {
    location.replace('index.html' + location.search + location.hash);
    return;
  }
  function activateRecord(panel){
    if (!panel) return;
    recordPanels.dataset.ready = 'true';
    for (const section of sections) section.hidden = section !== panel;
    panel.open = true;
    for (const link of recordLinks) {
      if (link.hash === '#' + panel.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }
  for (const link of recordLinks) {
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      history.replaceState(null, '', link.hash);
      activateRecord(document.getElementById(link.hash.slice(1)));
    });
  }
  for (const filters of document.querySelectorAll('details.compare-options, details.rank-filters')) {
    const trigger = filters.querySelector('summary');
    const panel = filters.querySelector('.filter-popover');
    const nav = document.querySelector('.nav');
    function alignFilterPanel() {
      if (!filters.open) return;
      const frame = panel.offsetParent;
      if (!frame) return;
      const anchor = trigger.getBoundingClientRect();
      const bounds = frame.getBoundingClientRect();
      const right = anchor.right - bounds.left;
      const width = panel.offsetWidth;
      const left = Math.max(0, Math.min(right - width, frame.clientWidth - width));
      const gap = 8;
      const below = window.innerHeight - anchor.bottom - 2 * gap;
      const above = anchor.top - Math.max(0, nav?.getBoundingClientRect().bottom ?? 0) - 2 * gap;
      const opensAbove = below < Math.min(panel.scrollHeight, 440) && above > below;
      panel.style.left = left + 'px';
      panel.style.top = opensAbove ? 'auto' : (anchor.bottom - bounds.top + gap) + 'px';
      panel.style.bottom = opensAbove ? (bounds.bottom - anchor.top + gap) + 'px' : 'auto';
      panel.style.setProperty('--filter-space', Math.max(160, opensAbove ? above : below) + 'px');
    }
    function closeFilterPanel() {
      filters.open = false;
      trigger.focus({preventScroll: true});
    }
    filters.addEventListener('toggle', alignFilterPanel);
    window.addEventListener('resize', alignFilterPanel);
    window.addEventListener('scroll', alignFilterPanel, {passive: true});
    new ResizeObserver(alignFilterPanel).observe(trigger);
    panel.querySelector('.filter-popover-close').addEventListener('click', closeFilterPanel);
    let insidePointer = false;
    filters.addEventListener('pointerdown', () => { insidePointer = true; });
    document.addEventListener('pointerup', () => { insidePointer = false; }, true);
    document.addEventListener('pointercancel', () => { insidePointer = false; }, true);
    document.addEventListener('pointerdown', event => {
      if (filters.open && !filters.contains(event.target)) filters.open = false;
    });
    filters.addEventListener('focusout', event => {
      if (insidePointer) return;
      if (filters.open && event.relatedTarget && !filters.contains(event.relatedTarget)) filters.open = false;
    });
    filters.addEventListener('keydown', event => {
      if (event.key === 'Escape' && filters.open) {
        event.preventDefault();
        closeFilterPanel();
      }
    });
  }
  const prices = document.getElementById('membership-platform');
  const priceRows = [...document.querySelectorAll('[data-membership]')];
  function filterPrices(){
    for (const row of priceRows) row.hidden = Boolean(prices.value && row.dataset.membership !== prices.value);
  }
  if (prices) prices.addEventListener('change', filterPrices);

  const canvas = document.getElementById('canvas-comparison');
  if (canvas) {
    const model = document.getElementById('canvas-model');
    const measure = document.getElementById('canvas-measure');
    const periodField = document.getElementById('canvas-period-field');
    const period = document.getElementById('canvas-period');
    function filterCanvas(){
      canvas.dataset.filtered = 'true';
      periodField.hidden = measure.value === 'credits';
      for (const column of canvas.querySelectorAll('[data-canvas-column]')) {
        column.hidden = column.dataset.canvasColumn !== model.value;
      }
      for (const view of canvas.querySelectorAll('[data-canvas-view]')) {
        view.hidden = view.dataset.canvasView !== measure.value;
      }
      for (const row of canvas.querySelectorAll('[data-canvas-period]')) {
        row.hidden = row.dataset.canvasPeriod !== period.value;
      }
    }
    [model,measure,period].forEach(control => control.addEventListener('change', filterCanvas));
    canvas.querySelector('.canvas-controls').hidden = false;
    filterCanvas();
  }

  function reveal(id){
    const target = document.getElementById(id);
    if (!target) return;
    activateRecord(sections.find(section => section.contains(target)));
    if (prices && target.dataset.membership) {
      prices.value = target.dataset.membership;
      filterPrices();
      prices.dispatchEvent(new Event('record-choice-sync'));
    }
    for (let node = target; node; node = node.parentElement) {
      if (node.tagName === 'DETAILS') node.open = true;
    }
    return prices && target.dataset.membership ? prices.closest('details') : target;
  }
  function openHash(){
    if (!location.hash) return;
    const target = reveal(location.hash.slice(1));
    if (target) requestAnimationFrame(() => target.scrollIntoView());
  }
  document.addEventListener('click', function(event){
    if (event.defaultPrevented) return;
    const link = event.target.closest('a[href^="#"]');
    if (link && link.hash.length > 1 && link.hash === location.hash) {
      event.preventDefault();
      openHash();
    }
  });
  window.addEventListener('hashchange', openHash);
  activateRecord(sections[0]);
  openHash();
})();
"""
