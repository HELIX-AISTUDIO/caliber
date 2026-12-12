# -*- coding: utf-8 -*-
"""独立数据自检：从原始数据【重新推导】全部指标，再与渲染产物逐项对拍。

原则：不复用 build_site.py 的任何计算函数 —— 用另一套写法重算，
      两边一致才算过。计算错一处，整张排名都会变。
"""
import io
import json
import re
import os
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from html import unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # site/
DAT = os.path.join(ROOT, "data")

C = json.load(io.open(os.path.join(DAT, "cost-seedance25.json"), encoding="utf-8"))
P = json.load(io.open(os.path.join(DAT, "platforms.json"), encoding="utf-8"))
ACTIVITIES = json.load(io.open(os.path.join(DAT, "promotions.json"), encoding="utf-8"))
EVENTS_DATA = json.load(io.open(os.path.join(DAT, "events.json"), encoding="utf-8"))
EVENT_SOURCES = json.load(io.open(os.path.join(DAT, "event-sources.json"), encoding="utf-8"))

readings = C["canvasTests"]["rows"]
columns = C["canvasTests"]["columns"]
base_column = columns.index("标准版 480p")
archive_column = columns.index("标准版 720p")
CPV = {}
for platform, cells in readings.items():
    reading = cells[base_column]
    if not isinstance(reading, str):
        CPV[platform] = reading["credits"] if isinstance(reading, dict) else reading
RATE = C["fx"]["rate"]
SEC = C["spec"]["secondsPerClip"]
MONTHS = {"y": 12, "q": 3, "m": 1}
PAYF = {"y": "price", "q": "q", "m": "m"}

fails, warns = [], []


def chk(cond, msg, extra=""):
    if not cond:
        fails.append(msg + ("　" + str(extra) if extra else ""))


# ══ ① 基础常量体检 ══
print("═══ ① 基础常量 ═══")
print("  汇率 1 USD = %.4f CNY（来自 %s）" % (RATE, C["fx"].get("note", "?")))
print("  标准版 480p ｜ 单条时长 %d 秒 ｜ 单条积分消耗：" % SEC)
for k in sorted(CPV):
    print("     %-12s %d" % (k, CPV[k]))
chk(0 < RATE < 20, "汇率超出合理区间", RATE)
chk(SEC == 30, "单条时长不是 30 秒", SEC)
chk(set(readings) == set(P), "画布对比未覆盖全部平台")
for plat, cells in readings.items():
    chk(len(cells) == 6, f"{plat} 画布对比规格数量不为 6")
    base = cells[archive_column]
    if isinstance(base, dict):
        if "sourceDate" in base:
            review = C["platformReview"][plat]
            chk(review.get("creditPending") and base["sourceDate"] == review["creditDate"] < C["canvasTests"]["date"],
                f"{plat} 留档扣分日期或待复测状态错误")
        base = base["credits"]
    archived = C["creditsPerVideo"].get(plat)
    tier_limited = isinstance(cells[archive_column], dict) and "tier" in cells[archive_column]
    chk(archived == (None if isinstance(base, str) or tier_limited else base), f"{plat} 标准 720p 通用读数不一致")
for k, v in CPV.items():
    chk(0 < v < 100000, "%s 单条积分异常" % k, v)

# ══ ② 逐选项重算 ══
print("\n═══ ② 逐选项独立重算 ═══")
# 独立实现：本币每积分 → 单条成本；产能；元/秒
recs = []
n_options = 0
for plan in C["plans"]:
    plat = plan["platform"]
    if plat not in CPV:
        continue
    cur = P[plat]["currency"]
    fx = RATE if cur == "USD" else 1.0
    chk(cur in ("CNY", "USD"), "%s 币种异常" % plat, cur)
    basis = readings[plat][base_column]
    limits = basis if isinstance(basis, dict) else {}
    if limits.get("tier", plan["tier"]) != plan["tier"]:
        continue
    for c in plan["credits"]:
        if c.get("modelUnsupported"):
            continue
        n_options += 1
        m_credit = c["credits"]                      # 年付口径的月积分
        mcr = c.get("mCr", m_credit)
        qcr = c.get("qCr", m_credit)
        chk(0 < m_credit, "%s %s 月积分非正" % (plat, plan["tier"]))
        if "mCr" in c and c["mCr"] != m_credit:
            warns.append("%s %s：月付积分(%d) 与年付月积分(%d) 不同 —— 已按各自口径计算"
                         % (plat, plan["tier"], c["mCr"], m_credit))
        for key in "yqm":
            raw = c.get(PAYF[key])
            if raw is None or limits.get("period", key) != key:
                continue
            credit = {"y": m_credit, "q": qcr, "m": mcr}[key]
            mo = MONTHS[key]
            price_fen = (Decimal(str(raw)) * Decimal(str(fx)) * 100).to_integral_value(rounding=ROUND_HALF_UP)
            pay_cny = int(price_fen) / 100            # USD × RATE，再按人民币分入账
            # 此处由独立的分批发放模型计算，不能跨月凑整条。
            batches = [credit * mo] if key in P[plat].get("upfrontCreditPeriods", []) else [credit] * mo
            cap_period = sum(divmod(batch, CPV[plat])[0] for batch in batches)
            cap_month = cap_period // mo
            per_clip = pay_cny / cap_period
            recs.append({
                "plat": plat, "tier": plan["tier"], "label": c.get("label") or f"{m_credit:,} 分",
                "key": key, "credits": credit, "months": mo, "raw": raw,
                "pay": pay_cny, "per": per_clip, "cap": cap_month,
                "capp": cap_period, "persec": per_clip / SEC,
            })

print("  共重算 %d 条（%d 档 × 可用周期）" % (len(recs), n_options))
chk(len(recs) >= n_options, "记录数少于积分档位数", len(recs))

# 合理性边界
for r in recs:
    chk(0 < r["per"] < 1000, "%s %s %s 单条成本越界" % (r["plat"], r["tier"], r["key"]), r["per"])
    chk(0 < r["cap"] <= 200, "%s %s 月产能越界" % (r["plat"], r["tier"]), r["cap"])
    chk(abs(r["persec"] - r["per"] / 30) < 1e-9, "%s 元/秒 与单条成本不自洽" % r["plat"])

# ══ ③ 关键极值 ══
print("\n═══ ③ 各周期极值（独立重算）═══")
best = {}
for key, nm in (("m", "月付"), ("q", "季付"), ("y", "年付")):
    sub = sorted([r for r in recs if r["key"] == key], key=lambda r: r["per"])
    best[key] = sub[0]
    print("  %s：%s %s%s → ¥%.2f/条 ｜ ¥%s 换 %.0f 条（共 %d 档）" % (
        nm, sub[0]["plat"], sub[0]["tier"],
        (" · " + sub[0]["label"]) if sub[0]["label"] else "",
        sub[0]["per"], format(round(sub[0]["pay"]), ","), sub[0]["capp"], len(sub)))
    print("        最差：%s %s → ¥%.2f（极差 %.2f×）" % (
        sub[-1]["plat"], sub[-1]["tier"], sub[-1]["per"], sub[-1]["per"] / sub[0]["per"]))

# ══ ④ 与渲染产物对拍 ══
print("\n═══ ④ 与渲染产物对拍（cost.html / cycles.html）═══")


def read_html(fn):
    p = os.path.join(ROOT, fn)
    return io.open(p, encoding="utf-8").read()


cost_h = read_html("cost.html")
cyc_h = read_html("cycles.html")
chk('<input type="radio" name="res" value="0" checked><span>480p</span>' in cost_h, "会员报价未默认 480p")
chk("标准版 480p · 进阶对比" in cost_h and "Seedance 2.5 · 480p · 16:9" in cyc_h,
    "进阶对比或详细排名未标明 480p 基准")

quotes_expected = {}
quote_notes = {}
for plan in C["plans"]:
    plat, tier = plan["platform"], plan["tier"]
    rate = Decimal(str(RATE)) if P[plat]["currency"] == "USD" else Decimal(1)
    for option in plan["credits"]:
        if option.get("modelUnsupported"):
            continue
        monthly = option["credits"]
        periods = {}
        for key, price_key in PAYF.items():
            raw = option.get(price_key)
            if raw is not None:
                pay = (Decimal(str(raw)) * rate).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
                periods[key] = [float(pay), option.get(key + "Cr", monthly)]
        plan_id = f"{plat}/{tier}/{monthly}"
        quotes_expected[plan_id] = periods
        dates = {k: option.get("priceDates", {}).get(k, C["platformReview"][plat]["priceDate"]) for k in periods}
        renewals = {k: option[f] for k, f in (("m", "mRenewal"), ("q", "qRenewal"), ("y", "renewal"))
                    if k in periods and option.get(f) is not None}
        quote_notes[plan_id] = (dates, renewals, P[plat]["currency"])

prices_expected = []
credits_expected = []
minute_prices_expected = []
minute_credits_expected = []
for plat, cells in readings.items():
    observed = [cell["credits"] if isinstance(cell, dict) else cell
                for cell in cells if not isinstance(cell, str)]
    credits_expected.extend(str(n) for n in observed)
    minute_credits_expected.extend(f"{n * (60 / SEC):g}" for n in observed)
    for key in "mqy":
        for cell in cells:
            if isinstance(cell, str):
                continue
            info = cell if isinstance(cell, dict) else {"credits": cell}
            if key != info.get("period", key):
                continue
            offers = [periods[key] for plan, periods in quotes_expected.items()
                      if plan.split("/")[0] == plat and key in periods
                      and plan.split("/")[1] == info.get("tier", plan.split("/")[1])]
            if offers:
                clip = min(Decimal(str(pay)) * info["credits"] / (credits * MONTHS[key]) for pay, credits in offers)
                prices_expected.append(str(clip.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)))
                minute_prices_expected.append(str((clip * 60 / SEC).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)))
chk(re.findall(r'data-canvas-credit="(\d+)"', cost_h) == credits_expected, "画布积分与数据不一致")
chk(re.findall(r'data-canvas-cost="([\d.]+)"', cost_h) == prices_expected, "分规格单条成本与重算不一致")
chk(re.findall(r'data-canvas-minute-credit="([\d.]+)"', cost_h) == minute_credits_expected, "分钟积分与原始扣分换算不一致")
chk(re.findall(r'data-canvas-minute-cost="([\d.]+)"', cost_h) == minute_prices_expected, "分钟成本与独立重算不一致")
print(f"  ✓ 核对 {len(minute_credits_expected)} 格分钟积分与 {len(minute_prices_expected)} 格分钟成本")
chk(len(re.findall(r'data-membership=', cost_h)) == sum(len(p["credits"]) for p in C["plans"]),
    "会员价格表档位缺失")

for filename in ("index.html", "compare.html", "cost.html"):
    source = read_html(filename)
    res_name = "res" if filename == "cost.html" else "resolution"
    chk(f'<input type="radio" name="{res_name}" value="0" checked><span>480p</span>' in source,
        f"{filename} 未默认 480p")
    data_match = re.search(r"^  const data = (\{[^\n]+\});$", source, re.M)
    chk(data_match is not None, f"{filename} 缺少对比数据")
    if data_match:
        data = json.loads(data_match[1])
        quotes_actual = {p["key"]: p["periods"] for p in data["plans"]}
        chk(len(quotes_actual) == len(data["plans"]), f"{filename} 存在重复档位 ID")
        chk(quotes_actual == quotes_expected, f"{filename} 报价或周期积分不一致")
        chk({p["key"]: (p["quoteDates"], p["renewals"], p["currency"]) for p in data["plans"]} == quote_notes,
            f"{filename} 报价日期、续费价或币种不一致")
        chk(data["readings"] == readings, f"{filename} 画布状态或扣分不一致")
        chk(data["clipSeconds"] == SEC, f"{filename} 分钟换算所用的原始任务时长不一致")
        expected_upfront = {name: p["upfrontCreditPeriods"] for name, p in P.items() if "upfrontCreditPeriods" in p}
        chk(data["upfrontPeriods"] == expected_upfront, f"{filename} 一次到账周期不一致")
print(f"  核对成本榜、方案对比和会员报价的 {len(quotes_expected)} 个档位及各周期积分")

promo_h = read_html("promotions.html")
bonus_expected = []
for snapshot in ACTIVITIES["novemberArchive"]["benefits"]:
    if "bonusCredits" in snapshot:
        rate = Decimal(snapshot["creditsPerClip"])
        unit = Decimal(snapshot["price"]) / (
            snapshot["monthlyCredits"] * MONTHS[snapshot["period"]] + snapshot["bonusCredits"]
        )
        bonus_expected.append(f"{unit * rate:.2f}")
bonus_displayed = re.findall(r'data-bonus-cost="([\d.]+)"', promo_h)
chk(bonus_displayed == bonus_expected, "归档赠送成本与重算结果不一致")
chk('data-bonus-cost=' not in cost_h, "会员报价页含归档活动计算")
campaign_deadlines = {c["id"]: c.get("endsAt", "") for c in ACTIVITIES["campaigns"]}
rendered_deadlines = dict(re.findall(r'id="([a-z0-9-]+)"\s+data-campaign data-ends-at="([^"]*)"', promo_h))
chk(rendered_deadlines == campaign_deadlines, "活动的截止时间与页面不一致")
annual_quotes = [str(quote["annual"]) for c in ACTIVITIES["campaigns"] for quote in c.get("quotes", [])]
chk(re.findall(r'data-annual-price="(\d+)"', promo_h) == annual_quotes, "活动年付实付与来源数据不一致")
chk(all('data-campaign' not in read_html(page) for page in ("index.html", "cost.html", "compare.html", "cycles.html")),
    "基础榜单或报价页渲染了限时活动记录")
print(f"  ✓ 核对 {len(campaign_deadlines)} 个活动的截止状态与 {len(annual_quotes)} 个年付金额")
if bonus_expected:
    print(f"  ✓ {len(bonus_expected)} 条归档赠送成本逐值一致")

ranked_promotions = []
for campaign in ACTIVITIES["campaigns"]:
    if not campaign.get("endsAt") or (campaign.get("quoteDeadlineUnconfirmed") and not campaign.get("quoteCheckedAt")):
        continue
    platform = campaign["platform"]
    fx = Fraction(str(RATE)) if P[platform]["currency"] == "USD" else 1
    for resolution, column in (("480p", base_column), ("720p", archive_column)):
        reading = readings[platform][column]
        if isinstance(reading, str):
            continue
        rules = reading if isinstance(reading, dict) else {"credits": reading}
        for offer in campaign.get("quotes", []):
            tier = offer["tier"]
            for price_key, billing in (("annual", "y"), ("quarterly", "q")):
                if price_key not in offer or rules.get("tier", tier) != tier or rules.get("period", billing) != billing:
                    continue
                quota = offer["monthlyCredits"]
                task_credits = (rules.get("original", rules["credits"])
                                if campaign.get("rankingUseListCredits") else rules["credits"])
                gift_months = campaign.get("doubleCreditsMonths", 0) if billing == "y" else 0
                gifts = offer.get("annualCreditBonuses", []) if billing == "y" else []
                full_period = sum(
                    (quota * (2 if month <= gift_months else 1) + sum(
                        bonus["credits"] for bonus in gifts
                        if bonus["startMonth"] <= month < bonus["startMonth"] + bonus["months"]
                    )) // task_credits for month in range(1, MONTHS[billing] + 1)
                )
                if full_period:
                    pay = Fraction(str(offer[price_key])) * fx
                    ranked_promotions.append((pay / Fraction(full_period * SEC, 60), pay,
                                              campaign["id"], resolution, billing, tier, full_period, quota // task_credits))

def rounded_fraction(value, precision):
    return (Decimal(value.numerator) / Decimal(value.denominator)).quantize(precision, rounding=ROUND_HALF_UP)

promotion_expected = [
    (activity, resolution, period, tier, total, monthly, rounded_fraction(unit, Decimal(".01")),
     rounded_fraction(pay, Decimal("1")))
    for unit, pay, activity, resolution, period, tier, total, monthly
    in sorted(ranked_promotions, key=lambda row: row[:2])
]
promotion_displayed = []
rank_pattern = (r'data-promotion-offer="([^"]+)" data-resolution="([^"]+)" data-billing="([^"]+)" data-tier="([^"]+)"'
                r'\s+data-period-clips="(\d+)" data-monthly-clips="(\d+)"[^>]*\shidden>(.*?)</tr>')
for activity, resolution, period, tier, total, monthly, row in re.findall(rank_pattern, promo_h, re.S):
    pay = re.search(r'class="promotion-pay">.*?<strong>¥([\d,]+)</strong>', row, re.S)
    unit = re.search(r'class="promotion-unit">.*?<strong>¥([\d,.]+)</strong>', row, re.S)
    chk(bool(pay and unit), f"{activity} 活动榜单缺少实付或每分钟成本")
    if pay and unit:
        promotion_displayed.append((activity, resolution, period, unescape(tier), int(total), int(monthly),
                                    Decimal(unit[1].replace(",", "")), Decimal(pay[1].replace(",", ""))))
chk(promotion_displayed == promotion_expected, "限时榜单的档位、赠分折算、首期实付或排序与独立复算不一致")
chk('href="promotions.html#promotion-ranking"' in read_html("index.html"), "首页缺少限时活动榜单直达链接")
print(f"  ✓ {len(promotion_displayed)} 条限时榜单记录独立重算，校对规格、赠分、价格与排序")

events_h = read_html("events.html")
ext_platforms = EVENTS_DATA.get("externalPlatforms", {})
valid_event_platforms = set(P) | set(ext_platforms)
valid_event_categories = set(EVENTS_DATA.get("categories", {}))
event_expected = {}
for ev in EVENTS_DATA.get("events", []):
    eid = ev["id"]
    chk(eid not in event_expected and re.fullmatch(r"[a-z][a-z0-9-]*", eid) is not None, f"赛事 ID 重复或无效：{eid}")
    chk(ev["platform"] in valid_event_platforms, f"赛事平台未定义：{ev['platform']}")
    chk(ev["category"] in valid_event_categories, f"赛事分类未定义：{ev['category']}")
    end_dt = datetime.fromisoformat(ev["endsAt"])
    chk(end_dt.tzinfo is not None, f"赛事截止时间缺少时区：{eid}")
    if ev.get("startsAt"):
        start_dt = datetime.fromisoformat(ev["startsAt"])
        chk(start_dt.tzinfo is not None and start_dt < end_dt, f"赛事开始时间无效或晚于截止：{eid}")
    sources = ev.get("sources", [])
    chk(bool(sources) and all(s.get("url", "").startswith("https://") and "vertexaisearch" not in s["url"] for s in sources),
        f"赛事来源 URL 缺失或含临时跳转链接：{eid}")
    cover = ev.get("cover", "")
    chk(cover.startswith("img/events/"), f"赛事本地海报路径无效：{eid} -> {cover}")
    src_cover = os.path.join(ROOT, *cover.split("/"))
    dep_cover = os.path.join(ROOT, "deploy", *cover.split("/"))
    chk(os.path.isfile(src_cover) and os.path.getsize(src_cover) > 0, f"缺少赛事海报源文件：{cover}")
    chk(os.path.isfile(dep_cover) and os.path.getsize(dep_cover) == os.path.getsize(src_cover),
        f"发布目录缺少或未同步赛事海报：{cover}")
    chk(f'src="{cover}"' in events_h, f"events.html 未渲染赛事海报：{cover}")
    chk(bool(ev.get("rewards")), f"赛事缺少奖励标签：{eid}")
    event_expected[eid] = (ev["platform"], ev["category"], ev["endsAt"])
rendered_events = {
    eid: (unescape(plat), cat, ends)
    for eid, plat, cat, ends in re.findall(
        r'id="([a-z][a-z0-9-]*)" data-event-card\s+data-platform="([^"]+)"\s+data-platform-name="[^"]*"\s+data-category="([^"]+)"'
        r'.*?data-ends-at="([^"]+)"',
        events_h,
        re.S,
    )
}
chk(rendered_events == event_expected, "赛事页渲染记录与 data/events.json 不一致")
chk(len(re.findall(r'class="arena-go"', events_h)) == len(event_expected), "赛事卡片右下角直达按钮数量与赛事数不符")
chk(all('data-event-card' not in read_html(pg) for pg in ("index.html", "cost.html", "compare.html", "cycles.html", "promotions.html")),
    "常规价格或限时活动页面不应混入赛事卡片")
chk(all('href="events.html"' in read_html(pg) for pg in ("index.html", "cost.html", "compare.html", "cycles.html", "promotions.html", "events.html")),
    "部分页面导航缺少 events.html 入口")
seen_event_sources = set()
for src in EVENT_SOURCES.get("sources", []):
    sid = src.get("id", "")
    chk(sid not in seen_event_sources and re.fullmatch(r"[a-z][a-z0-9-]*", sid) is not None, f"赛事监控源 ID 重复或无效：{sid}")
    seen_event_sources.add(sid)
    chk(src.get("platform") in valid_event_platforms, f"赛事监控源平台未定义：{src.get('platform')}")
    urls = [src.get("url", "")] + list(src.get("fallbackUrls", []))
    chk(all(u.startswith("https://") and "vertexaisearch" not in u for u in urls), f"赛事监控源 URL 无效：{sid}")
print(f"  ✓ 核对 {len(event_expected)} 场赛事活动与 {len(seen_event_sources)} 个自动巡检监控源")

# 按 data-pt 切出三张主表 —— 不能用「下一个 <div class=\"pt」做前瞻：
# 周期顺序改成 m→q→y 后，年付是最后一个，前瞻匹配不到任何东西。
_parts = cost_h.split('<div class="pt')
SEG = {}
for _p in _parts[1:]:
    _m = re.match(r'[^"]*" data-pt="([a-z])"', _p)
    if _m:
        SEG[_m.group(1)] = _p
assert set(SEG) == {"m", "q", "y"}, "未能切出三张主表：%s" % sorted(SEG)
PN = {"y": "年付", "q": "季付", "m": "月付"}

# 4-1 每张表里该周期全部档位的单条成本，必须与重算逐值一致
for key in "yqm":
    cells = re.findall(r'data-rated="([\d.]+)"', SEG[key])
    mine = sorted(str((Decimal(str(r["pay"])) / r["capp"]).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))
                  for r in recs if r["key"] == key)
    chk(len(cells) == len(mine), "%s 表行数 %d ≠ 重算 %d" % (key, len(cells), len(mine)))
    chk(sorted(cells) == mine, "%s 表单条成本与重算不一致" % key,
        [a2 for a2, b2 in zip(sorted(cells), mine) if a2 != b2][:5])
    print("  ✓ %s 表 %d 行，单条成本逐值一致" % (PN[key], len(cells)))

# 4-2 排名顺序必须按单条成本升序
for key in "yqm":
    vals = [float(x) for x in re.findall(r'data-rated="([\d.]+)"', SEG[key])]
    chk(vals == sorted(vals), "%s 表排名不是按单条成本升序" % key, vals[:6])
    print("  ✓ %s 表排名升序正确（首位 ¥%.2f）" % (PN[key], vals[0]))

# 4-3 产能格数值（年付表）
for key in "yqm":
    cells = re.findall(r'data-cap="([\d.]+)"', SEG[key])
    mine = sorted("%.4f" % r["cap"] for r in recs if r["key"] == key)
    chk(len(cells) == len(mine), "%s 表产能格数 %d ≠ 重算 %d" % (key, len(cells), len(mine)))
    chk(sorted(cells) == mine, "%s 表产能值与重算不一致" % key,
        [a2 for a2, b2 in zip(sorted(cells), mine) if a2 != b2][:5])
    print("  ✓ %s 表 %d 个产能值一致" % (PN[key], len(cells)))

# 4-4 极值句
for key in "yqm":
    mm = re.search(r'<em>([\d.]+) 倍</em>', cost_h)
    if mm and key == "y":
        shown = float(mm.group(1))
        sub = sorted([r for r in recs if r["key"] == "y"], key=lambda r: r["per"])
        calc = sub[-1]["per"] / sub[0]["per"]
        chk(abs(shown - calc) < 0.01, "网页极差 %.2f ≠ 重算 %.2f" % (shown, calc))
        print("  ✓ 极差倍数 %.2f× 与重算一致" % calc)

# ══ ⑤ 排名唯一性 / 并列 ══
print("\n═══ ⑤ 并列与名次 ══")
for key, nm in (("m", "月付"), ("q", "季付"), ("y", "年付")):
    sub = sorted([r for r in recs if r["key"] == key], key=lambda r: r["per"])
    ties = {}
    for r in sub:
        ties.setdefault(str((Decimal(str(r["pay"])) / r["capp"]).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)), []).append("%s %s" % (r["plat"], r["tier"]))
    dup = {k: v for k, v in ties.items() if len(v) > 1}
    if dup:
        for k, v in sorted(dup.items()):
            print("  %s 并列 ¥%s：%s" % (nm, k, " ／ ".join(v)))

# ══ ⑥ 自洽性交叉检查 ══
print("\n═══ ⑥ 交叉自洽 ═══")
# 逐积分档检查异常比值。折扣可使年度价格明显降低，保留提醒供人工复核。
for plat in sorted(set(r["plat"] for r in recs)):
    d = {}
    for r in recs:
        if r["plat"] == plat:
            d.setdefault((r["tier"], r["label"]), {})[r["key"]] = r["per"]
    for k, v in d.items():
        if "y" in v and "m" in v:
            if v["m"] > 0 and not (0.3 <= v["y"] / v["m"] <= 2.5):
                warns.append("%s %s：年付/月付 单价比 %.2f 异常" % (plat, " ".join(k), v["y"] / v["m"]))
        if "y" in v and "q" in v:
            if v["q"] > 0 and not (0.5 <= v["y"] / v["q"] <= 2.5):
                warns.append("%s %s：年付/季付 单价比 %.2f 异常" % (plat, " ".join(k), v["y"] / v["q"]))

# ══ 结论 ══
print("\n" + "=" * 68)
if warns:
    print("提示（非错误）：")
    for w in warns[:12]:
        print("   · " + w)
if fails:
    print("\n！！发现 %d 处问题：" % len(fails))
    for f in fails[:20]:
        print("   ✗ " + f)
    raise SystemExit(1)
else:
    print("✓ 全部通过：%d 条记录独立重算，与渲染产物逐值一致，排名顺序正确。" % len(recs))
