# -*- coding: utf-8 -*-
"""
CALIBER · 站点渲染器

设计原则
  1. 【不做字符串替换】。页面全部由 render_* 函数按数据结构拼装。
     旧版靠正则/字符串替换改模板，反复出现「锚点失配」「命中错误位置且静默成功」
     「吃掉结构标签导致布局塌陷」等事故 —— 重写就是为了根除这一类问题。
  2. 派生量一律现算，不落盘：单条成本 / 月产能 / 达标阶梯 / 边际成本 /
     跨平台组合最省（同一积分档最多四份）。
     刻意【不算】折扣结构 —— 划线原价按 PRICE_RULE 不属价格，不做分析。
  3. 构建结束自动跑自检（div 配对、列数、锚点、JS 语法），失败即非零退出。

运行：python build/build_site.py
"""
import base64
import io
import json
import math
import os
import re
import shutil
import subprocess
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from urllib.parse import quote

from compare import (COMPARE_CSS, DEFAULT_RESOLUTION, DISCLOSURE_JS, DISPLAY_NAMES, RECORD_CHOICES_JS, RESOLUTIONS,
                     compare_dataset, compare_view, membership_anchor, membership_budget_view,
                     membership_ledger_js)
from promotions import PROMOTION_CSS, PROMOTION_JS, promotions_view
from events import EVENTS_CSS, EVENTS_JS, events_view

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # site/
DATA = os.path.join(ROOT, "data")
# 两个发布目录，产物完全一致：
#   DEPLOY    仓库外 —— 手动回滚包（Cloudflare Direct Upload 拖拽用）
#   DEPLOY_IN 仓库内 —— Cloudflare Pages 连 Git 后的发布目录（必须可被 git 跟踪）
DEPLOY = os.path.join(os.path.dirname(ROOT), "deploy")
DEPLOY_IN = os.path.join(ROOT, "deploy")
DEPLOY_DIRS = (DEPLOY, DEPLOY_IN)
NODE = shutil.which("node")

# ═══════════════════════════════════════════════════════════════════
# 1. 载入
# ═══════════════════════════════════════════════════════════════════
def load(name):
    with io.open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


SITE = load("site.json")
PLATFORMS = load("platforms.json")
UPFRONT_PERIODS = {name: p["upfrontCreditPeriods"] for name, p in PLATFORMS.items()
                   if "upfrontCreditPeriods" in p}
COST = load("cost-seedance25.json")
PROMOTIONS = load("promotions.json")
EVENTS = load("events.json")
GLOSSARY = load("glossary.json")
CINEMATIQUE = load("cinematique.json")
GLOS_MAP = {x["k"]: x for x in GLOSSARY["terms"]}


def T(key, label=None):
    """把一个术语包成可点开解释的 span。

    ⚠ 只包术语本身，不改用词 —— 本站定位是专业测评，术语照用，
      缺的是「读者从哪知道它什么意思」这个出口。
    label 用于页面上的用词与词典标题不一致时（如页面写「会员周期」、词典条目叫「承诺期」）。
    """
    x = GLOS_MAP[key]
    return f'<span class="tm" data-t="{key}">{label or x["t"]}</span>'

BRAND, BRAND_CN = SITE["brand"], SITE["brandCn"]
BRAND_MARK_PATH = "M7 18.5 11 16v8H7zm7-4.5 4-2.5V24h-4zm7-4.5L25 7v17h-4z"
FAVICON_URL = "data:image/svg+xml," + quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="9" fill="#171717"/>'
    f'<path fill="#fff" d="{BRAND_MARK_PATH}"/></svg>',
    safe="",
)
STUDIO, OWNER, YEAR = SITE["studio"], SITE["owner"], SITE["year"]
NAV_OVERRIDES = {
    "home": {"label": "成本榜"},
    "cost": {"label": "会员报价", "href": "cost.html"},
}
NAV = [{**item, **NAV_OVERRIDES.get(item["key"], {})} for item in SITE["nav"]]
NAV.insert(1, {"key": "compare", "label": "方案对比", "href": "compare.html"})
# 站点公开地址 —— 只用于 og:url / og:image 这类【同源绝对地址】。
# ⚠ og 规范要求绝对 URL（部分抓取器不解析相对路径），但这**不算外部依赖**：
#   它指向本站自己的资源，不产生任何跨域请求。自检里另有断言锁死这一点。
SITE_URL = SITE["url"].rstrip("/")
COPY = f"© {YEAR} {OWNER}. 保留所有权利 / All Rights Reserved."
TERMS = ("本页内容（含全部价格数据、归一化模型、边际成本与达标阶梯算法、结论文字及版面设计）"
         "为作者原创成果。未经书面许可，禁止：复制或转载全文/部分内容、二次发布或镜像托管、"
         "用于商业用途、用于任何 AI 模型的训练或微调、移除或篡改版权声明与溯源指纹。"
         "允许：转发原始链接、引用结论并注明出处。")

RATE = COST["fx"]["rate"]
SPEC = re.sub(r"\b\d+p\b", DEFAULT_RESOLUTION, COST["spec"]["text"], count=1)
SEC_PER_CLIP = COST["spec"]["secondsPerClip"]
PER_MINUTE = 60 / SEC_PER_CLIP
UPDATED = COST["updatedAt"]
REVIEW = COST.get("platformReview", {})
CANVAS = COST["canvasTests"]
BASELINE_LABEL = "标准版 " + DEFAULT_RESOLUTION
BASELINE_COLUMN = CANVAS["columns"].index(BASELINE_LABEL)
BASELINE_READINGS = {name: readings[BASELINE_COLUMN] for name, readings in CANVAS["rows"].items()}
CPV = {name: value["credits"] if isinstance(value, dict) else value
       for name, value in BASELINE_READINGS.items() if not isinstance(value, str)}
PENDING_BASELINE = "、".join(DISPLAY_NAMES.get(name, name) for name in BASELINE_READINGS if name not in CPV)
BASELINE_NOTE = f"{BASELINE_LABEL} 有 {len(CPV)} 家平台可估算积分消耗。updream 480p 仅有 Ultra 年付费率，720p 可按三档会员示例折算。"
if PENDING_BASELINE:
    BASELINE_NOTE += f"{PENDING_BASELINE} 的扣分待核实，会员报价和月积分可查。"
BASELINE_NOTE += "RunningHub RHTV 使用画布基础预估，活动优惠另列。"
SCOPE = COST["scope"]
# 数据范围文案一律由 SCOPE["items"] 推导 —— 曾因页面上两处各自硬编码、
# 数据层改成三周期后页面仍写「月度／季度会员后续补充」，两处文案互相矛盾。
SCOPE_COVERED = "、".join(x["label"] for x in SCOPE["items"] if x["done"])
SCOPE_PENDING = "、".join(x["label"] for x in SCOPE["items"] if not x["done"])
# 图表色用于区分平台。按品牌色系调整明度，保证浅底上的条和点可见。
CHART_PALETTE = {
    "libtv": "#227589", "Neowow": "#62666e", "即梦": "#2568c9",
    "小云雀": "#986400", "Higgsfield": "#657b08", "Tapnow": "#7652b8", "Seko": "#46513b",
}
COLOR = {key: CHART_PALETTE.get(key, value["color"]) for key, value in PLATFORMS.items()}
CU = {"CNY": "¥", "USD": "$"}

# ═══════════════════════════════════════════════════════════════════
# 2. 派生计算 —— 全部现算，无落盘
# ═══════════════════════════════════════════════════════════════════
def convert_cny(amount, rate):
    return float((Decimal(str(amount)) * Decimal(str(rate))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def auto_label(m):
    """列明实际月积分，区分同名会员的不同积分档。"""
    return f"{m:,} 分"


def cost_ratio(pay, units):
    # 按十进制相除，避免 342.15 / 10 在二进制除法后略低于 34.215。
    return float(Decimal(str(pay)) / Decimal(str(units)))


def applies_to(reading, tier, period):
    return not isinstance(reading, dict) or (
        reading.get("tier", tier) == tier and reading.get("period", period) == period
    )


def clip_capacity(platform, period, monthly, months, per_clip):
    """先按发放批次取整。月指标要求每个月都能持续达到该用量。"""
    capacity = monthly // per_clip
    period_capacity = (monthly * months // per_clip if period in UPFRONT_PERIODS.get(platform, ())
                       else capacity * months)
    return capacity, period_capacity


def build_rows():
    """展开为「档位 × 积分选项」行，并算出全部派生量"""
    out = []
    for p in COST["plans"]:
        plat = p["platform"]
        if plat not in CPV or not applies_to(BASELINE_READINGS[plat], p["tier"], "y"):
            continue
        cur = PLATFORMS[plat]["currency"]
        k = RATE if cur == "USD" else 1.0
        per = CPV[plat]
        multi = len(p["credits"]) > 1
        for c in p["credits"]:
            if c.get("modelUnsupported"):
                continue
            monthly, price = c["credits"], c["price"]
            year_credits = monthly * 12
            unit = price / year_credits                    # 本币/积分
            price_cny = convert_cny(price, k)
            unit_cny = price_cny / year_credits
            mcap, ycap = clip_capacity(plat, "y", monthly, 12, per)
            per_video = cost_ratio(price_cny, ycap)
            out.append({
                "plat": plat, "tier": p["tier"], "cur": cur, "k": k, "per": per,
                "monthly": monthly, "price": price, "priceCNY": price_cny,
                "unitCNY": unit_cny, "perYuan": 1.0 / unit,
                "perVideo": per_video, "perSec": per_video / SEC_PER_CLIP,
                "mCap": mcap, "yCap": ycap,
                "label": c.get("label") or (auto_label(monthly) if multi else ""),
                "multi": multi,
                # 次年续费价在选项级（libtv 续费价随积分档变，不随档位变）
                "renewal": c.get("renewal"),
                "mRenewal": c.get("mRenewal"),
                "qRenewal": c.get("qRenewal"),
                "yearOneOff": c.get("yearOneOff", False),
                "priceDates": c.get("priceDates", {}),
                "videoExampleSeconds": c.get("videoExampleSeconds"),
                # 三周期原始实付总额（年付即 price）；mCr = 月付口径月积分，缺省同年付
                "payY": price, "payQ": c.get("q"), "payM": c.get("m"),
                # 三周期各自的「月积分」——平台可能按周期给不同积分。
                # 缺省同年付；mCr/qCr 在数据文件里按档位单独给。
                "mCr": c.get("mCr", monthly),
                "qCr": c.get("qCr", monthly),
                "color": COLOR[plat],
            })
    return out


ROWS = build_rows()
BEST = min(r["perVideo"] for r in ROWS)
WORST = max(r["perVideo"] for r in ROWS)
for i, r in enumerate(sorted(ROWS, key=lambda x: x["perVideo"]), 1):
    r["rank"] = i
    r["rel"] = r["perVideo"] / BEST

# ── 三周期派生量 ───────────────────────────────────────────────
#  满产单条成本 = 该周期人民币实付 ÷ 按实际发放批次可完成的总条数
#  月产能 = 平均每月可用积分 ÷ 单条消耗积分，向下取整
# 月付与季付分别使用本周期的积分配置。
# 顺序＝用户的观看习惯：月付 → 季付 → 年付（由短到长，先看门槛低的）。
# 默认落在第一项（月付）—— 首屏 narrative 与 KPI 都跟着走。
PERIODS = [("m", "月付", 1, "payM"), ("q", "季付", 3, "payQ"), ("y", "年付", 12, "payY")]
_DEFAULT_K = PERIODS[0][0]          # 默认周期＝顺序第一项。全站唯一来源。
MONTHOF = {k: mo for k, _l, mo, _f in PERIODS}   # 各周期月数，供量纲换算
for r in ROWS:
    r["byP"] = {}
    for key, _lbl, months, field in PERIODS:
        pay = r[field]
        if pay is None or not applies_to(BASELINE_READINGS[r["plat"]], r["tier"], key):
            continue
        # ⚠ 三周期各自的月积分：年付用 credits，季付用 qCr，月付用 mCr（缺省同年付）。
        # 原实现把年付与季付绑在同一个值上 —— 若平台按周期给不同积分就会算错。
        cr = {"y": r["monthly"], "q": r["qCr"], "m": r["mCr"]}[key]
        pay_cny = convert_cny(pay, r["k"])
        cap, total = clip_capacity(r["plat"], key, cr, months, r["per"])
        if not total:
            continue
        r["byP"][key] = {"pay": pay, "payCNY": pay_cny, "cr": cr,
                         "perVideo": cost_ratio(pay_cny, total), "cap": cap, "periodCap": total}
    # 该档三周期中的最优周期（单条成本最低）
    r["bestP"] = min(r["byP"], key=lambda kk: r["byP"][kk]["perVideo"]) if r["byP"] else None
    # 周期倒挂：更长的承诺期反而单价更高 —— 逐对检查（季/月、年/月、年/季）
    r["traps"] = []
    for _lk, _sk, _llbl, _slbl in (("q", "m", "季付", "月付"),
                                   ("y", "m", "年付", "月付"),
                                   ("y", "q", "年付", "季付")):
        if _lk in r["byP"] and _sk in r["byP"]:
            _lv, _sv = r["byP"][_lk]["perVideo"], r["byP"][_sk]["perVideo"]
            if _lv > _sv + 1e-9:
                                r["traps"].append({"lkey": _lk, "skey": _sk,
                                   "long": _llbl, "short": _slbl, "pct": _lv / _sv - 1,
                                   "longPay": r["byP"][_lk]["pay"], "shortPay": r["byP"][_sk]["pay"]})
    r["qTrap"] = next((t["pct"] for t in r["traps"] if t["long"] == "季付"), None)


def comparison_rows():
    """保留没有基准扣分的平台报价，供手动对比和其他已核规格使用。"""
    indexed = {(r["plat"], r["tier"], r["monthly"]): r for r in ROWS}
    result = []
    for plan in COST["plans"]:
        plat = plan["platform"]

        currency = PLATFORMS[plat]["currency"]
        rate = RATE if currency == "USD" else 1
        multi = len(plan["credits"]) > 1
        for option in plan["credits"]:
            if option.get("modelUnsupported"):
                continue
            by_period = {}
            for key, price_key, credits_key in (("m", "m", "mCr"), ("q", "q", "qCr"), ("y", "price", "credits")):
                pay = option.get(price_key)
                if pay is not None:
                    by_period[key] = {"pay": pay, "payCNY": convert_cny(pay, rate),
                                       "cr": option.get(credits_key, option["credits"])}
            monthly = option["credits"]
            priced = indexed.get((plat, plan["tier"], monthly), {})
            by_period.update(priced.get("byP", {}))
            result.append({**priced, "plat": plat, "tier": plan["tier"], "monthly": monthly, "byP": by_period, "cur": currency,
                           "quoteDates": {k: option.get("priceDates", {}).get(k, REVIEW[plat]["priceDate"]) for k in by_period},
                           "renewals": {k: cash_value for k, field in (("m", "mRenewal"), ("q", "qRenewal"), ("y", "renewal"))
                                        if (cash_value := option.get(field)) is not None and k in by_period},
                           "videoExampleSeconds": option.get("videoExampleSeconds"),
                           "label": option.get("label") or (auto_label(monthly) if multi else ""), "multi": multi})
    return result


COMPARISON_ROWS = comparison_rows()

# 同名会员可以有不同积分及价格，所有按需求反查的入口都按积分档计算。
MAX_STACK = 4           # 仅用于组合订阅，同一积分档至多四份
CQ_DEFAULT = 30          # 表格滑块默认值；构建时按此预渲染，无 JS 也正确


def tname(r):
    return r["tier"] + (f' · {r["label"]}' if r["multi"] else "")


def cents(v):
    return Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def f2(v):
    return f"{cents(v):,.2f}"


def money(v, cur="CNY"):
    return f"{CU[cur]}{Decimal(str(v)).quantize(Decimal('1'), rounding=ROUND_HALF_UP):,}"

def build_ladder():
    """达标总支出阶梯：按年费升序扫描，只收能扩大覆盖上限的档位"""
    lad, lower = [], 1
    for r in sorted(ROWS, key=lambda row: (row["byP"]["y"]["payCNY"], -row["byP"]["y"]["cap"])):
        cap = r["byP"]["y"]["cap"]
        if cap >= lower:
            lad.append({"lo": lower, "hi": cap, "row": r})
            lower = cap + 1
    return lad


def build_marginal():
    out = []
    for plat in PLATFORMS:
        options = sorted((r for r in ROWS if r["plat"] == plat), key=lambda r: (r["priceCNY"], -r["yCap"]))
        grp = []
        for row in options:
            if not grp or row["yCap"] > grp[-1]["yCap"]:
                grp.append(row)
        for a, b in zip(grp, grp[1:]):
            dprice, dcap = b["priceCNY"] - a["priceCNY"], b["yCap"] - a["yCap"]
            if dcap <= 0:
                continue
            out.append({"plat": plat, "a": a, "b": b, "dPrice": dprice, "dCap": dcap,
                        "mCost": dprice / dcap, "avg": b["perVideo"], "color": COLOR[plat]})
    return out


def best_combo(n, period):
    """服务端首屏组合与浏览器按同一周期的基础积分和实付求解。"""
    n = max(1, min(200, int(math.ceil(n))))
    # 按档位分组，每一轮只从前一轮的结果中取组合。金额统一用人民币分。
    dp = [(0, [])] + [None] * n
    for row in ROWS:
        offer = row["byP"].get(period)
        if not offer or not offer["cap"]:
            continue
        before = dp.copy()
        price = round(offer["payCNY"] * 100)
        for copies in range(1, MAX_STACK + 1):
            for target in range(1, n + 1):
                prev = before[max(0, target - copies * offer["cap"])]
                if prev is None:
                    continue
                cost = prev[0] + copies * price
                if dp[target] is None or cost < dp[target][0]:
                    dp[target] = (cost, prev[1] + [{"r": row, "n": copies}])
    if dp[n] is None:
        return None
    total, used = dp[n]
    used.sort(key=lambda x: -x["r"]["byP"][period]["cap"])
    return {"items": used, "total": total / 100, "cap": sum(u["n"] * u["r"]["byP"][period]["cap"] for u in used)}


def best_single(n, period):
    """一个平台、一个账号，要求每月达标。"""
    best = None
    for r in ROWS:
        offer = r["byP"].get(period)
        if offer and offer["cap"] >= n and (not best or offer["payCNY"] < best["total"]):
            best = {"row": r, "n": 1, "total": offer["payCNY"], "cap": offer["cap"]}
    return best


LADDER = build_ladder()
MARGINAL = build_marginal()
MARG_WORST = max(MARGINAL, key=lambda x: x["mCost"])
MAX_CAP = max(r["mCap"] for r in ROWS)
# 全场产能两端 —— 供「结论速览」下方那句产能定位使用
# 注意并列：即梦与小云雀的超级会员同为 91.00 条/月，极值句必须两个都列
CAP_LO = min(r["mCap"] for r in ROWS)
CAP_HI = max(r["mCap"] for r in ROWS)


def cap_who(v):
    """列出月产能恰为 v 的档位名（同档多积分档去重），用「／」连接"""
    seen, out = set(), []
    for r in ROWS:
        if abs(r["mCap"] - v) < 1e-9:
            k = (r["plat"], r["tier"])
            if k not in seen:
                seen.add(k)
                out.append(f'{r["plat"]} {tname(r)}')
    return "／".join(out)


CAP_LO_WHO, CAP_HI_WHO = cap_who(CAP_LO), cap_who(CAP_HI)

# 平台汇总：供页面开头的「覆盖平台清单」使用
PLAT_SUM = []
for _p in PLATFORMS:
    _rs = [r for r in ROWS if r["plat"] == _p]
    if not _rs:
        continue
    _b = min(_rs, key=lambda r: r["perVideo"])
    PLAT_SUM.append({
        "plat": _p, "color": COLOR[_p],
        "tiers": len({r["tier"] for r in _rs}), "opts": len(_rs),
        "lo": min(r["perVideo"] for r in _rs), "hi": max(r["perVideo"] for r in _rs),
        "best": _b, "multi": sum(1 for t in {r["tier"] for r in _rs}
                                 if len([x for x in _rs if x["tier"] == t]) > 1),
        "region": PLATFORMS[_p]["region"],
    })
PLAT_SUM.sort(key=lambda x: x["lo"])

PLAT_LG = {"libtv": "lg-libtv", "Neowow": "lg-neowow", "即梦": "lg-jimeng",
           "小云雀": "lg-xiaoyunque", "Higgsfield": "lg-higgsfield", "Tapnow": "lg-tapnow", "Seko": "lg-seko",
           "updream": "lg-updream", "RunningHub RHTV": "lg-rhtv", "PixTV": "lg-pixtv"}

def platform_mark_css():
    rules = []
    for name in PLAT_LG.values():
        stem = name.removeprefix("lg-")
        with open(os.path.join(ROOT, "img", "platform-marks", "generated", stem + ".png"), "rb") as asset:
            encoded = base64.b64encode(asset.read()).decode()
        rules.append(f'.{name}{{background-image:url("data:image/png;base64,{encoded}")}}')
    classes = ",".join("." + name for name in PLAT_LG.values())
    rules.append(f'i:is({classes}){{border:0;border-radius:50%;background-color:#fff;'
                 'background-size:74%;background-position:center;background-repeat:no-repeat;'
                 'box-shadow:inset 0 0 0 1px #6c77862b}')
    rules.append('i.lg-rhtv{background-size:68%}')
    return "\n".join(rules)


PLATFORM_MARK_CSS = platform_mark_css()

# 没有官方 logo 的平台：品牌色方块 + 首字母。
# Seko 已于拿到官方 logo 后移出本表 —— 这就是这张表的用法。
PLAT_MONO = {}


def plogo(plat, cls="clogo"):
    mk = PLAT_MONO.get(plat, "")
    cls2 = cls + (" lg-mono" if mk else "")
    return f'<i class="{cls2} {PLAT_LG[plat]}" aria-hidden="true">{mk}</i>'
# 指标：(key, 标签, 取值, 单位, 越大越好?, 格式化)
CHART_METRICS = [
    ("cost", "每分钟成本", lambda r, k: r["byP"][k]["perVideo"], "元/分钟", False,
     lambda v: f"¥{v * PER_MINUTE:,.2f}/分钟"),
    ("cap", "每月可生成", lambda r, k: r["byP"][k]["cap"], "分钟/月", True,
     lambda v: f"{v / PER_MINUTE:,.2f} 分钟"),
    ("sec", "元/秒", lambda r, k: r["byP"][k]["perVideo"] / SEC_PER_CLIP, "元/秒", False,
     lambda v: f"{v:.3f}"),
    ("pay", "该周期实付", lambda r, k: r["byP"][k]["payCNY"], "元", False,
     lambda v: money(v)),
]
METRIC_LBL = {m[0]: m[1] for m in CHART_METRICS}
METRIC_UNIT = {m[0]: m[3] for m in CHART_METRICS}
CYCLE_COLUMNS = ("pay", "cap", "sec", "cost")

def chart_rows(metric, period):
    """按某指标 + 某周期生成排名条。长度＝「离最优值的接近程度」而非数值比例。

    ⚠ 刻度必须与前端 renderChart() 完全一致（相对最优倍数的平方根压缩），
      否则首屏（服务端渲染）与切换指标后（JS 重绘）的条长会不同。
    """
    fn = next(m[2] for m in CHART_METRICS if m[0] == metric)
    lower_better = not next(m[4] for m in CHART_METRICS if m[0] == metric)
    cand = [(fn(r, period), r) for r in ROWS if period in r["byP"]]
    if not cand:
        return ""
    vals = [v for v, _ in cand]
    best = min(vals) if lower_better else max(vals)
    max_rel = max((v / best) if lower_better else (best / v) for v in vals)
    rel_span = (max_rel - 1.0) or 1.0
    cand.sort(key=lambda x: x[0], reverse=not lower_better)
    out = ""
    for i, (v, r) in enumerate(cand, 1):
        rel = (v / best) if lower_better else (best / v)
        if not best:
            rel = 1.0
        t = math.sqrt((rel - 1.0) / rel_span) if rel_span else 0.0
        w = (1 - t) * 100
        lbl = f'<small>{escape(r["label"])}</small>' if r.get("label") else ""
        metrics = ""
        for key in CYCLE_COLUMNS:
            _, title, value, _, _, format_value = next(m for m in CHART_METRICS if m[0] == key)
            val = format_value(value(r, period)).removesuffix("/分钟")
            bar = (f'<span class="cbar" aria-hidden="true"><i style="width:{w:.1f}%"></i></span>'
                   if key == metric else "")
            metrics += (f'<td data-cycle-metric="{key}"><span class="cycle-mobile-label">{title}</span>'
                        f'<span class="cycle-number">{val}</span>{bar}</td>')
        platform_name = escape(DISPLAY_NAMES.get(r["plat"], r["plat"]))
        source = f'cost.html?period={period}&amp;model=0&amp;res=0#{membership_anchor(r["plat"])}'
        out += (
            f'<tr class="crow" data-plat="{r["plat"]}" '
            f'data-k="{r["plat"]}|{r["tier"]}|{r.get("label","")}">'
            f'<td class="crk{" top3" if i <= 3 else ""}">{i:02d}</td>'
            f'<th scope="row" class="cycle-identity"><div>{plogo(r["plat"])}'
            f'<span><a href="{source}">{platform_name}</a>'
            f'<span class="cycle-tier">{escape(r["tier"])}{lbl}</span></span></div></th>'
            f'{metrics}<td class="cycle-ratio"><span class="cycle-mobile-label">相对最优</span>{v / best:.2f}×</td></tr>')
    return out


# ═══════════ 周期结构（月付 / 季付 / 年付）═══════════
# 用户 2026-09-21 裁定：原「三榜并列」的分流设计作废 —— 预演发现
# 「季付榜的最优解」在月付榜里反而更便宜，三个独立榜会给出自相矛盾的建议。
# 改为：三周期各自最优解（并排可比）+ 平台级周期折扣区间 + 季付陷阱清单。
PERIOD_LEAD = {}
for _k, _lbl, _months, _f in PERIODS:
    _c = [r for r in ROWS if _k in r["byP"]]
    if not _c:
        continue
    _v = min(r["byP"][_k]["perVideo"] for r in _c)
    _seen, _who = set(), []
    for r in sorted(_c, key=lambda x: x["byP"][_k]["perVideo"]):
        if abs(r["byP"][_k]["perVideo"] - _v) < 1e-6:
            kk = (r["plat"], r["tier"])
            if kk not in _seen:
                _seen.add(kk)
                _who.append(f'{r["plat"]} {tname(r)}')
    PERIOD_LEAD[_k] = {"lbl": _lbl, "cost": _v, "who": "／".join(_who), "cnt": len(_c)}

PERIOD_PLAT = []
for _p in PLATFORMS:
    _rs = [r for r in ROWS if r["plat"] == _p]
    if not _rs:
        continue
    _ym = [r["byP"]["y"]["perVideo"] / r["byP"]["m"]["perVideo"]
           for r in _rs if "y" in r["byP"] and "m" in r["byP"]]
    _qm = [r["byP"]["q"]["perVideo"] / r["byP"]["m"]["perVideo"]
           for r in _rs if "q" in r["byP"] and "m" in r["byP"]]
    if not _ym:
        continue
    PERIOD_PLAT.append({
        "plat": _p, "color": COLOR[_p], "hasQ": bool(_qm),
        "yLo": min(_ym), "yHi": max(_ym),
        "qLo": min(_qm) if _qm else None, "qHi": max(_qm) if _qm else None,
        # 判定按【档位】计，不按倒挂组合计 —— 同一档位可能同时季付和年付倒挂，
        # 按组合计会出现「2 档倒挂」这种夸大表述（实际只有 1 个档位）
        "trapN": sum(1 for r in _rs if r["traps"])})

# 周期倒挂全清单：任何「承诺更久、单价反而更高」的组合（季/月、年/月、年/季）
TRAPS = []
for _r in ROWS:
    for _t in _r["traps"]:
        TRAPS.append(dict(_t, row=_r))
TRAPS.sort(key=lambda x: x["pct"], reverse=True)
TRAP_TIERS = len({(t["row"]["plat"], t["row"]["tier"]) for t in TRAPS})
TRAP_PLATS = "／".join(sorted({t["row"]["plat"] for t in TRAPS}))
TRAP_WORST = TRAPS[0] if TRAPS else None
# 只统计「季付比月付贵」的档位数，用于与旧口径对照
PTRAP = [r for r in ROWS if r["qTrap"] is not None]

# ── 每周期各自的排名与相对倍数（三张表各排各的，不能共用年付的名次）──
BEST_P = {}
for _k, _lbl, _m, _f in PERIODS:
    _c = [r for r in ROWS if _k in r["byP"]]
    if not _c:
        continue
    _b = min(r["byP"][_k]["perVideo"] for r in _c)
    BEST_P[_k] = _b
    for _i, r in enumerate(sorted(_c, key=lambda x: x["byP"][_k]["perVideo"]), 1):
        r["byP"][_k]["rank"] = _i
        r["byP"][_k]["rel"] = r["byP"][_k]["perVideo"] / _b
    # 产能排名单独算 —— 热力底色要用它，且产能序与成本序不同
    for _i, r in enumerate(sorted(_c, key=lambda x: -x["byP"][_k]["cap"]), 1):
        r["byP"][_k]["crank"] = _i
PTN = {k: len([r for r in ROWS if k in r["byP"]]) for k, _l, _m, _f in PERIODS}


def _sub_deliver(r, key, n=None):
    """「单条成本」列副行 —— 单账号口径。

    口径＝1 个平台 + 1 个账号。产能不够就直说「这一个账号最多能做多少条」，
    而不是含糊的「产能过低」——用户要的是「为什么不行」。
    需要多账号时走组合订阅，不混进单档排名。
    """
    n = CQ_DEFAULT if n is None else n
    p = r["byP"].get(key)
    if not p or p["cap"] <= 0:
        return "该周期不可用"
    if p["cap"] < n:
        return "单账号最多 %.1f 分钟/月 · 目标 %g 分钟/月" % (p["cap"] / PER_MINUTE, n / PER_MINUTE)
    # ⚠ 必须除以「月产量 × 本周期月数」——payCNY 是【该周期总额】，
    #   只除月产量会把季付/年付的价格放大 3/12 倍（月付因月数=1 才碰巧正确）。
    return "该用量 ¥%s/分钟 · 1 个账号" % f2(cost_ratio(p["payCNY"], n * MONTHOF[key] / PER_MINUTE))


# 主表：7 列，无「月产能」「年支出」列（用户裁定去掉）
# 三个周期各生成一张独立表 —— 每张表全部服务端预渲染，切换只切可见性，
# 不做单元格级 JS 重写（那类改写一旦漏掉某列就会静默错位）。
PT_HEAD = {"y": ("年付 · 实付", "CNY"), "q": ("季付 · 实付", "每季"), "m": ("月付 · 实付", "每月")}


def main_rows_for(key):
    rows, best = "", BEST_P[key]
    cand = sorted((r for r in ROWS if key in r["byP"]),
                  key=lambda x: x["byP"][key]["perVideo"])
    # 列内热力底色（借自 arena.ai 的做法）：不增一个字，让一列数字可以「扫读」。
    # 成本列越省越亮（lime）。⚠ 归一化用【名次】而不是【数值】：
    # 单价 19→106 元是长尾，线性映射会把前 20 名全压成同一个值，肉眼无从分辨。
    N = max(1, PTN[key] - 1)
    for r in cand:
        p = r["byP"][key]
        ca = 0.118 * (1 - (p["rank"] - 1) / N) ** 0.85
        price_disp = f'{CU[r["cur"]]}{p["pay"]:,}'
        sub = f'≈{money(p["payCNY"])}' if r["cur"] == "USD" else PT_HEAD[key][1]
        renewed = r[{"y": "renewal", "q": "qRenewal", "m": "mRenewal"}[key]]
        if renewed is not None and renewed != p["pay"]:
            sub += f' · 续费 {CU[r["cur"]]}{renewed:,}'
        elif key == "y" and r["yearOneOff"]:
            sub += " · 一次性付费"
        review = REVIEW.get(r["plat"], {})
        price_date = r["priceDates"].get(key, review.get("priceDate"))
        if price_date and price_date != UPDATED:
            sub += f' · 待核（{price_date[5:]}）'
        vl = f'<span class="vlabel">{r["label"]}</span>' if r["multi"] else ""
        usd = '<span class="tagu">USD</span>' if r["cur"] == "USD" else ""
        w = best / p["perVideo"] * 100
        top = "top" if p["rank"] == 1 else ""
        rows += (
            f'<tr class="{top}" data-plat="{r["plat"]}" data-v="{p["perVideo"]:.4f}" '
            f'data-p="{p["payCNY"]:.2f}" data-c="{p["cap"]:.4f}">'
            f'<td class="ctr rk"><b>{p["rank"]}</b>'
            f'<s>{money(p["payCNY"])}{ {"y": "/年", "q": "/季", "m": "/月"}[key] }</s></td>'
            f'<td><span class="plc">{plogo(r["plat"], "plgo")}</span>{r["plat"]}{usd}</td>'
            f'<td>{r["tier"]}{vl}</td>'
            f'<td class="num cell2" data-l="{PT_HEAD[key][0]}"><b>{price_disp}</b><s>{sub}</s></td>'
            f'<td class="num cell2" data-l="每月可生成" data-cap="{p["cap"]:.4f}" data-total-clips="{p["periodCap"]}">'
            f'<b>{p["cap"] / PER_MINUTE:.2f} 分钟</b>'
            f'<s data-month-credits="{p["cr"]}">{p["cr"]:,} 积分/月</s></td>'
            f'<td class="num cell2" data-l="每分钟成本" data-rated="{cents(p["perVideo"])}" '
            f'style="background:rgba(209,254,23,{ca:.3f})">'
            f'<span class="{"strong" if p["rank"]==1 else "nm"}">¥{f2(p["perVideo"] * PER_MINUTE)}</span>'
            f'<s data-capmax="{p["cap"]:.4f}">{_sub_deliver(r, key)}</s>'
            f'<div class="mini"><i style="width:{w:.1f}%"></i></div></td>'
            f'<td class="num cell2" data-l="{SEC_PER_CLIP} 秒成本"><b>¥{f2(p["perVideo"])}</b><s>{SEC_PER_CLIP} 秒/次</s></td></tr>')
    return rows


# 指纹：随数据集变化
import hashlib
_sig = json.dumps([COST["plans"], COST["canvasTests"], UPFRONT_PERIODS, PROMOTIONS, EVENTS, RATE, SPEC, BRAND],
                  ensure_ascii=False, sort_keys=True)
# ── 溯源指纹（两级）──────────────────────────────────────────────
# FP_WORK    作品指纹：永久稳定，回答「这始终是我的作品」，任何数据更新都不变。
#            所有对外文件（LICENSE / robots / _headers / SECURITY）统一携带它，
#            避免随数据变化而失效 —— 这曾是本项目的真实缺陷（页面与许可文件指纹不一致）。
# FP_EDITION 版本指纹：随数据哈希变化，回答「这是哪一版」。
FP_WORK = "HX-CLB-WORK-20260921-A215F0AB"
FP_EDITION = "HX-CLB-ED-" + UPDATED.replace("-", "") + "-" + \
             hashlib.sha256(_sig.encode()).hexdigest()[:8].upper()
FP = FP_WORK   # 兼容旧引用


# ═══════════════════════════════════════════════════════════════════
# 3. 样式与脚本
# ═══════════════════════════════════════════════════════════════════
F_UI = ('"Caliber UI","PingFang SC","Microsoft YaHei","Noto Sans CJK SC",'
        'system-ui,sans-serif')

CSS = r"""*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}html{-webkit-text-size-adjust:100%;overflow-x:clip;scroll-behavior:smooth}:root{--navh:57px;--subh:50px;--gap:18px}/* ⚠️ 必须是 clip 而非 hidden：overflow-x:hidden 会让 html/body 变成滚动容器，
   使子元素的 position:sticky 失效（实测导航会跟随内容滚走）。 */
body{background:#000;color:#C9CDD2;font:14px/1.7 __SANS__;overflow-x:clip;
  padding-bottom:calc(72px + env(safe-area-inset-bottom,0px));
  -webkit-font-smoothing:antialiased;letter-spacing:-.005em;
  -webkit-tap-highlight-color:transparent}[id]{scroll-margin-top:calc(var(--navh) + var(--subh) + var(--gap))}::selection{background:#D1FE17;color:#0B0B0B}/* ── 环境底光：纯黑底上叠模糊等于没效果，玻璃必须先有可折射的底光 ── */
body::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:0;
  transform:translate3d(0,0,0);
  background:
    radial-gradient(1150px 640px at 6% -12%,rgba(209,254,23,.145),transparent 62%),
    radial-gradient(860px 540px at 105% 3%,rgba(237,21,114,.105),transparent 64%),
    radial-gradient(920px 580px at 44% 108%,rgba(156,230,243,.075),transparent 64%)}body::after{content:"";position:fixed;inset:0;pointer-events:none;z-index:2;opacity:.04;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.82' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)'/%3E%3C/svg%3E")}.promo{background:#D1FE17;color:#0B0B0B;font-size:12.5px;font-weight:600;letter-spacing:-.01em;
  display:flex;align-items:center;justify-content:center;gap:13px;flex-wrap:wrap;
  padding:10px 22px;text-align:center;line-height:1.5;position:relative;z-index:3}.promo b{font-weight:800}.promo .tag2{border:1.5px solid #0B0B0B;border-radius:999px;padding:2px 11px;font-size:11px;font-weight:700}.nav{position:sticky;top:0;z-index:40;
  background:linear-gradient(180deg,rgba(255,255,255,.07),rgba(0,0,0,.42));
  -webkit-backdrop-filter:blur(34px) saturate(165%);backdrop-filter:blur(34px) saturate(165%);
  border-bottom:1px solid rgba(255,255,255,.11);
  box-shadow:inset 0 -1px 0 rgba(255,255,255,.04),0 10px 30px rgba(0,0,0,.45)}.nav .inner{max-width:1280px;margin:0 auto;padding:12px 24px;display:flex;align-items:center;gap:16px}.brand{display:flex;align-items:center;text-decoration:none;flex:0 0 auto}.menu{display:flex;align-items:center;gap:2px;overflow-x:auto;scrollbar-width:none;
  flex:1 1 auto;min-width:0}.menu::-webkit-scrollbar{display:none}.menu a{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;text-decoration:none;
  color:#9AA0A8;font-size:13px;font-weight:600;padding:7px 12px;border-radius:999px;flex:0 0 auto;
  transition:color .22s,background .22s}.menu a:hover{color:#fff;background:rgba(255,255,255,.065)}.menu a.active{color:#D1FE17}.nav .spec{margin-left:auto;font-family:__MONO__;font-size:11.5px;font-weight:500;color:#D1FE17;
  border:1px solid rgba(209,254,23,.35);border-radius:999px;padding:6px 13px;flex:0 0 auto}.wrap{max-width:1280px;margin:0 auto;padding:0 24px;position:relative;z-index:1}/* ── Hero 光场：lime 从「涂料」变「光源」── */
h1{font-family:__DISP__;font-size:clamp(31px,5.3vw,60px);font-weight:800;color:#fff;
  letter-spacing:-.038em;line-height:1.07}h1 em{font-style:normal;color:#D1FE17}
h2{font-family:__DISP__;font-size:20px;font-weight:750;color:#fff;letter-spacing:-.025em;line-height:1.3}h2 .ey{display:inline-block;font-family:__MONO__;font-size:12px;font-weight:600;color:var(--studio-accent);
  margin-right:12px}.sechead{margin-bottom:18px}.sechead .sd{color:#767C85;font-size:12.5px;line-height:1.7;max-width:860px}section{margin-top:60px}h3{font-family:__DISP__;font-size:14.5px;font-weight:700;color:#fff;margin:26px 0 12px}.note, details{
  background:var(--studio-panel);border:1px solid var(--studio-line);border-radius:14px;
}table{width:100%;border-collapse:separate;border-spacing:0;font-size:13px;
  background:var(--studio-panel);border:1px solid var(--studio-line);border-radius:12px;overflow:hidden}
th{background:var(--studio-control);color:var(--studio-muted);font-weight:700;font-size:11.5px;text-align:left;
  padding:10px 14px;white-space:nowrap;letter-spacing:.095em;text-transform:uppercase;
  border-bottom:1px solid var(--studio-line);cursor:pointer;user-select:none;transition:color .2s}th:hover{color:var(--studio-accent)}th.ctr,td.ctr{text-align:center}td{padding:8px 14px;border-bottom:1px solid var(--studio-line);white-space:nowrap;
  vertical-align:middle}tbody tr{transition:background .18s}tbody tr:last-child td{border-bottom:none}tbody tr:hover{background:var(--studio-control)}tbody tr.top{background:var(--studio-select)}.num{text-align:right;font-variant-numeric:tabular-nums;font-family:__MONO__;font-weight:500;
  letter-spacing:-.022em}.strong{color:#D1FE17;font-weight:600}.neg{color:#FF6B6B;font-weight:600}.nm{color:#E4E7EA;font-weight:600}.rk b{display:block;font-family:__MONO__;font-size:15px;color:#fff;font-weight:700}.rk s{text-decoration:none;font-size:10px;color:#5A6069;font-family:__MONO__}.cell2{line-height:1.25}.cell2>*{display:block}.cell2 s{text-decoration:none;font-size:10.5px;color:#6E747D;display:block}.cell2 b{font-weight:600;color:#E4E7EA}.dot{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:8px;vertical-align:middle}.vlabel{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:5px;font-size:10px;
  font-weight:600;color:#9AA0A8;background:rgba(255,255,255,.05);
  border:1px solid rgba(255,255,255,.14);white-space:nowrap}.tagu{display:inline-block;margin-left:7px;padding:1px 6px;border-radius:999px;font-size:9.5px;
  font-weight:700;color:#FF4D8D;border:1px solid rgba(255,77,141,.45)}.mini{height:5px;border-radius:999px;margin-top:6px;overflow:hidden}.mini i{display:block;height:100%;border-radius:999px;transition:width .25s ease}
.tag{display:inline-block;padding:3px 11px;border-radius:999px;font-size:10.5px;font-weight:700}.v-good{background:var(--studio-select);color:var(--studio-accent)}.v-warn{background:transparent;color:var(--studio-muted);border:1px solid var(--studio-line)}.v-bad{background:transparent;color:#FF6B6B;border:1px solid rgba(255,107,107,.32)}.note{padding:18px 22px;font-size:13px;line-height:1.78}.note.warn{border-left-color:#c38e4d}.note.good{border-left-color:var(--studio-accent)}ul{margin:8px 0 0 19px}li{margin:7px 0;font-size:13px;line-height:1.72}li::marker{color:var(--studio-accent)}code{background:var(--studio-control);border:1px solid var(--studio-line);padding:2px 7px;
  border-radius:6px;font-family:__MONO__;font-size:12.5px;color:var(--studio-text);font-weight:500}details{margin-bottom:12px;overflow:hidden;border-radius:14px;transition:border-color .25s}details:hover{border-color:var(--studio-rule)}summary{cursor:pointer;padding:16px 22px;font-size:13.5px;font-weight:650;color:var(--studio-text);
  list-style:none;display:flex;align-items:center;gap:11px}summary::-webkit-details-marker{display:none}summary:hover{color:#fff}summary .chev{margin-left:auto;color:#767C85;font-size:12px;
  transition:transform .3s cubic-bezier(.22,1,.36,1)}details[open] summary .chev{transform:rotate(90deg);color:#D1FE17}.dbody{padding:0 22px 22px;font-size:13px;line-height:1.78}.dbody>*+*{margin-top:12px}.dbody h3{margin:18px 0 10px}.tw{overflow-x:auto;border-radius:18px}.tw table{min-width:760px}/* 内层滚动容器【不能】用 overscroll-behavior:contain：
   手指/滚轮停在容器上时，Chrome 会把手势吃掉而不传给页面，
   表现为「滑到这里就划不动了」（手机上尤其致命）。 */
.tw.scroll-y{max-height:440px;overflow-y:auto}.tw.tw-main{max-height:min(72vh,640px)}.tw.scroll-y::-webkit-scrollbar{width:10px;height:10px}.tw.scroll-y::-webkit-scrollbar-track{background:rgba(255,255,255,.03);border-radius:6px}.tw.scroll-y::-webkit-scrollbar-thumb{background:rgba(255,255,255,.16);border-radius:6px;
  border:2px solid transparent;background-clip:content-box}.tw.scroll-y::-webkit-scrollbar-thumb:hover{background:rgba(209,254,23,.45);
  background-clip:content-box;border:2px solid transparent}.tw.scroll-y{scrollbar-width:thin;scrollbar-color:rgba(255,255,255,.22) transparent}.tw.scroll-y thead th{position:sticky;top:0;z-index:2;
  background:linear-gradient(180deg,rgba(22,27,24,.98),rgba(16,20,18,.96))}
/* ⚠ 这里原有 input[type=range]{…} 与 input[type=range]::-webkit-slider-thumb{…} 两套规则，
   与 .cqr 完全重复。而属性选择器 input[type=range] 特异性是 (0,1,1)，
   高于类选择器 .cqr 的 (0,1,0) —— 于是 .cqr 里的 width/height/background/拇指尺寸
   被【静默压制】，改了没有任何反应（调手机端滑块时才暴露：改完 height 与 background，
   量出来还是旧值）。滑块现已统一到 .cqr 一套（全站 2 个 range 输入框都带这个类），
   原来的 width:min(320px,62vw) 已并入 .cqr。新增/调整滑块请只改 .cqr。 */
input.nvi{width:110px;background:rgba(255,255,255,.06);
  border:1px solid rgba(255,255,255,.14);border-radius:9px;color:#fff;font-family:__MONO__;
  font-size:14px;font-weight:600;padding:7px 10px;outline:none;letter-spacing:-.02em}input.nvi:focus{border-color:rgba(209,254,23,.55);background:rgba(209,254,23,.07)}.presets{display:inline-flex;gap:5px}
/* 按预算反查 —— 与「按产量反查」互为反向：那个问「要 N 条花多少钱」，
   这个问「有多少钱能做多少条」。 */
.bud{margin-top:13px;padding:13px 15px;border-radius:13px;
  border:1px solid rgba(255,255,255,.10);background:rgba(255,255,255,.028)}
.budrow{display:flex;align-items:center;gap:9px;margin-top:10px;flex-wrap:wrap}
.budlbl{font-size:11.5px;color:#8A9098}
.budn{width:6.4em}
.budout{margin-top:10px;font-size:12.5px;line-height:1.8;color:#A8AEB6}
.budout b{color:#D1FE17;font-weight:700}
/* 首页版：更大更醒目 —— 它是本站最直观的一个入口 */
.budhome{padding:18px 20px;border-radius:15px;border-color:rgba(209,254,23,.18);
  background:rgba(209,254,23,.045)}
.budhome .budrow{gap:11px;margin-top:0}
.budhome .budlbl{font-size:13px}
.budhome .budn{width:7.2em;font-size:15px;padding:5px 9px}
.budseg{margin-left:auto}
.budseg button{padding:7px 13px;font-size:12px}
.budr{width:100%;margin-top:13px;display:block}
.budbig{margin-top:15px;font-size:15px;line-height:1.85;color:#D7DBDF}
.budbig b{font-size:19px;color:#D1FE17;font-weight:800;font-family:__MONO__;white-space:nowrap}
.budtip{margin-top:11px;font-size:11.5px;line-height:1.7;color:#767C85}
.budtip a{color:#9AA85E;text-decoration:none;border-bottom:1px dashed rgba(209,254,23,.35)}
.budtip a:hover{color:#D1FE17}
/* 按项目反查 —— 纯除法：总量 ÷ 工期 = 月产量。不碰出片率。 */
.pj{margin-top:10px;padding:11px 12px;border-radius:11px;
  border:1px dashed rgba(209,254,23,.22);background:rgba(209,254,23,.035)}
.pjh{font-size:12px;font-weight:700;color:#C9CDD2}
/* ── 手机端触控目标 ──
   实测（390×844）本站有 7 个可点元素低于 28px，最小的滑块本体只有 4px 高。
   Apple 建议 44、Google 48；本站控件密集，30px 是收益与不破版的平衡点。 */
@media (max-width:1020px){
  .cqp{min-height:30px;min-width:40px;padding:6px 11px}
  .scopenote a,.budtip a{display:inline-block;padding:6px 1px;margin:-6px 0}
  /* 滑块触控目标已改：不再「只放大拇指」，而是把盒子撑到 32px
     （轨道视觉仍是 4px，靠 background-clip:content-box 保持细线）。
     ⚠ 拇指的放大规则必须写在基础 .cqr 规则【之后】才生效 —— 本块位于基础规则之前，
     放这里等于死代码（曾放过一条 22px，白写）。现统一挪到 ≤820px 块。 */
}
.sgroup.hide{display:none}
.pjh span{font-size:10.5px;font-weight:500;color:#7A8088;margin-left:6px}
.prow{display:flex;align-items:baseline;gap:7px;margin-top:9px;flex-wrap:wrap}
.prow .nval i{font-size:10.5px;color:#7A8088;font-style:normal}
.pjgo{margin-top:9px;width:100%;padding:7px 10px;border-radius:8px;cursor:pointer;
  border:1px solid rgba(209,254,23,.34);background:rgba(209,254,23,.09);color:#D1FE17;
  font-size:11.5px;font-weight:700;font-family:inherit}
.pjgo:hover{background:rgba(209,254,23,.16)}
.pjout{margin-top:8px;font-size:12px;color:#A8AEB6}
.pjout b{color:#D1FE17;font-weight:700}
.pjnote{margin-top:7px;font-size:10.5px;line-height:1.6;color:#6E747C}
.pjnote b{color:#8A9098}
.scopenote{margin-top:12px;font-size:11.5px;line-height:1.7;color:#767C85}
.scopenote b{color:#A8AEB6;font-weight:600}
.scopenote a{color:#9AA85E;text-decoration:none;border-bottom:1px dashed rgba(209,254,23,.35)}
.scopenote a:hover{color:#D1FE17}
/* 产量数值可直接输入 —— 预设只留三个，其余靠手输，避免按钮堆一排 */
.nval{display:inline-flex;align-items:baseline;gap:3px}
.nval i{font-style:normal;font-size:11px;color:#7A8088}
.nvi{width:5.4em;text-align:right;background:rgba(255,255,255,.06);
  border:1px solid rgba(255,255,255,.16);border-radius:6px;color:#D1FE17;
  font:inherit;font-size:13px;font-weight:700;padding:2px 6px;
  font-variant-numeric:tabular-nums;-moz-appearance:textfield}
.nvi::-webkit-outer-spin-button,.nvi::-webkit-inner-spin-button{-webkit-appearance:none;margin:0}
.nvi:focus{outline:none;border-color:rgba(209,254,23,.55);background:rgba(209,254,23,.07)}.cqr{-webkit-appearance:none;appearance:none;width:min(320px,62vw);height:32px;padding:14px 0;border-radius:999px;
  /* ⚠ 原先是 height:4px + 12% 白。深色底上那条轨道几乎看不见、也几乎拖不到：
     元素盒只有 4px，手指能命中的只有那 4px，而拇指却有 28px 悬在上面 ——
     看着是个按钮，实际是个针尖。改成：盒子撑到 32px（合格触控目标），
     背景用 background-clip:content-box 只画中间那 4px 内容盒（视觉仍是细线），
     轨道提到 22% 白让它在黑底上真的看得见。background-clip 必须写在 background 之后。 */
  outline:none;background:rgba(255,255,255,.22);background-clip:content-box;cursor:pointer}.cqr::-webkit-slider-thumb{-webkit-appearance:none;width:19px;height:19px;border-radius:50%;
  background:#D1FE17;border:3px solid #000;cursor:pointer;
  transition:transform .2s cubic-bezier(.22,1,.36,1)}.cqr::-webkit-slider-thumb:hover{transform:scale(1.12)}.cqr::-moz-range-thumb{width:19px;height:19px;border-radius:50%;background:#D1FE17;
  border:3px solid #000;cursor:pointer}.cqp{background:transparent;border:1px solid rgba(255,255,255,.16);color:#9AA0A8;
  font-family:__MONO__;font-size:11px;font-weight:600;padding:4px 9px;border-radius:999px;
  cursor:pointer;transition:color .2s,border-color .2s,background .2s}.cqp:hover{color:#fff;border-color:rgba(255,255,255,.36)}.cqp.on{color:#0B0B0B;background:#D1FE17;border-color:#D1FE17;font-weight:700}/* ══ 应用式布局：左栏选项 + 右主区（参照 arena.ai 的结构）══
   目的是「一进来就是控件与数据」，不再用长文档铺陈。 */
.app{display:flex;gap:26px;align-items:flex-start;
  max-width:1420px;margin:0 auto;padding:26px 26px 0}.side{flex:0 0 236px;position:sticky;top:calc(var(--navh) + 14px);
  display:flex;flex-direction:column;gap:20px;padding-right:2px;
  max-height:calc(100vh - var(--navh) - 30px);overflow-y:auto;
  scrollbar-width:thin;scrollbar-color:rgba(255,255,255,.16) transparent}.side::-webkit-scrollbar{width:6px}.side::-webkit-scrollbar-thumb{background:rgba(255,255,255,.16);border-radius:6px}.sgroup{display:flex;flex-direction:column;gap:9px}.sgt{display:flex;align-items:center;gap:8px;font-size:10.5px;font-weight:700;
  letter-spacing:.12em;text-transform:uppercase;color:#6E747C}.sgchip{margin-left:auto;font-family:__MONO__;font-size:10px;letter-spacing:0;
  text-transform:none;color:#8A9098;padding:2px 7px;border-radius:999px;
  background:rgba(255,255,255,.05);white-space:nowrap}.segv{display:flex;flex-direction:column;gap:3px}.segv button{-webkit-appearance:none;appearance:none;border:1px solid transparent;
  background:transparent;color:#9AA0A8;font-family:inherit;font-size:13px;font-weight:600;
  text-align:left;padding:9px 12px;border-radius:10px;cursor:pointer;line-height:1.25;
  transition:background .16s,color .16s,border-color .16s}.segv button s{display:block;font-size:10.5px;font-weight:400;text-decoration:none;
  color:#6E747C;margin-top:2px}.segv button:hover{background:rgba(255,255,255,.045);color:#D7DBDF}.segv button.on{background:rgba(209,254,23,.10);border-color:rgba(209,254,23,.34);color:#D1FE17}.segv button.on s{color:#9AA85E}.segv.segk{flex-direction:row;gap:3px}.segv.segk button{flex:1;text-align:center;padding:9px 5px;font-size:12px}.side .cqr{width:100%}.srow{display:flex;align-items:baseline;gap:9px;margin-top:7px;flex-wrap:wrap}/* ⚠ 侧栏很窄：产量输入框 + 单位 + 时长挤一行会断开（「条/」与「月」分两行）。
   允许换行并锁住各自不断行，时长整体落到第二行。 */
.nval{white-space:nowrap}
.srow>#ndur,#ndur{white-space:nowrap}.pf{display:flex;flex-wrap:wrap;gap:5px}.pfb{display:inline-flex;align-items:center;gap:6px;padding:6px 10px;border-radius:9px;
  border:1px solid rgba(255,255,255,.10);background:rgba(255,255,255,.03);
  color:#8A9098;font-family:inherit;font-size:11.5px;font-weight:600;cursor:pointer;
  transition:color .16s,border-color .16s,background .16s}.pfb i{width:6px;height:6px;border-radius:50%;opacity:.4;flex:0 0 auto}.pfb.on{color:#E4E7EA;border-color:rgba(255,255,255,.24);background:rgba(255,255,255,.06)}.pfb.on i{opacity:1}.mainv{flex:1;min-width:0;display:flex;flex-direction:column;gap:18px}
/* ⚠ flex 子项默认 min-width:auto —— 里面的表格有 min-width:760px，
   会把整个主区撑到 760px，导致窄屏横向溢出（#all 视图侥幸没事，
   因为它的 .tw-main 恰好带了 min-width:0）。这条兜住所有视图。 */
.mainv>*{min-width:0}
.tw{min-width:0}.vhead h1{font-family:__DISP__;font-size:clamp(20px,2.4vw,29px);font-weight:700;
  letter-spacing:-.03em;line-height:1.22;color:#fff;margin:0}.vhead h1 em{font-style:normal;color:#D1FE17}.vmeta{display:flex;flex-wrap:wrap;gap:8px 20px;margin-top:11px;font-size:11.5px;
  line-height:1.75;color:#7A8088}
.vsub{font-size:12.5px;line-height:1.75;color:#8A9098;margin-top:9px;max-width:720px}

/* ── 术语提示 ──
   术语用词一字不改，只给一个出口。虚线提示「这里可以点」。
   桌面：悬停出浮层（data-s 由 JS 从词典注入，避免 HTML 里重复塞长文案）
   手机：点击就地展开（没有 hover，必须单独做） */
.tm{border-bottom:1px dashed rgba(255,255,255,.34);cursor:help;position:relative;
  transition:color .16s,border-color .16s}
.tm:hover{color:#D1FE17;border-bottom-color:rgba(209,254,23,.7)}
/* ⚠ 悬浮提示用 position:fixed 的独立浮层，不用 ::after。
   绝对定位的提示框即使 visibility:hidden 也会撑大可滚动区域 ——
   实测窄屏下把 body.scrollWidth 顶到 467（视口 390）。
   fixed 元素不参与滚动区域计算，绕开这个问题。 */
.tip{position:fixed;z-index:60;max-width:min(300px,74vw);pointer-events:none;
  padding:9px 11px;border-radius:10px;font-size:11.5px;line-height:1.7;
  color:#C9CDD2;background:#14161A;border:1px solid rgba(255,255,255,.16);
  box-shadow:0 10px 28px rgba(0,0,0,.6);opacity:0;transition:opacity .16s}
.tip.on{opacity:1}
/* 手机端展开块：整行铺满，不跟着文字换行跑 */
/* ⚠ 硬约束到视口宽度：展开块可能被插在表格单元格等很宽的容器里，
   只用 max-width:100% 会跟着父容器一起超出屏幕（实测 467px / 视口 390）。 */
.tmx{display:none;box-sizing:border-box;max-width:calc(100vw - 30px);
  overflow-wrap:anywhere;margin:10px 0 4px;padding:12px 13px;border-radius:12px;
  background:rgba(209,254,23,.05);border:1px solid rgba(209,254,23,.22);
  font-size:12px;line-height:1.8;color:#B9BEC4;white-space:normal}
.tmx.on{display:block}
.tmx b{color:#D1FE17;font-weight:600}
/* ── 新人引导弹窗 ── */
.ibody{overflow:hidden}
#intro{position:fixed;inset:0;z-index:80;display:none;align-items:center;justify-content:center;
  padding:22px;background:rgba(4,5,6,.76)}
#intro.on{display:flex}
.icard{width:100%;max-width:466px;background:#101215;border-radius:20px;
  border:1px solid rgba(255,255,255,.13);box-shadow:0 24px 70px rgba(0,0,0,.7);
  padding:26px 26px 20px;position:relative;max-height:86vh;overflow-y:auto}
.ix{position:absolute;right:16px;top:16px;width:32px;height:32px;border-radius:9px;
  border:1px solid rgba(255,255,255,.13);background:rgba(255,255,255,.05);
  color:#C9CDD2;font-size:13px;line-height:1;cursor:pointer;font-family:inherit;
  display:flex;align-items:center;justify-content:center}
.ix:hover{background:rgba(255,255,255,.11)}
.ieyebrow{font-family:__MONO__;font-size:12px;letter-spacing:.05em;color:var(--studio-muted)}
.is{display:none}
.is.on{display:block}
.is h2{font-size:19px;line-height:1.5;color:var(--studio-ink);font-weight:650;margin:12px 0 0;
  letter-spacing:-.01em}
.is p{font-size:13px;line-height:1.85;color:#A8AEB5;margin:13px 0 0}
.is ul{margin:14px 0 0;padding:0;list-style:none;display:flex;flex-direction:column;gap:11px}
.is li{font-size:13px;line-height:1.8;color:#A8AEB5;padding-left:19px;position:relative}
.is li::before{content:"";position:absolute;left:0;top:9px;width:6px;height:6px;
  border-radius:2px;background:#D1FE17}
.is li b{color:#E4E7EA;font-weight:600}
.ifoot{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:24px;
  padding-top:17px;border-top:1px solid rgba(255,255,255,.09)}
.idots{display:flex;gap:6px}
.idot{width:6px;height:6px;border-radius:4px;background:rgba(255,255,255,.2);
  transition:background .2s,width .2s}
.idot.on{background:#D1FE17;width:16px}
.ibtns{display:flex;gap:9px;margin-left:auto}
.ibtn{-webkit-appearance:none;appearance:none;cursor:pointer;font-family:inherit;
  font-size:13px;padding:9px 17px;border-radius:10px;line-height:1;
  border:1px solid rgba(255,255,255,.14);background:transparent;color:#C9CDD2}
.ibtn:hover{background:rgba(255,255,255,.07)}
.ibtn.pri{background:#D1FE17;color:#0B0B0D;border-color:#D1FE17;font-weight:600}
.ibtn.pri:hover{background:#c7f000}
@media (max-width:520px){
  #intro{padding:14px;align-items:flex-end}
  .icard{max-width:none;border-radius:20px 20px 16px 16px;padding:22px 18px 16px}
  .is h2{font-size:17px}
}
.glist{display:flex;flex-direction:column;gap:0;border-top:1px solid rgba(255,255,255,.08)}
.gterm{padding:20px 2px;border-bottom:1px solid rgba(255,255,255,.08);scroll-margin-top:76px}
.gterm:target{background:rgba(209,254,23,.05)}
.gs{font-size:13px;color:#C9CDD2;line-height:1.75;margin-top:6px}
.gl{font-size:12.5px;color:#8A9098;line-height:1.85;margin-top:9px;max-width:860px}
.tmx a{color:#D1FE17}.vmeta b{color:#C9CDD2;font-weight:600}/* KPI 条三套（年/季/月），同一时刻只显示当前周期那套 */
/* ── 首访阅读路径条：常驻、可关 ──
   弹窗是「主动讲一次」，这条是「一直在那儿」—— 互不替代。 */
.guide{display:flex;flex-wrap:wrap;align-items:center;gap:9px 20px;
  margin:0 0 16px;padding:12px 15px;border-radius:14px;
  background:rgba(209,254,23,.045);border:1px solid rgba(209,254,23,.2);
  font-size:12.5px;line-height:1.7;color:#A8AEB5}
.guide .g-lead{color:#D1FE17;font-weight:600}
.guide .g-step{white-space:nowrap}
.guide .g-link{color:#A8AEB5;border-bottom:1px dashed rgba(255,255,255,.3);text-decoration:none}
.guide .g-link:hover{color:#D1FE17}
.guide .g-x{margin-left:auto;-webkit-appearance:none;appearance:none;cursor:pointer;
  font-family:inherit;font-size:11.5px;padding:5px 11px;border-radius:8px;
  border:1px solid rgba(255,255,255,.16);background:transparent;color:#8A9098;white-space:nowrap}
.guide .g-x:hover{background:rgba(255,255,255,.07);color:#C9CDD2}
.kbar{display:none;gap:10px;grid-template-columns:repeat(auto-fit,minmax(148px,1fr))}
.kbar.on{display:grid}.kb{padding:9px 11px;border-radius:13px;background:rgba(255,255,255,.035);
  border:1px solid rgba(255,255,255,.085)}.kb.hi{border-color:rgba(209,254,23,.3);background:rgba(209,254,23,.055)}/* ⚠ 必须用 > 限定直接子元素 —— 否则 .kb b 会命中说明文字里嵌的 <b>，
   把它变成 display:block + 22px，说明被顶成三行、超出卡片。 */
.kb>s{display:block;font-size:9.5px;line-height:1.25;font-weight:700;letter-spacing:.075em;text-transform:uppercase;
  color:#6E747C;text-decoration:none}.kb>b{display:block;font-family:__MONO__;font-size:17px;line-height:1.15;font-weight:700;
  letter-spacing:-.03em;color:#EDEFF2;margin-top:3px}.kb.hi>b{color:#D1FE17}.kb em b{font-weight:600}.kb>em{display:block;font-style:normal;font-size:10px;line-height:1.4;color:#8A9098;margin-top:2px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kb b .u{font-family:__SANS__;font-size:11px;font-weight:600;font-style:normal;
  color:#8A9098;margin-left:2px;letter-spacing:0}.vnote{font-size:11px;line-height:1.75;color:#6E747C;padding:11px 14px;border-radius:12px;
  background:rgba(255,255,255,.022);border:1px solid rgba(255,255,255,.06)}.vnote b{color:#9AA0A8}
.crow:hover{background:rgba(255,255,255,.05)}
/* 产能不足：降饱和 + 降透明度，一眼可分辨；鼠标悬停恢复以便查看细节 */
.pt tbody tr.out,.crow.out{opacity:.38;filter:grayscale(.75)}
.pt tbody tr.out:hover,.crow.out:hover{opacity:.72;filter:grayscale(.35)}
/* ── 帕累托散点：横轴＝该周期实付（对数）、纵轴＝每月可生成 ──
   用途是回答「花多少钱买到多少产能」——这是本站在「单价」之外唯一有意义的权衡轴。
   对角线上的点＝不被任何其他档位支配（更便宜且更能做）的档位，即帕累托前沿。 */
/* ⚠ hero 的内容（meta 行）在 1440 视口下会撑到 1514px，导致整页横向溢出 ——
   这是首页原有缺陷，加散点后被冒烟测试抓出来。overflow-x:clip 不产生滚动容器，
   只裁掉溢出，不影响 sticky；配合 meta 允许换行双保险。 */
.wrap>.pareto{margin-top:34px}
.pareto{display:flex;flex-direction:column;gap:10px;padding:16px;border-radius:18px;
  background:rgba(255,255,255,.024);border:1px solid rgba(255,255,255,.075)}
.phd b{display:block;font-size:14px;color:#E4E7EA}
.phd span{display:block;font-size:11.5px;color:#7A8088;line-height:1.7;margin-top:5px}
.phd i{font-style:normal;color:#D1FE17}
.pplot{position:relative;height:340px;border-radius:12px;
  background:
    repeating-linear-gradient(to right,rgba(255,255,255,.05) 0 1px,transparent 1px 10%),
    repeating-linear-gradient(to bottom,rgba(255,255,255,.05) 0 1px,transparent 1px 25%),
    rgba(0,0,0,.25)}
/* .pline 已移除（连线机制取消）—— 散点只靠点本身表达 */
/* 右上角标：轴已反转成「右上最好」，这里再明确钉一句，免得读者自己推断 */
.pcorner{position:absolute;right:9px;top:8px;z-index:1;font-size:10.5px;letter-spacing:.04em;
  color:rgba(209,254,23,.55);pointer-events:none;user-select:none}
.pp{position:absolute;transform:translate(-50%,50%);cursor:default;z-index:2}
.pp:hover{z-index:9}
.pp i{width:19px;height:19px;display:block}
/* 用户裁定：点不做高亮 —— 点本来就不可点，给 lime 环会让用户以为能点。
   信息全部交给连线表达。 */
/* 排名行悬停 → 散点对应点放大；散点悬停 → 排名行高亮。双向联动。 */
.pp.hl i{outline:2px solid #D1FE17;outline-offset:2px;opacity:1}
.crow.hl{background:rgba(209,254,23,.07);border-color:rgba(209,254,23,.3)}
.pp.rk1 i{border-width:2px;border-color:rgba(209,254,23,.55)}
.pp:hover i{opacity:1}
.pp.rk1 i{border-color:rgba(209,254,23,.6)}
/* 连线要足够醒目：它是这张图唯一的信息载体 */
.pline path{stroke-width:2}
.pp b{position:absolute;left:50%;bottom:20px;transform:translateX(-50%);white-space:nowrap;
  display:none;padding:5px 9px;border-radius:8px;font-size:11px;font-weight:600;
  background:rgba(10,11,13,.97);border:1px solid rgba(255,255,255,.16);color:#EDEFF2;
  box-shadow:0 8px 22px rgba(0,0,0,.6);z-index:9}
.pp b s{display:block;text-decoration:none;font-weight:400;color:#8A9098;margin-top:2px}
.pp:hover b{display:block}
.pfoot{display:flex;justify-content:space-between;font-family:__MONO__;font-size:10.5px;color:#6E747C}
.crk{font-family:__MONO__;font-size:12px;font-weight:700;color:#6E747C;text-align:right}
.crk.top3{color:#D1FE17}
/* 字母标：品牌色底 + 深色首字母。字号按三种壳尺寸分别给 */
.lg-mono{display:flex;align-items:center;justify-content:center;font-style:normal;
  font-weight:800;color:#0B0B0D;background-size:auto}
.clogo.lg-mono{font-size:13px}
.pfbi.lg-mono{font-size:9px}
.plgo.lg-mono{font-size:9px}
.clogo,.pfbi,.plgo{display:inline-block;flex:0 0 auto}
.clogo{width:26px;height:26px}
.pfbi{width:19px;height:19px}
.plgo{width:19px;height:19px;vertical-align:-2px;margin-right:7px}
.plc{display:inline-flex}
.cbar{height:9px;border-radius:5px;overflow:hidden}
.cbar i{display:block;height:100%;border-radius:5px;transition:width .35s cubic-bezier(.22,1,.36,1)}
.combo-note{display:block;margin-top:4px;font-size:10.5px;color:#8A9098}
.reco{display:flex;flex-direction:column;gap:10px;padding:14px 15px;border-radius:16px;
  background:rgba(209,254,23,.045);border:1px solid rgba(209,254,23,.2)}
.recot{font-size:13px;font-weight:700;color:#D1FE17}
.recot span{display:block;font-size:11px;font-weight:400;color:#8A9098;margin-top:4px}
/* 顶部 tab 条：手机端常驻可见（PC 端用侧栏，故隐藏）—— 学 arena.ai */
.tabs{display:none}
/* ⚠ 不要给 .vmeta span 加 display:inline-flex —— flex 容器会裁掉纯文本节点
   首尾的空白，导致「数据时点」与「2026-09-21」直接贴在一起（用户报的重叠感）。
   图标对齐用 vertical-align 处理即可。 */
.vmeta svg{vertical-align:-2px;margin-right:5px;color:#5A6069;flex:0 0 auto}
.vpanel{display:none;flex-direction:column;gap:14px}.vpanel.on{display:flex}.vptitle{font-size:14px;font-weight:700;color:#E4E7EA}.vptitle span{display:block;font-size:11.5px;font-weight:400;color:#7A8088;margin-top:4px}/* 周期三选一：整块预渲染，只切可见性 */
.pt{display:none}.pt.on{display:block}/* ── 结论芯片行（替代三张大卡，降低文字密度）── */
.chips{display:flex;gap:10px;flex-wrap:wrap}.chip{display:inline-flex;align-items:baseline;gap:9px;padding:10px 15px;border-radius:12px;
  background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.09);
  font-family:__MONO__;font-size:15px;font-weight:700;color:#EDEFF2;letter-spacing:-.02em}.chip b{font-family:inherit;font-size:10.5px;font-weight:700;letter-spacing:.09em;color:#D1FE17}.chip s{font-family:__SANS__;font-size:11.5px;font-weight:400;text-decoration:none;color:#8A9098}/* 计算器里的极简折叠块：不占视觉重量，只承载口径说明 */
details.tiny{margin:12px 0 0;background:transparent;border:0;box-shadow:none}details.tiny summary{padding:6px 0;font-size:11.5px;font-weight:600;color:#6E747C}details.tiny summary:hover{color:#C9CDD2}details.tiny .dbody{padding:8px 0 0;font-size:12px;color:#8A9098}.combo-plus{color:#5A6069;margin:0 5px;font-weight:700}.sub{color:#767C85;font-size:12px;line-height:1.7}.mono{font-family:__MONO__}

@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}.mini i,.cbar i{transition:none}}
@media print{body{background:#fff!important;color:#000!important;padding:0}body::before,body::after{display:none!important}.note, details, .nav, table{
    -webkit-backdrop-filter:none!important;backdrop-filter:none!important;
    box-shadow:none!important;background:#fff!important}.nav{position:static!important}.brand .bw b, .menu a, h1, h2, h3, td, th, li{color:#000!important}.tw{overflow:visible!important}.tw table{min-width:0!important}details:not([open]) .dbody{display:block!important}
}
@media (max-width:820px){.promo{font-size:11.5px;padding:9px 14px;gap:9px}.nav .inner{padding:10px 15px;gap:11px;flex-wrap:wrap}
  /* ⚠ 原先这里是 .nav .spec{display:none} —— 手机端把「测试口径」整个藏掉，
     用户因此不知道数字是在什么条件下测的。而数据里写明：
     该口径「是本次对比成立的唯一前提」—— 它不是补充信息，是结论的一部分。
     改为换行独占一行，始终可见；不做引导/弹窗（那是把关键前提延迟交付）。 */
  .nav .spec{margin-left:0;flex:1 1 100%;order:9;font-size:11px;line-height:1.5;
    padding-top:7px;margin-top:2px;border-top:1px solid rgba(255,255,255,.08)}
  .wrap{padding:0 15px}section{margin-top:44px}h2{font-size:17.5px}
  /* 滑块拇指放大到 24px（+3px 黑边 = 30px 触控目标）。
     ⚠ 必须落在这里：本块在基础 .cqr 规则之后，同权重靠顺序决胜；
       放到前面的媒体查询里会被基础规则盖掉，等于没写。 */
  .cqr::-webkit-slider-thumb{width:24px;height:24px}
  .cqr::-moz-range-thumb{width:24px;height:24px}.note, table, details{border-radius:15px}td,th{padding:7px 11px}summary{padding:14px 17px;font-size:13px}.dbody{padding:0 17px 18px}
  /* ── 反查表：套用与「全部档位排名」同一套卡片节奏 ──
     5 列在手机上必然横滑；上一版做成「标签在上、值在下」的纵向大卡，占太高、看着散。
     用户要求跟排名卡一样大小，故复用同一套：1fr + auto 两列、11px 内边距、圆角 13。 */
  .tw-rec{padding:2px 0 0}
  .tw-rec table,.tw-rec tbody{display:block;width:auto;min-width:0}
  .tw-rec thead{display:none}
  /* ── 反查卡：与「全部档位排名」用【完全一致】的网格（auto 1fr auto × 2 行）──
     上一版排成 3 行，手机上 123px vs 排名卡 85px，高出 45%，看着散。
     排名卡的信息量并不比它少，差别只在排版：2 行就够。 */
  .tw-rec tbody tr{display:grid;grid-template-columns:auto 1fr auto;align-items:baseline;
    gap:3px 9px;margin-bottom:8px;padding:11px 13px;border-radius:13px;
    border:1px solid rgba(255,255,255,.1);
    background:linear-gradient(158deg,rgba(255,255,255,.05),rgba(0,0,0,.28))}
  .tw-rec tbody td{border:0;padding:0;white-space:normal;background:none!important;
    display:block;text-align:left!important;min-width:0}
  .tw-rec tbody td::before{display:none}
  /* 第 1 行：方案类型 | 档位组合 | 该周期支出（大字，右） */
  .tw-rec tbody td:nth-child(1){grid-area:1/1;font-size:13px;font-weight:600;color:#fff;
    white-space:nowrap}
  .tw-rec tbody td:nth-child(1) .sub{display:inline;margin-left:6px;font-size:10px;
    color:#6E747C;font-weight:400}
  /* ⚠ 两个把卡片顶高的元凶：
     ① 方案类型里有个 <br> —— 强制两行，把第 1 行从 22px 撑到 44px
     ② 「合计产能」的 .sub 被全局 .sub{display:block} 变成块级，产能格也变两行 */
  .tw-rec tbody td br{display:none}
  .tw-rec tbody td .sub{display:inline;margin-left:5px}
  /* 手机端宽度紧张：「档位组合」标签占约 48px，会让方案名被截成「● 即梦...」——
     而方案名正是这一行最该读到的信息（买哪个）。故手机端去掉该标签，
     名称本身自带圆点标识，不需要额外前缀。 */
  .tw-rec tbody td:nth-child(2)::before{content:none}
  /* 手机端让方案类型那一格可换行 —— 它原为 nowrap，把「单一账号最省 1个平台·1个账号」
     整条撑到 169px，挤得方案名（1fr）只剩 101px，被截成「即梦 高级会员…」。
     允许换行后该格回落到约 80px，方案名有 200px 可用。 */
  /* ⚠ 光设 white-space:normal 没用 —— 首列是 auto 轨道，会取 max-content。
     必须给单元格本身加上限，轨道才会跟着收（169px → 104px），
     把腾出的宽度让给方案名（1fr）。 */
  .tw-rec tbody td:nth-child(1){white-space:normal;max-width:118px}
  /* 让副行独立成行 —— 否则会在大约「1 个」处断开成「1 个 / 平台」，很难看 */
  .tw-rec tbody td:nth-child(1) .sub{display:block;margin-left:0;line-height:1.5}
  /* 组合订阅那行的档位组合要列 2-3 个平台名，硬截断会丢掉「买了什么」——
     用户明确要求「第二张可以做多一些保证内容」。故第二张允许换行、卡片随之变高；
     第一张仍保持单行，两张高度不同是刻意的。 */
  .tw-rec tbody tr:nth-child(2) td:nth-child(2){white-space:normal;line-height:1.55}
  .tw-rec tbody td:nth-child(2){grid-area:1/2;font-size:10.5px;color:#9AA0A8;min-width:0;
    overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .tw-rec tbody td:nth-child(2)::before{content:"档位组合 ";color:#5A6069;display:inline}
  .tw-rec tbody td:nth-child(3){grid-area:1/3;text-align:right!important;white-space:nowrap;
    font-size:15px;color:#fff}
  /* 第 2 行：产能 | 单条成本 */
  .tw-rec tbody td:nth-child(4){grid-area:2/1/2/3;font-size:10.5px;color:#7A8088;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .tw-rec tbody td:nth-child(4)::before{content:"产能 ";color:#5A6069;display:inline}
  .tw-rec tbody td:nth-child(5){grid-area:2/3;text-align:right!important;font-size:10.5px;
    color:#7A8088;white-space:nowrap}
  .tw-rec tbody td:nth-child(5)::before{content:"单条 ";color:#5A6069;display:inline}
  .tw-rec tbody td .combo-note{display:inline;margin-left:6px;font-size:10px;color:#6E747C}.cqr{width:100%}/* ── 主表改卡片形态（竖屏）──────────────────────────────────
     44 行 x 7 列在 390px 宽下要横向拖很远才能读完一行，这是数据密度决定的，
     压缩列宽解决不了。改为每档一张竖排卡片：首行「名次 平台 档位」，
     下面四行「标签 — 数值」，上下滑即可。 */
  /* 特异性必须 ≥ .tw.scroll-y(0,2,0)，否则 overflow-y:auto 赢，
   卡片形态下容器仍被当作滚动容器 → 手势被它吃掉、整页滑不动。 */
  .tw.scroll-y.tw-main{max-height:none;overflow:visible}.tw-main table{min-width:0!important}.tw-main{min-width:0;background:transparent;border:0;box-shadow:none;border-radius:0;
    overflow:visible}.tw-main thead{display:none}
  /* ── 手机端卡片：压成「两行 + 一条刻度」，对齐 arena.ai 的手机行高（约 110px）──
     上一版每张卡 7 行、约 270px，44 张就是 11,900px（16 屏），滑到崩溃。
     现在：第 1 行＝名次 / 平台 / 档位 / 单条成本，第 2 行＝实付 · 产能 · 元每秒。 */
  .tw-main tbody tr{display:grid;grid-template-columns:auto auto 1fr auto;
    align-items:baseline;gap:3px 8px;
    margin-bottom:8px;padding:11px 13px;border-radius:13px;
    border:1px solid rgba(255,255,255,.1);
    background:linear-gradient(158deg,rgba(255,255,255,.05),rgba(0,0,0,.28))}
  .tw-main tbody tr.top{border-color:rgba(209,254,23,.42);box-shadow:inset 3px 0 0 #D1FE17}
  .tw-main tbody td{border:0;padding:0;white-space:normal;background:none!important;
    position:static;display:block}
  .tw-main tbody td::before{display:none}
  /* 第 1 行 */
  .tw-main tbody td:nth-child(1){grid-area:1/1;font-size:12px;text-align:left}
  .tw-main tbody td:nth-child(1) b{font-size:12.5px}
  .tw-main tbody td:nth-child(1) s{font-size:9.5px;margin-left:3px}
  .tw-main tbody td:nth-child(2){grid-area:1/2;font-weight:600;color:#fff;font-size:13px;
    white-space:nowrap}
  .tw-main tbody td:nth-child(3){grid-area:1/3;color:#9AA0A8;font-size:12px;min-width:0;
    overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .tw-main tbody td:nth-child(6){grid-area:1/4;text-align:right;white-space:nowrap}
  .tw-main tbody td:nth-child(6) .nm,.tw-main tbody td:nth-child(6) .strong{font-size:14px}
  .tw-main tbody td:nth-child(6) s{display:block;font-size:9.5px;color:#6E747C;margin-top:1px;
    white-space:nowrap}
  .tw-main tbody td:nth-child(6) .mini{display:none}
  /* 第 2 行：三项小字并排，各自带极简前缀 */
  .tw-main tbody td:nth-child(4){grid-area:2/1/2/3;color:#7A8088;font-size:10.5px;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .tw-main tbody td:nth-child(5){grid-area:2/3;color:#7A8088;font-size:10.5px;white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis}
  .tw-main tbody td:nth-child(7){grid-area:2/4;color:#7A8088;font-size:10.5px;text-align:right;
    white-space:nowrap}
  .tw-main tbody td:nth-child(4)::before{content:"实付 ";color:#5A6069;display:inline}
  .tw-main tbody td:nth-child(5)::before{content:"产能 ";color:#5A6069;display:inline}
  .tw-main tbody td:nth-child(7)::before{content:none}
  .tw-main tbody td:nth-child(4) b,.tw-main tbody td:nth-child(5) b,
  .tw-main tbody td:nth-child(7) b{display:inline;font-size:11.5px;font-weight:600;color:#B9BEC4}
  .tw-main tbody td:nth-child(4) s,.tw-main tbody td:nth-child(5) s,
  .tw-main tbody td:nth-child(7) s{display:none}

}
/* ── 窄屏：左栏改为【底部抽屉】+ 底部摘要条 ──
   上一版把侧栏做成「吸顶横向滚动条」，实测失败：吸顶块挡住内容，
   月产量与平台筛选被挤出视野、用户根本找不到。
   移动端的正确形态是「底部条 + 弹层」：不占首屏、信息一个不少、可发现。 */
.mobar,.scrim,.nburger,.ndrop,.sheet-hd{display:none}
@media (max-width:1020px){
  /* ⚠ 必须显式 stretch：桌面端 .app 是 flex-start，窄屏转纵向后
     align-items:flex-start 会让交叉轴（横向）按内容宽度定尺寸，
     主区被里面的 760px 表格撑到 760px → 整页横向溢出。 */
  .app{flex-direction:column;align-items:stretch;gap:15px;padding:16px 15px 0}
  .side{position:fixed;left:0;right:0;bottom:0;top:auto;z-index:60;width:auto;
    max-height:78vh;overflow-y:auto;flex-direction:column;flex-wrap:nowrap;gap:17px;
    /* ⚠ will-change 里【去掉 max-height】：它是个会触发 layout 的属性，
       强行提升为合成层后，再叠加 overflow-y:auto + border-radius，
       浏览器会在合成层上做裁剪 —— 实测过「抽屉内容画到面板顶边之外」
       （用户手机端截图：抽屉内的「功能」行副标签跑到抽屉外侧，
       连「调整筛选」标题都被压在下面）。只保留 transform。
       另外 contain:paint 是【硬保证】：无论合成层怎么切，后代一律不出框。 */
    contain:paint;will-change:transform;
    /* ⚠ 顶部内边距必须为 0，顶部留白改由 .sheet-hd 自己吃 —— 原因见 .sheet-hd 的注释 */
    padding:0 18px calc(20px + env(safe-area-inset-bottom,0px));
    border-radius:20px 20px 0 0;background:#0A0B0D;
    border:1px solid rgba(255,255,255,.12);border-bottom:0;
    box-shadow:0 -18px 44px rgba(0,0,0,.62);
    transform:translateY(103%);visibility:hidden;
    transition:transform .34s cubic-bezier(.22,1,.36,1),max-height .34s cubic-bezier(.22,1,.36,1),
      visibility .34s}
  /* 半开（默认）与全开：只差一个 max-height，内容超出时组件内滚动，不会有够不着的内容 */
  .side.open{transform:none;visibility:visible;max-height:78vh}
  .side.peek{max-height:42vh}
  /* 拖动中关掉过渡 —— 有过渡就会「追手指」，手感发飘 */
  .side.dragging{transition:none!important}
  /* 抽屉头：把手给「可下滑」的暗示，✕ 给明确的关闭出口。
     ⚠ 这里同时承担【覆盖滚动内容】的职责，两个细节缺一不可：
       ① .side 的顶部内边距必须为 0，顶部留白移到本元素上；
          否则 sticky 的 top:0 会钉在【内容盒】顶部，容器顶部那段内边距
          会把滚上来的内容露出来 —— 实测 360×640 展开+滚到底时，
          「会员周期」组标题会画到面板顶边之上，连把手和「调整筛选」都被压下去
          （用户报的「划上去就穿模」就是这个）。顶部内边距归零后，
          本元素的盒顶 = 面板顶边 = 滚动视口顶边，top:0 才真正贴到面板边。
       ② 负左右外边距 + 自带顶部圆角，让不透明底色铺满整个面板宽度，
          否则左右各 18px 的内边距带上仍会露出滚上来的内容。 */
  .sheet-hd{display:flex;align-items:center;justify-content:space-between;
    position:sticky;top:0;z-index:3;background:#0A0B0D;
    margin:0 -18px;border-radius:20px 20px 0 0;
    padding:20px 20px 12px;border-bottom:1px solid rgba(255,255,255,.09);
    cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none}
  .sheet-hd:active{cursor:grabbing}
  .sheet-hd .grab{position:absolute;left:50%;top:7px;transform:translateX(-50%);
    width:38px;height:4px;border-radius:2px;background:rgba(255,255,255,.26)}
  .sheet-hd b{font-size:14px;color:#E4E7EA}
  .sheet-x{-webkit-appearance:none;appearance:none;cursor:pointer;
    width:34px;height:34px;border-radius:10px;font-size:14px;line-height:1;
    border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.05);
    color:#C9CDD2;font-family:inherit;
    display:flex;align-items:center;justify-content:center}
  .sheet-x:active{background:rgba(255,255,255,.12)}
  .sgroup{flex:1 0 auto}
  .segv{flex-direction:row;gap:3px}
  .segv button{flex:1;text-align:center;padding:9px 5px;font-size:12px}
  .segv button s{display:block;font-size:10px}
  .side .cqr{width:100%}
  .mobar{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:50;
    align-items:center;gap:12px;
    padding:11px 15px calc(11px + env(safe-area-inset-bottom,0px));
    background:rgba(10,11,13,.93);-webkit-backdrop-filter:blur(16px);backdrop-filter:blur(16px);
    border-top:1px solid rgba(255,255,255,.1);
    /* 抽屉打开时把底部条推走。为什么必须动它：底部条 z=50 在抽屉(60)之下，
       抽屉滑上来时顶边会从 y=864 一路扫过底部条所在的 782–844 区间，
       两层的边缘会实时相撞（用户报的「穿模」有一半来自这里）。
       打开后它本来就被抽屉完全盖住、点不到，推走是纯收益。 */
    transition:transform .3s cubic-bezier(.22,1,.36,1),opacity .3s}
  body.sheet-on .mobar{transform:translateY(115%);opacity:0;pointer-events:none}
  .mosum{flex:1;min-width:0;font-size:11.5px;color:#9AA0A8;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  /* 用户反馈「调整」不显眼、不知道里面藏着控件 —— 改成实心亮色 + 图标 + 动效 */
  .mobar{padding:10px 14px calc(10px + env(safe-area-inset-bottom,0px));
    background:rgba(16,17,20,.97);border-top:1px solid rgba(209,254,23,.22);
    box-shadow:0 -10px 26px rgba(0,0,0,.5)}
  .mobar button{-webkit-appearance:none;appearance:none;flex:0 0 auto;cursor:pointer;
    display:flex;align-items:center;gap:7px;
    border:0;background:#D1FE17;color:#0B0B0B;
    font-family:inherit;font-size:13.5px;font-weight:800;letter-spacing:-.01em;
    padding:11px 18px;border-radius:12px;
    box-shadow:0 0 0 0 rgba(209,254,23,.55);animation:mopulse 2.4s ease-out 1.2s 2}
  @keyframes mopulse{
    0%{box-shadow:0 0 0 0 rgba(209,254,23,.5)}
    70%{box-shadow:0 0 0 10px rgba(209,254,23,0)}
    100%{box-shadow:0 0 0 0 rgba(209,254,23,0)}}
  .mobar button svg{flex:0 0 auto}
  .mosum{color:#C9CDD2}
  .mosum em{font-style:normal;color:#8A9098}
  .scrim{display:block;position:fixed;inset:0;z-index:55;background:rgba(0,0,0,.55);
    opacity:0;visibility:hidden;transition:opacity .28s,visibility .28s}
  .scrim.open{opacity:1;visibility:visible}
  /* 顶部横滚 tab：导航常驻可见，比藏进抽屉好找（对齐 arena.ai 的手机结构） */
  .tabs{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;
    margin:-4px 0 0;padding-bottom:2px}
  .tabs::-webkit-scrollbar{display:none}
  .tabs button{-webkit-appearance:none;appearance:none;flex:0 0 auto;cursor:pointer;
    border:1px solid rgba(255,255,255,.11);background:rgba(255,255,255,.035);
    color:#9AA0A8;font-family:inherit;font-size:13px;font-weight:600;
    padding:9px 15px;border-radius:11px;white-space:nowrap;text-align:left}
  .tabs button s{display:block;font-size:10px;font-weight:400;text-decoration:none;
    color:#6E747C;margin-top:2px}
  .tabs button.on{background:#D1FE17;border-color:#D1FE17;color:#0B0B0B}
  .tabs button.on s{color:rgba(11,11,11,.62)}
  #sgView{display:none}
  /* 排名条窄屏：名称一行，条子通栏第二行 */
  .crk{grid-area:1/1}
  .clogo{grid-area:1/2;width:23px;height:23px}
  /* 手机端保持「随页面滚动」—— 嵌套滚动容器会吃掉手势 */
  .pplot{height:260px}
  .pp i{width:15px;height:15px}
  .pf{max-width:none}
  /* promo 在手机端压到一行：长句与日期 chip 都隐去（日期在下方 vmeta 里已有） */
  .pmore,.promo .tag2{display:none}
  .promo{padding:9px 15px;font-size:11px;gap:0}
  /* 窄屏导航：横向菜单改汉堡 —— 硬裁/横滚都不是好体验 */
  .nav .menu{display:none}
  .nburger{display:flex;flex-direction:column;justify-content:center;gap:4px;
    width:38px;height:38px;padding:0 9px;margin-left:auto;cursor:pointer;
    border:1px solid rgba(255,255,255,.14);border-radius:11px;
    background:rgba(255,255,255,.045)}
  .nburger i{display:block;height:1.5px;border-radius:2px;background:#D7DBDF}
  .ndrop{position:absolute;left:12px;right:12px;top:calc(100% + 6px);z-index:45;
    padding:8px;border-radius:15px;background:rgba(10,11,13,.97);
    border:1px solid rgba(255,255,255,.13);box-shadow:0 18px 42px rgba(0,0,0,.6);
    -webkit-backdrop-filter:blur(18px);backdrop-filter:blur(18px)}
  .nav.open .ndrop{display:block}
  .ndrop nav{display:flex;flex-direction:column}
  .ndrop a{display:flex;align-items:center;gap:8px;padding:13px;border-radius:10px;
    text-decoration:none;color:#C9CDD2;font-size:14px;font-weight:600}
  .ndrop a+a{box-shadow:inset 0 1px 0 rgba(255,255,255,.07)}
  .ndrop a.active{color:#D1FE17;background:rgba(209,254,23,.09)}
}
@media (max-width:612px){
  /* ── KPI 条：成本页与全清单页的顶部结论卡。
     竖排两列会吃掉 1.5 屏，用户滚到反查与表格之前就以为「页面到头了」，
     反馈「点进去不知道下面还有表格」。改成横向滑动的一行，高度固定。 */
  .kbar.on{display:flex;overflow-x:auto;overscroll-behavior-x:auto;gap:10px;
    scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch;
    margin:0 -15px;padding:2px 15px 6px;scrollbar-width:none}
  .kbar.on::-webkit-scrollbar{display:none}
  .kbar.on>.kb{flex:0 0 62%;min-width:0;scroll-snap-align:start}
  .kb>b{font-size:18px}
  .side{gap:14px}
}
"""

JS = r"""
/* 标记脚本可用：纯 CSS 的渐进增强据此启用（无 JS 时不会降级成空条） */
document.documentElement.classList.add('js');

/* ── 吸顶偏移实测：导航高度随视口/文案换行变化，写死会错位 ── */
(function(){
  function sync(){
    var n = document.querySelector('.nav'), s = document.querySelector('.subnav');
    var st = document.documentElement.style;
    if(n) st.setProperty('--navh', n.offsetHeight + 'px');
    if(s) st.setProperty('--subh', s.offsetHeight + 'px');
  }
  sync();
  window.addEventListener('resize', sync, {passive:true});
  window.addEventListener('orientationchange', sync, {passive:true});
  if(document.fonts && document.fonts.ready) document.fonts.ready.then(sync);
})();

/* ── 子导航高亮 ──
   判定必须用【视口坐标】(getBoundingClientRect)，不能混用 offsetTop 与 scrollY：
   offsetTop 相对 offsetParent（.wrap 位于 hero 之下），与 scrollY 不同坐标系，
   混用会把判定整体推后一个 hero 的高度，表现为「点 A 却高亮 A 的下一个」。 */
(function(){
  var links = Array.prototype.slice.call(document.querySelectorAll('.subnav a[href^="#"]'));
  if(!links.length) return;
  var map = links.map(function(a){ return {a:a, el:document.querySelector(a.getAttribute('href'))}; })
                 .filter(function(x){ return x.el; })
                 .sort(function(p,q){ return p.el.offsetTop - q.el.offsetTop; });  /* 仅定序 */
  var last = -1;
  function stickPx(){
    var cs = getComputedStyle(document.documentElement);
    return (parseFloat(cs.getPropertyValue('--navh')) || 57)
         + (parseFloat(cs.getPropertyValue('--subh')) || 50) + 24;
  }
  function upd(){
    var off = stickPx(), idx = 0;
    for(var i=0;i<map.length;i++){
      if(map[i].el.getBoundingClientRect().top - off <= 0) idx = i;
    }
    if(window.innerHeight + window.scrollY >= document.body.scrollHeight - 4) idx = map.length - 1;
    if(idx === last) return;
    last = idx;
    links.forEach(function(a){ a.classList.remove('active'); });
    if(map[idx]) map[idx].a.classList.add('active');
  }
  var t = null;
  window.addEventListener('scroll', function(){
    if(t) return; t = requestAnimationFrame(function(){ upd(); t = null; });
  }, {passive:true});
  upd();
})();

/* ── 子导航点击即时高亮 ── */
document.addEventListener('DOMContentLoaded', function(){
  Array.prototype.forEach.call(document.querySelectorAll('.subnav a[href^="#"]'), function(a){
    a.addEventListener('click', function(){
      Array.prototype.forEach.call(document.querySelectorAll('.subnav a'), function(x){
        x.classList.remove('active');
      });
      a.classList.add('active');
    });
  });
});

/* ══════════ 阅读路径条：可关闭，记住选择 ══════════ */
(function(){
  var el = document.getElementById('guide');
  if(!el) return;
  var KEY = 'caliber.guide.v1';
  function hide(){ el.style.display = 'none'; }
  var off = false;
  try{ off = localStorage.getItem(KEY) === '0'; }catch(e){ off = false; }
  if(off){ hide(); return; }
  var x = document.getElementById('guideX');
  if(x) x.addEventListener('click', function(){
    hide();
    try{ localStorage.setItem(KEY, '0'); }catch(e){}
  });
  /* 页脚「新手引导」同时恢复路径条 —— 与弹窗共用一个入口，行为更一致 */
  var again = document.getElementById('introAgain');
  if(again) again.addEventListener('click', function(){
    try{ localStorage.removeItem(KEY); }catch(e){}
    el.style.display = '';
  });
})();

/* ══════════ 全站通用：新人引导弹窗 ══════════
   只在首次访问出现；第 1 步就有 ✕，不强迫看完；页脚有入口可随时重看。 */
(function(){
  var el = document.getElementById('intro');
  if(!el) return;
  var KEY = 'caliber.intro.v1';
  var slides = el.querySelectorAll('.is');
  var dots = el.querySelectorAll('.idot');
  var prev = el.querySelector('.iprev');
  var next = el.querySelector('.inext');
  var x = el.querySelector('.ix');
  var i = 0;
  var returnFocus;

  function show(n){
    i = Math.max(0, Math.min(slides.length - 1, n));
    Array.prototype.forEach.call(slides, function(s2, k){ s2.classList.toggle('on', k === i); });
    Array.prototype.forEach.call(dots, function(d, k){ d.classList.toggle('on', k <= i); });
    prev.style.visibility = i ? 'visible' : 'hidden';
    next.textContent = (i === slides.length - 1) ? '开始看' : '下一步';
    if (!i && document.activeElement === prev) next.focus();
  }
  function close(){
    el.classList.remove('on');
    document.body.classList.remove('ibody');
    try{ localStorage.setItem(KEY, '1'); }catch(e){}
    if (returnFocus instanceof HTMLElement) returnFocus.focus({preventScroll:true});
  }
  function open(){
    if (el.classList.contains('on')) return;
    returnFocus = document.activeElement;
    el.classList.add('on');
    /* ⚠ 只在弹窗打开期间锁滚动，关闭立刻解除 —— 本项目有过「忘了解锁、页面滑不动」的事故 */
    document.body.classList.add('ibody');
    show(0);
    x.focus({preventScroll:true});
  }

  prev.addEventListener('click', function(){ show(i - 1); });
  next.addEventListener('click', function(){
    if(i === slides.length - 1){ close(); } else { show(i + 1); }
  });
  x.addEventListener('click', close);
  el.addEventListener('click', function(e){ if(e.target === el) close(); });
  document.addEventListener('keydown', function(e){
    if(!el.classList.contains('on')) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      close();
    }
    if (e.key === 'Tab') {
      const first = x;
      const last = next;
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
    if(e.key === 'ArrowRight') next.click();
    if(e.key === 'ArrowLeft' && i) prev.click();
  });

  var again = document.getElementById('introAgain');
  if(again) again.addEventListener('click', function(e){ e.preventDefault(); open(); });

  var seen = false;
  try{ seen = !!localStorage.getItem(KEY); }catch(e){ seen = true; }  /* 存不了就别弹，别每次都打扰 */
  if(!seen && !document.querySelector('[data-skip-intro]')) setTimeout(open, 700);
})();

/* ══════════ 全站通用：术语提示 ══════════
   词典只注入一次，提示内容由 JS 填进 data-s（避免每个术语在 HTML 里重复一遍长文案）。 */
var GLOS = __GLOS__;
(function(){
  var els = document.querySelectorAll('.tm');
  if(!els.length) return;
  var tip = document.createElement('div');
  tip.className = 'tip';
  document.body.appendChild(tip);
  Array.prototype.forEach.call(els, function(el){
    var x = GLOS[el.dataset.t];
    if(!x) return;
    /* 桌面：悬停出 fixed 浮层。位置按术语的视口坐标算，靠近右／下边缘时自动翻转。 */
    el.addEventListener('mouseenter', function(){
      var r = el.getBoundingClientRect();
      tip.textContent = x.s;
      tip.classList.add('on');
      var tw = tip.offsetWidth, th = tip.offsetHeight, vw = window.innerWidth, vh = window.innerHeight;
      var left = Math.min(Math.max(8, r.left), vw - tw - 8);
      var top = r.bottom + 7;
      if(top + th > vh - 8) top = r.top - th - 7;
      tip.style.left = left + 'px';
      tip.style.top = Math.max(8, top) + 'px';
    });
    el.addEventListener('mouseleave', function(){ tip.classList.remove('on'); });
    el.addEventListener('click', function(e){
      e.preventDefault();
      /* 手机端点开——就地展开全文，不跳页。同时只保留一个展开块，避免页面被撑乱 */
      var box = el.nextElementSibling;
      var mine = box && box.classList.contains('tmx');
      Array.prototype.forEach.call(document.querySelectorAll('.tmx.on'), function(b){
        b.classList.remove('on');
        if(b.previousElementSibling) b.previousElementSibling.classList.remove('on');
      });
      if(mine){ return; }
      var d = document.createElement('div');
      d.className = 'tmx on';
      d.innerHTML = '<b>' + x.t + '</b>　' + x.l
        + '<br><a href="glossary.html#' + el.dataset.t + '">术语表里还有 ' + Object.keys(GLOS).length + ' 条 ›</a>';
      el.parentNode.insertBefore(d, el.nextSibling);
    });
  });
})();

/* ── 窄屏汉堡菜单：点开 / 点外收起 ──
   ⚠ 必须留在【基础 JS】里，且全站只能有一份。
   按钮由共享的 nav() 组件渲染，四页都有；此前这段写在 COST_JS 内，而 cost_js=False 的
   首页与排行榜页根本不注入该块 → 这两页「有按钮、没监听」，手机上点了完全不动。
   又因按钮只在窄屏显示（桌面 display:none），桌面端测试连按钮都看不见，
   两个因素叠加，使这个缺口在所有桌面断言里都是隐形的。
   注：重复绑定同样致命 —— 两份监听各 toggle 一次＝互相抵消，表现仍是「点了没反应」。 */
(function(){
  var nv = document.querySelector('.nav'), nbg = document.getElementById('nBurger');
  if(!nv || !nbg) return;
  const groups = nv.querySelectorAll('.nav-group');
  function closeMobileMenu(){
    nv.classList.remove('open');
    nbg.setAttribute('aria-expanded', 'false');
  }
  nbg.addEventListener('click', function(e){
    e.stopPropagation();
    var open = nv.classList.toggle('open');
    nbg.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  document.addEventListener('click', function(e){
    if(nv.classList.contains('open') && !nv.contains(e.target)) closeMobileMenu();
    for(const group of groups){
      if(!group.contains(e.target) || e.target.closest('a')) group.open = false;
    }
  });
  nv.addEventListener('focusout', function(e){
    if(!e.relatedTarget) return;
    if(nv.classList.contains('open') && !nv.contains(e.relatedTarget)) closeMobileMenu();
    for(const group of groups){
      if(group.open && group.contains(e.target) && !group.contains(e.relatedTarget)) group.open = false;
    }
  });
  document.addEventListener('keydown', function(e){
    if(e.key !== 'Escape') return;
    const group = nv.querySelector('.nav-group[open]');
    if(group){
      group.open = false;
      group.querySelector('summary').focus();
    }
    if(nv.classList.contains('open')){
      closeMobileMenu();
      nbg.focus();
    }
  });
})();
__COST__
"""

COST_JS = r"""
/* ══════════════════════════════════════════════════════════════
   成本页：总投入产出（月产量滑块 + 单条产出价值 → ROI）
   外加「全档位对比」按该产量的年支出重排（排名格副行直接显示该产量下的年支出）
   ══════════════════════════════════════════════════════════════ */
var PLANS = __PLANS__;
var PT_N = __PTN__;         /* 每个周期各有几档可比 */
var DEFK = '__DEFK__';      /* 默认周期：与 Python 侧 PERIODS[0] 同源 */
var SECC = __SECCLIP__;     /* 单条时长（秒），与 Python 侧同源 */
var MAX_STACK = __MAX_STACK__;          /* 同档最多叠加份数 */
var CQ_LOCK = false, CQ_LAST = null;
var PK = 'm';               /* 当前周期：默认月付（顺序第一项） */

/* ── 产能口径：'m' 每月 ｜ 'p' 整个周期 ──
   只是【显示口径】，比较逻辑不变：年付「每年 360 条」就是「每月 30 条」。
   用户要的是「买了季付，这 3 个月一共能做多少」，但必须保留按每月看的选项。 */
var CAPU = 'm';
var CAPMONTHS = {m: 1, q: 3, y: 12};
var CAPWORD = {m: '月', q: '季', y: '年'};
function taskMinutes(tasks){ return tasks * SECC / 60; }
function minuteTasks(minutes){ return Math.ceil(minutes * 60 / SECC); }
function capMul(k){ return CAPU === 'p' ? CAPMONTHS[k] : 1; }
function capUnit(k){ return CAPU === 'p' ? '分钟/' + CAPWORD[k] : '分钟/月'; }
function capShow(k, v, d){ return taskMinutes(v * capMul(k)).toFixed(d === undefined ? 1 : d) + ' ' + capUnit(k); }
function capForRow(row, k){
  var td = row.querySelector('[data-total-clips]');
  return taskMinutes(capChanged(k) ? Number(td.dataset.totalClips) : Number(td.dataset.cap)) + ' ' + capUnit(k);
}
function accountCap(k, monthly, total){
  return taskMinutes(capChanged(k) ? total : monthly) + ' ' + capUnit(k);
}
function capLab(k){ return CAPU === 'p' ? '每' + CAPWORD[k] + '可生成' : '每月可生成'; }
/* 需求值也要换到同一口径，否则「最多 554 条」与「不够 30」没法对读 */
function reqShow(k, N){ return taskMinutes(N * capMul(k)) + ' ' + capUnit(k); }
/* 该周期在当前口径下，显示是否真的变了。
   月付的「整个周期」就是一个自然月（乘数＝1）—— 此时两种口径**数学上完全等价**，
   输出必须与「每月」逐字符相同，否则点了会有反应。
   用户明确要求：月付点「整个周期」应无反应；季付有变化，点回「每月」要复原。 */
function capChanged(k){ return CAPU === 'p' && CAPMONTHS[k] !== 1; }

/* 把页面上所有「产能」显示切到当前口径。
   改的是显示，不动任何排序/结论 —— 两种口径下排名完全一致。 */
function applyCap(){
  var k = PK;
  /* 主表：产能格数值 + 该列标签 */
  Array.prototype.forEach.call(document.querySelectorAll('.pt.on td[data-cap]'), function(td){
    var v = parseFloat(td.getAttribute('data-cap'));
    td.setAttribute('data-l', capLab(k));
    var b = td.querySelector('b');
    var count = capChanged(k) ? Number(td.dataset.totalClips) : v;
    if(b) b.textContent = taskMinutes(count) + ' 分钟';
    var credits = td.querySelector('[data-month-credits]');
    if(credits) credits.textContent = (Number(credits.dataset.monthCredits) * capMul(k)).toLocaleString('zh-CN') + ' 积分 · ' + count + ' 条';
  });
  Array.prototype.forEach.call(document.querySelectorAll('.pt.on th [data-caph]'), function(el){
    el.textContent = capLab(k);
  });
  /* 主表「单账号最多 X 条·不够 N」也必须同口径，否则与产能列对不上 */
  /* ⚠ 属性挂在 <s> 上，不是 <td> 上 —— 写 td[data-capmax] 一个都选不到。
     ⚠⚠ 必须【整句重建】而不是原地 replace：
        早先的写法是 t.replace(/单账号最多 [\d.]+ 条/, '单账号最多 X ' + capUnit(k))，
        正则没吃掉旧单位后缀、新值又带上单位 —— 每切一次追加一次，
        变成「单账号最多 30.8 条月月月月 · 不够 100」，文本只增不减，
        表格被撑宽（用户报的「无限放大放宽」）。
        现在从 data-capmax 的原始数值 + 当前 N 重新造句，天然幂等。 */
  var _n = readN();
  Array.prototype.forEach.call(document.querySelectorAll('.pt.on [data-capmax]'), function(el){
    if(el.textContent.indexOf('单账号最多') < 0) return;   /* 「该产量」行与此口径无关 */
    el.textContent = '单账号最多 ' + capForRow(el.closest('tr'), k) + ' · 目标 ' + reqShow(k, _n);
  });
  /* KPI：「30 条/月 · 最省」这类标签 */
  Array.prototype.forEach.call(document.querySelectorAll('.kbar [data-n]'), function(el){
    var n = el.getAttribute('data-n');
    el.textContent = (capChanged(k) ? '本周期 ' : '') + reqShow(k, n) + ' · 最省';
  });
  /* 侧栏开关的高亮与提示 */
  Array.prototype.forEach.call(document.querySelectorAll('#capSeg button, #capSeg2 button'), function(b){
    b.classList.toggle('on', b.getAttribute('data-cap') === CAPU);
  });
  Array.prototype.forEach.call(document.querySelectorAll('#capSeg, #capSeg2'), function(seg){
    var hint = seg.parentNode.querySelector('.sgchip');
    if(hint) hint.textContent = CAPU === 'p' ? '整个周期' : '每月';
  });
  syncSlider(true);        /* 口径变了 → 单位与量程跟着变，并回写当前值 */
  /* 三周期页的产能指标名与数值都要随口径变。
     ⚠ 跟【三周期页自己的周期】CT.k，不是成本页的 PK。 */
  CM.cap.lb = capLab(CT.k);
  var _cn = document.getElementById('cycNow');
  if(_cn) _cn.textContent = CM[CT.m].lb + ' \u00b7 ' + PERLB[CT.k] + ' \u00b7 '
    + (CT.o === 'best' ? '最优在前' : '最差在前');
  if(document.getElementById('chart')) {
    renderChart();
    renderPareto();
  }
  renderBudget();          /* 预算反查按周期算，换周期必须重算 */
  renderRec(null, true);   /* 反查卡的产能格走它自己的渲染路径，强制重画 */
}
var CV = 'all';             /* 当前视图：all 全档位对比 / buy 我该买哪个 / period 周期对照 */

/* ── 移动端底部摘要条：让用户不打开抽屉也知道当前看的是哪一套 ── */
var VIEW_LBL = {all: '全档位对比', period: '先别急着下单'};
var PER_LBL = {y: '年付', q: '季付', m: '月付'};
function updateMoSum(){
  var el = document.getElementById('moSum');
  if(!el) return;
  /* 三周期全清单页的摘要口径不同 */
  if(document.getElementById('chart')){
    var cn = document.querySelectorAll('#cycPlat .pfb.on').length;
    var ctot = document.querySelectorAll('#cycPlat .pfb').length;
    el.textContent = CM[CT.m].lb + ' \u00b7 ' + PERLB[CT.k] + ' \u00b7 '
      + (CT.o === 'best' ? '最优在前' : '最差在前') + ' \u00b7 ' + cn + '/' + ctot + ' 平台';
    return;
  }
  var on = document.querySelectorAll('#platFilter .pfb.on').length;
  var tot = document.querySelectorAll('#platFilter .pfb').length;
  el.textContent = VIEW_LBL[CV] + ' · ' + PER_LBL[PK] + ' · ' + reqShow(PK, readN()) + ' · ' + on + '/' + tot + ' 平台';
}

/* ── 周期切换 ──
   三张表整块预渲染，切换只改可见性与当前生效的价/量，不做单元格级重写。
   不可用（如 Higgsfield 无季付）的档位把 price 置 Infinity、mCap 置 0，
   needOf 与 bestCombo 的既有判断会自动跳过它们，无需改算法。 */
function activePt(){ return document.querySelector('.pt.on'); }
function activeTb(){ var el = activePt(); return el ? el.querySelector('tbody') : null; }
function activeTable(){ var el = activePt(); return el ? el.querySelector('table') : null; }

function applyPeriod(K){
  PK = K;
  for(var i = 0; i < PLANS.length; i++){
    var p = PLANS[i], v = p.pc[K];
    p.price = (v == null) ? Infinity : v;
    p.mCap = (p.cp[K] == null) ? 0 : p.cp[K];
  }
  document.body.dataset.p = K;
  Array.prototype.forEach.call(document.querySelectorAll('.pt'), function(el){
    el.classList.toggle('on', el.dataset.pt === K);
  });
  /* ⚠ 这里曾写 `.seg button`，但类名早已改成 .segv ——
     选择器不匹配 → 表格切了、绿色框却一直停在年付上（用户报的 bug）。
     周期按钮只有一处（#segA），直接用 id 最不容易再踩。 */
  Array.prototype.forEach.call(document.querySelectorAll('#segA button'), function(b){
    b.classList.toggle('on', b.dataset.k === K);
  });
  ['segchipA'].forEach(function(id){
    var el = document.getElementById(id);
    if(el) el.textContent = PT_N[K] + ' 档';
  });
  /* KPI 条也随周期变 —— 不同周期的「最优档」并不是同一个档位 */
  Array.prototype.forEach.call(document.querySelectorAll('.kbar'), function(el){
    el.classList.toggle('on', el.dataset.kbar === K);
  });
  CQ_LAST = null;
  applyPlatFilter();      /* 换表后重新套用平台筛选 */
  /* ⚠ 换周期后必须重刷产能口径 —— 否则主表仍按月付的单位显示，
     而反查卡走自己的渲染路径已经换了单位，两处会不一致。 */
  applyCap();
  updateMoSum();
  renderRec(); rerank();
}

/* ── 查看方式切换：三块面板互斥显示 ──
   合并原先的「01 我该买哪个 / 02 周期怎么选 / 03 全档位对比」——
   它们是同一份数据的三种读法，不该各占一屏。 */
function applyView(V){
  CV = V;
  updateMoSum();
  Array.prototype.forEach.call(document.querySelectorAll('.vpanel'), function(el){
    el.classList.toggle('on', el.dataset.view === V);
  });
  Array.prototype.forEach.call(document.querySelectorAll('[data-seg="view"] button'), function(b){
    b.classList.toggle('on', b.dataset.v === V);
  });
  if(V === 'all'){ applyPlatFilter(); rerank(); }
}

/* ── 平台筛选：隐藏未选中的平台行（三张周期表同步）── */
function applyPlatFilter(){
  var btns = document.querySelectorAll('#platFilter .pfb');
  if(!btns.length) return;
  var on = {}, n = 0;
  Array.prototype.forEach.call(btns, function(b){
    if(b.classList.contains('on')){ on[b.dataset.p] = 1; n++; }
  });
  var el = document.getElementById('platN');
  if(el) el.textContent = n + '/' + btns.length;
  updateMoSum();
  Array.prototype.forEach.call(document.querySelectorAll('.pt'), function(wrap){
    var first = true;
    Array.prototype.forEach.call(wrap.querySelectorAll('tbody tr'), function(tr){
      var show = !!on[tr.dataset.plat];
      tr.style.display = show ? '' : 'none';
      if(show){ tr.classList.remove('top'); if(first){ tr.classList.add('top'); first = false; } }
    });
  });
}

/* 单滑块：左栏 #tgt 是唯一的产量来源，两个视图共用它 */
function linkN(N, src){
  var a = document.getElementById('tgt');
  if(a && a !== src) a.value = nToSlider(N);
}

/* 规范量：目标【月产量】。全站比较逻辑一律以它为准 ——
   无论滑块当前是什么单位，最终都折算回月产量，排名结果与口径无关。 */
var NMON = 30;

/* ⚠ readN() 必须是【纯读】。
   早先它顺带把滑块值写回 NMON —— 切周期时 applyPeriod 的中间环节会用
   「新周期的乘数」去读「旧周期的滑块值」，把规范量污染
   （年付 360 条/年 被当成 360 条/季 读 → NMON 从 30 漂到 36）。
   NMON 现在只由滑块的 input 事件更新一处。 */
function readN(){ return NMON; }

/* 滑块上的值 → 目标月产量。滑块单位随口径变：
   整周期·年付 输入的 1680 条/年 即 140 条/月。 */
function sliderToN(raw){
  return Math.max(1, Math.min(200, minuteTasks(raw / capMul(PK))));
}
function nToSlider(N){ return taskMinutes(N * capMul(PK)); }

/* 按当前口径刷新滑块的单位、量程与读数显示。
   ⚠ 量程必须跟着变：年付周期口径要能滑到 200×12＝2400 条/年，
     否则滑块物理上到不了用户想表达的量。 */
function syncSlider(setValue){
  var sl = document.getElementById('tgt');
  if(!sl) return;
  var m = capMul(PK), v = nToSlider(NMON);
  sl.max = nToSlider(200);
  /* 步长＝乘数：月产量必须是整数，若步长仍为 1，季付下拖到 140 会被
     折成 47 条/月再显示成 141 条/季 —— 用户拖到哪就跳一格。
     ⚠ min 必须同时设为 0：step 是【相对 min】的增量，
       min=1 + step=12 的合法值是 1,13,25…，360 不合法会被吸附成 361。 */
  sl.min = nToSlider(1);
  sl.step = nToSlider(1);
  /* 拖动中只改量程与文字，不回写 value —— 否则取整会让滑块跳
     （raw 430 / 乘数 12 → NMON 36 → 回写 432）。只在口径或周期切换时回写。 */
  if(setValue) sl.value = v;
  var nv = document.getElementById('nv');
  if(nv && document.activeElement !== nv) nv.value = v;   /* 正在输入时不要抢焦点改值 */
  var nu = document.getElementById('nU');
  if(nu) nu.textContent = capUnit(PK);
  if(nv) nv.max = nToSlider(200);
  var nd = document.getElementById('ndur');
  if(nd){
    nd.textContent = (NMON * m) + ' 条 × ' + SECC + ' 秒 · ' + v + ' 分钟';
  }
  var nl = document.getElementById('nLbl');
  if(nl) nl.textContent = m > 1 ? '周期生成时长' : '月生成时长';
  /* 预设按钮的值同样按口径换算，并标出当前选中项 */
  Array.prototype.forEach.call(document.querySelectorAll('#presets .cqp'), function(b){
    var n = parseInt(b.dataset.n, 10);
    b.textContent = nToSlider(n) + ' 分钟';
    b.classList.toggle('on', n === NMON);
  });
}

/* 单账号口径：1 个账号 = 1 个档位，产能不够就是做不到（不允许同档多份）。
   「同档多份」本质上就是多账号，属于组合订阅的范畴，不能混进单档排名。 */
function soloOf(cap, price, N){
  return (cap > 0 && cap >= N) ? {n: 1, total: price} : null;
}

/* 每个积分档最多取 MAX_STACK 份。降序更新且保存不可变的前驱，防止重复使用同一份额度。 */
function bestCombo(N){
  N = Math.max(1, Math.min(200, Math.ceil(N)));
  const dp = new Array(N+1);
  dp[0] = {fen:0};
  for(const plan of PLANS){
    if(plan.mCap < 1 || !Number.isFinite(plan.price)) continue;
    const fen = Math.round(plan.price*100);
    for(let copy=0; copy<MAX_STACK; copy++){
      for(let from=N-1; from>=0; from--){
        const prev = dp[from];
        if(!prev) continue;
        const to = Math.min(N, from+plan.mCap);
        const sum = prev.fen+fen;
        if(!dp[to] || sum < dp[to].fen) dp[to] = {fen:sum, plan, prev};
      }
    }
  }
  if(!dp[N]) return null;
  const counts = new Map();
  let cap = 0;
  for(let node=dp[N];node.plan;node=node.prev){
    counts.set(node.plan, (counts.get(node.plan) || 0)+1);
    cap += node.plan.mCap;
  }
  const items = Array.from(counts, ([p,n])=>({p,n})).sort((a,b)=>b.p.mCap-a.p.mCap);
  return {items, total:dp[N].fen/100, cap};
}

function comboLabel(b){
  if(!b) return '—';
  var parts = [], acct = 0, plats = {};
  for(var i=0;i<b.items.length;i++){
    var it = b.items[i];
    acct += it.n;
    plats[it.p.plat] = 1;
    parts.push('<span class="dot" style="background:' + it.p.color + '"></span>' +
               it.p.plat + ' ' + it.p.tier + (it.p.label ? ' · ' + it.p.label : '') + (it.n > 1 ? ' \u00d7 ' + it.n + ' 个账号' : ''));
  }
  var np = 0; for(var k in plats) np++;
  /* 「说明白」＝必须写出：共几个账号、跨几个平台。否则读者不知道 ×2 是同平台两个号还是两个平台。 */
  return parts.join('<span class="combo-plus">+</span>')
       + '<span class="combo-note">共 ' + acct + ' 个账号 · ' + np + ' 个平台</span>';
}

function priceRatio(pay, units){ return Math.round(pay * 100) / (units * 100); }
function fixedCost(v){ return v.toLocaleString('zh-CN', {minimumFractionDigits:2, maximumFractionDigits:2, useGrouping:false}); }
function money(v, cur){ return (cur === 'USD' ? '$' : '\u00a5') + Math.round(v).toLocaleString(); }

/* ── 主渲染 ── */
/* ── 按项目反查 ──
   纯除法：月产量 = ceil(总量 ÷ 工期)。**不做出片率换算** ——
   那是用户自己的判断（见术语表「本站算什么、不算什么」）。
   界面上写明「填需生成条数」，避免被当成成片条数。 */
function projectNeed(){
  var nEl = document.getElementById('pjN'), mEl = document.getElementById('pjM');
  var out = document.getElementById('pjOut');
  if(!nEl || !mEl) return null;
  var n = nEl.valueAsNumber, m = mEl.valueAsNumber;
  if(!nEl.validity.valid || !mEl.validity.valid){
    if(out) out.textContent = '请填写有效的生成分钟数和工期';
    return null;
  }
  var need = Math.max(1, minuteTasks(n / m));
  var clamp = need > 200;
  if(out) out.innerHTML = '= <b>' + taskMinutes(clamp ? 200 : need) + ' 分钟/月</b>'
    + '（' + n + ' 分钟 ÷ ' + m + ' 个月，按整次任务取整' + (clamp ? '，进阶反查上限 ' + taskMinutes(200) + ' 分钟/月' : '') + '）';
  return Math.min(200, need);
}

/* ── 按预算反查 ──
   与 renderRec（月产量 → 最省）互为反向：给定预算，找该周期内能买到的最大产能。
   附带「再加多少钱能跳档」—— 实测预算曲线非单调（¥500 与 ¥1,000 买到同样产能），
   跨不过门槛就白花钱，这件事用户自己看不出来。 */
/* ── 侧栏功能分区：排名 / 反查 ──
   两个功能区各取所需，不必共用同一套筛选。标记为 both 的组
   （会员周期、产能口径、月产量）两个区都要用，切换时不隐藏。 */
var MO = 'rank';
function applyMo(){
  var seg = document.getElementById('moSeg');
  if(!seg) return;
  Array.prototype.forEach.call(seg.querySelectorAll('button'), function(b){
    b.classList.toggle('on', b.getAttribute('data-mo') === MO);
  });
  var chip = document.getElementById('moChip');
  if(chip) chip.textContent = MO === 'rank' ? '排名' : '反查';
  Array.prototype.forEach.call(document.querySelectorAll('.side .sgroup[data-mo]'), function(g){
    var m = g.getAttribute('data-mo');
    g.classList.toggle('hide', m !== 'both' && m !== MO);
  });
}

/* 预算滑块用【对数刻度】：滑块 0–1000 映射到 ¥300–¥50,000。
   线性刻度实测不行 —— 上限要覆盖到 ¥49,000（Tapnow 高价档），
   而主力预算区间 ¥500–3,000 只占 6% 行程（约 24px），根本拖不准。
   对数下同一区间占到约 30%，且高价段仍然够得着。 */
var BUD_MIN = 300, BUD_MAX = 50000;
/* 滑块最左一格 = ¥0（彩蛋档），其余 1..1000 走对数映射到 ¥300–¥50,000。
   为什么让 0 独占一格：对数映射里 log(0) 无定义，而原实现把滑块下界钳到 ¥300 ——
   那样「0 元」只能用键盘敲出来，这个彩蛋基本没人会发现。 */
function budFromSlider(v){ v = +v; if(!(v > 0)) return 0;
  return Math.max(BUD_MIN, Math.round(BUD_MIN * Math.pow(BUD_MAX / BUD_MIN, v / 1000) / 100) * 100); }
function sliderFromBud(b){
  /* 返回 0 只代表「¥0 那一格」；真实预算一律落在 1..1000，否则会跟彩蛋档撞位 */
  b = +b; if(!(b > 0)) return 0;
  b = Math.min(BUD_MAX, Math.max(BUD_MIN, b));
  return Math.max(1, Math.round(1000 * Math.log(b / BUD_MIN) / Math.log(BUD_MAX / BUD_MIN)));
}

/* 首页的预算反查有自己的周期状态（首页没有全局周期切换）。
   ⚠ 默认必须与主站 DEFK 一致（月付）—— 曾有用户从首页点进来发现是年付开头。 */
var HPK = DEFK;

/* 通用：把预算结果算进指定元素。成本页与首页各一份实例。 */
function budgetCalc(inp, out, unitEl, k){
  if(!out || !inp) return;
  var mo = CAPMONTHS[k], kz = {y:'年付',q:'季付',m:'月付'}[k];
  /* ⚠ 预算反查的单位跟【周期】走，不跟产能口径走 ——
     capUnit() 在「每月」口径下对季付/年付也返回「条/月」，会把 273 条/季
     写成「273 条/月」，差 3 倍。预算天然是按周期算的。 */
  var u = '分钟/' + CAPWORD[k];
  if(unitEl) unitEl.textContent = '（按' + kz + '计算）';
  var b = inp.valueAsNumber;
  if (!inp.validity.valid) {
    out.textContent = '请输入 0 至 1,000,000 元的预算，最多保留两位小数。';
    return;
  }
  if (!Number.isFinite(b)) b = 0;

  if(b === 0){
    out.textContent = '输入预算，查看所选周期能买到的会员档位。';
    return;
  }

  var priced = PLANS.filter(function(p){ return p.pc[k] != null && p.cp[k] > 0; });
  var afford = priced.filter(function(p){ return p.pc[k] <= b; });
  if(!afford.length){
    var floor = priced.reduce(function(a, c){ return a.pc[k] < c.pc[k] ? a : c; });
    out.innerHTML = '<p class="budget-message">当前预算低于' + kz + '最低首期支出 <strong>¥'
      + floor.pc[k].toLocaleString('zh-CN', {maximumFractionDigits:2}) + '</strong>。</p>'
      + '<p class="budget-next">' + floor.plat + ' ' + floor.tier
      + (floor.label ? ' · ' + floor.label : '') + ' · 约 ' + taskMinutes(floor.totalClips[k]).toFixed(1) + ' ' + u + '</p>';
    return;
  }
  var best = afford.sort(function(a, c){ return c.totalClips[k] - a.totalClips[k] || a.pc[k] - c.pc[k]; })[0];
  var cap = best.totalClips[k];
  var minutes = taskMinutes(cap);
  var html = '<dl class="budget-result">'
    + '<div><dt>预计可生成</dt><dd><strong>' + minutes.toFixed(1) + '</strong> ' + u + '</dd></div>'
    + '<div><dt>对应会员</dt><dd>' + best.plat + ' ' + best.tier
    + (best.label ? ' · ' + best.label : '') + '<small>首期实付 ¥'
    + best.pc[k].toLocaleString('zh-CN', {maximumFractionDigits:2}) + '</small></dd></div>'
    + '<div><dt>满产时的每分钟成本</dt><dd><strong>¥'
    + fixedCost(priceRatio(best.pc[k], minutes)) + '</strong> / 分钟</dd></div></dl>';
  var higher = priced.filter(function(p){ return p.totalClips[k] > cap; })
                     .sort(function(x, y){ return x.pc[k] - y.pc[k]; })[0];
  if(higher){
    html += '<p class="budget-next">预算再加 <strong>¥' + (higher.pc[k] - b).toLocaleString('zh-CN', {maximumFractionDigits:2})
      + '</strong> 可升到 ' + taskMinutes(higher.totalClips[k]).toFixed(1) + ' ' + u + '（'
      + higher.plat + ' ' + higher.tier + (higher.label ? ' · ' + higher.label : '')
      + '，合计 ¥' + higher.pc[k].toLocaleString('zh-CN', {maximumFractionDigits:2}) + '）</p>';
  } else {
    html += '<p class="budget-next">已达到所选周期的最高单账号产能。</p>';
  }
  out.innerHTML = html;
}

function renderBudget(){
  var inp = document.getElementById('hbud'), rng = document.getElementById('hbudR');
  /* 滑块与数字框双向联动：拖滑块写数字框，改数字框挪滑块。
     两者都写同一个 renderBudget，故不会互相触发成环。 */
  if(inp && rng){
    var v = inp.valueAsNumber;
    /* v >= 0：0 也要同步滑块（¥0 是滑块最左一格），否则手打 0 时滑块停在旧位置 */
    if(!isNaN(v) && v >= 0) rng.value = sliderFromBud(v);
  }
  budgetCalc(document.getElementById('hbud'), document.getElementById('hbudOut'), null, HPK);
  var seg = document.getElementById('hbudSeg');
  if(seg){
    Array.prototype.forEach.call(seg.querySelectorAll('button'), function(b){
      var selected = b.getAttribute('data-k') === HPK;
      b.classList.toggle('on', selected);
      b.setAttribute('aria-selected', String(selected));
    });
  }
}

function renderRec(src, force){
  var N = readN(src);
  if(CQ_LAST === N && !force) return;   /* 节流：拖动时高频触发，N 未变则跳过 */
  CQ_LAST = N;

  /* 滑块的量程/读数/预设高亮统一由 syncSlider() 负责 ——
     这里再写一遍会与它打架（早先两处都写，其中一处硬编码「条/月」）。 */

  /* 方案表 */
  var single = null;
  for(var i=0;i<PLANS.length;i++){
    var x = soloOf(PLANS[i].mCap, PLANS[i].price, N);
    if(x && (!single || x.total < single.total)) single = {p:PLANS[i], n:1, total:x.total, cap:PLANS[i].mCap};
  }
  var combo = bestCombo(N);
  var h = '';
  if(single){
    h += '<tr><td>单一账号最省<br><span class="sub">1 个平台 · 1 个账号</span></td>'
      +  '<td data-l="档位组合"><span class="dot" style="background:' + single.p.color + '"></span>' + single.p.plat + ' ' +
         single.p.tier + (single.p.label ? ' · ' + single.p.label : '') + (single.n > 1 ? ' \u00d7 ' + single.n : '') + '</td>'
      +  '<td class="num strong" data-l="该周期支出">' + money(single.total) + '</td>'
      +  '<td class="num" data-l="实际产能">' + accountCap(PK, single.cap, single.p.totalClips[PK]) + '</td>'
      +  '<td class="num" data-l="每分钟成本">¥' + fixedCost(priceRatio(single.total, taskMinutes(N * CAPMONTHS[PK]))) + '</td></tr>';
  } else {
    h += '<tr><td>单一账号最省</td><td colspan="4" class="sub">'
      + '目标 ' + reqShow(PK, N) + ' 超出单账号产能，可查看组合订阅。</td></tr>';
  }
  if(combo){
    h += '<tr><td>组合订阅最省<br><span class="sub">可跨平台 + 同平台多账号</span></td>'
      +  '<td data-l="档位组合">' + comboLabel(combo) + '</td>'
      +  '<td class="num strong" data-l="该周期支出">' + money(combo.total) + '</td>'
      +  '<td class="num" data-l="实际产能">' + accountCap(PK, combo.cap, combo.items.reduce(function(sum,item){return sum+item.n*item.p.totalClips[PK];},0))
      +  ' <span class="sub">合计产能</span></td>'
      +  '<td class="num" data-l="每分钟成本">¥' + fixedCost(priceRatio(combo.total, taskMinutes(N * CAPMONTHS[PK]))) + '</td></tr>';
  }
  var rec = document.getElementById('rec');
  if(rec) rec.innerHTML = h;

}

/* ── 全档位对比：按该产量的支出重排（只作用于当前可见的那张周期表）── */
function rerank(src){
  var tb = activeTb();
  if(!tb) return;
  var N = readN(src);
  var all = Array.prototype.slice.call(tb.querySelectorAll('tr'));
  var rs = all.filter(function(r){ return r.style.display !== 'none'; });   /* 被平台筛选隐藏的不参与排名 */
  rs.forEach(function(r){
    var x = soloOf(parseFloat(r.dataset.c), parseFloat(r.dataset.p), N);
    r.__n = x ? x.n : null;
    r.__t = x ? x.total : null;
  });
  /* 排序：可做到的在前（按该产量下的总支出），做不到的在后（按该周期实付）。
     这样「该买哪个」的答案永远是最上面那批 —— 若改成全部按实付平铺，
     第一名会落在低档位上（便宜但做不出目标产量），反而失去指导意义。

     但名次要【连续发放给全部档位】：实付是档位固有属性、与产量无关，
     不能因为「一个账号做不出这么多」就把名次抹成「—」。
     否则月产量越过单账号上限（如 92 > 91）时全表零名次、只剩一片灰，
     用户什么都读不到 —— 这正是用户报的问题。 */
  rs.sort(function(x, y){
    var xd = (x.__t == null), yd = (y.__t == null);
    if(xd !== yd) return xd ? 1 : -1;                                  /* 可做到的在前 */
    if(xd) return parseFloat(x.dataset.p) - parseFloat(y.dataset.p);   /* 都做不到：按实付 */
    return x.__t - y.__t;                                              /* 都可做到：按总支出 */
  });
  var okN = 0;
  rs.forEach(function(r, i){
    tb.appendChild(r);
    /* 产能不足以覆盖目标产量的行：整行置灰（用户要求「月产量拉高后，
       哪些会员积分根本不够用要能一眼看出来，而不是混在列表里」） */
    var dead = (r.__t == null);
    r.classList.toggle('out', dead);       /* 做不到：置灰，但仍然有名次 */
    if(!dead) okN++;
    var rk = r.querySelector('.rk');
    if(rk){
      var b = rk.querySelector('b'), ss = rk.querySelector('s');
      if(b) b.textContent = i + 1;         /* 名次＝该周期实付的名次，与产量无关 */
      if(ss){
        /* 副行＝该周期实付（排名依据），做不到的额外标出来 */
        ss.textContent = money(parseFloat(r.dataset.p))
          + ({y: '/\u5e74', q: '/\u5b63', m: '/\u6708'}[PK] || '')
          + (dead ? ' \u00b7 \u4e00\u4e2a\u8d26\u53f7\u505a\u4e0d\u5230'
                  : (r.__n > 1 ? ' \u00b7 \u4e70 ' + r.__n + ' \u4efd' : ''));
      }
    }
    var c2 = r.querySelector('td[data-rated] s');
    if(c2){
      /* 单账号口径：做不到就直说「这一个账号最多能做多少条」，
         而不是含糊的「产能过低」—— 用户要的是「为什么不行」。 */
      if(r.__t == null){
        c2.textContent = '单账号最多 ' + capForRow(r, PK) + ' · 目标 ' + reqShow(PK, N);
      } else {
        /* ⚠ 与 _sub_deliver 同源：__t 是该周期总额，必须除以 (月产量 × 月数) */
        c2.textContent = '该用量 ¥' + fixedCost(priceRatio(r.__t, taskMinutes(N * CAPMONTHS[PK]))) + '/分钟 · 1 个账号';
      }
    }
  });
  all.forEach(function(r){
    if(r.style.display === 'none') tb.appendChild(r);   /* 隐藏行沉底，切回来时顺序不乱 */
  });
  rs.forEach(function(r){ r.classList.remove('top'); });
  if(rs.length && rs[0].__t != null) rs[0].classList.add('top');
  /* 覆盖率计数：让「这个月产量下有几种选择」变成可读的数字 */
  /* 覆盖率＝单账号口径：1 个平台 1 个账号就能覆盖月产量的档位数。
     月产 200 条时这个数是 0 —— 这正是用户要的诚实答案。 */
  var cv = document.getElementById('coverN');
  if(cv){
    if(okN === 0){
      /* 一个可用档位都没有时，切周期是看不出任何变化的（三个周期同样全灰），
         用户会误以为「点了没刷新」。这里把原因直接说出来 ——
         实测：N=92 条/月 超过单账号上限 91 条/月，三周期皆 0 可用。 */
      /* ⚠ 单位必须跟着产能口径走。dataset.c 与 NMON 都是【月】口径，
         直接输出会在整周期下写出「92 条/月」——而用户看到的滑块是「1104 条/年」。 */
      var mx = 0;
      rs.forEach(function(r){ var c = parseFloat(r.dataset.c) || 0; if(c > mx) mx = c; });
      cv.textContent = '0 / ' + rs.length + ' 档可用，目标 ' + reqShow(PK, NMON)
        + ' 超出单账号上限 ' + capShow(PK, mx)
        + '。请把产量降到该值以下，或用下方「组合订阅」多账号。';
      cv.style.color = '#FF8A5B';
    } else {
      cv.textContent = okN + ' / ' + rs.length + ' 档（单账号口径）';
      cv.style.color = '';
    }
  }

}

/* ── 表头排序（点击覆盖滑块排序，滑块再动即覆盖回来）──
   作用域限定在【该表头所属的那张表】：三张周期表各自独立排序，互不干扰。 */
function sortBy(k, el){
  var tbl = el && el.closest ? el.closest('table') : null;
  var tb = tbl ? tbl.querySelector('tbody') : activeTb();
  if(!tb) return;
  var rs = Array.prototype.slice.call(tb.querySelectorAll('tr'));
  var dir = el.dataset.dir === 'asc' ? -1 : 1;
  el.dataset.dir = dir === 1 ? 'asc' : 'desc';
  rs.sort(function(a, b){ return (parseFloat(a.dataset[k]) - parseFloat(b.dataset[k])) * dir; });
  rs.forEach(function(r){ tb.appendChild(r); });
  rs.forEach(function(r){ r.classList.remove('top'); });
  if(rs.length) rs[0].classList.add('top');
}

/* ══════════ 三周期全清单页：动态排名条 ══════════ */
var CDATA = __CDATA__;
function cycleValues(d) {
  var v = d.v[CT.k];
  if (!v || !capChanged(CT.k)) return v;
  return [v[0], v[4], v[2], v[3]];
}
var MI = {cost: 0, cap: 1, sec: 2, pay: 3};
var CM = {
  cost: {lb: '每分钟成本', low: true, f: function(v){ return '\u00a5' + fixedCost(v * (60 / SECC)) + '/分钟'; }},
  /* ⚠ 产能值必须随【产能口径】缩放，并在后面给出换算好的总时长 ——
     此前固定输出「91.00 条」，切到「整个周期」毫无反应，用户还得自己乘月数、
     自己乘单条时长。 */
  cap:  {lb: '每月可生成', low: false, f: function(v){
    var x = v;
    return (x * SECC / 60).toLocaleString('zh-CN', {maximumFractionDigits:2}) + ' 分钟'
      + ' · ' + x + ' 条';
  }},
  sec:  {lb: '元/秒', low: true,  f: function(v){ return v.toFixed(3); }},
  pay:  {lb: '该周期实付', low: true,  f: function(v){ return '\u00a5' + Math.round(v).toLocaleString(); }}
};
var PERLB = {y: '年付', q: '季付', m: '月付'};
var MI2 = MI;                                       /* v 的下标 */
var MLOW = {cost: true, cap: false, sec: true, pay: true};
/* 两轴不能取同一个量，否则退化成对角线 —— 所以「每月可生成」配的是单条成本 */
/* 与 Python 侧 PARETO_AXES 必须一致：产能 × 指标，两轴都按优度画（右上角最好）。
   不用「实付」当横轴 —— 它与产能强正相关，右上角会是空的。 */
var PAXES = {cost: ['cap', 'cost'], cap: ['cap', 'cost'],
             sec: ['cap', 'sec'], pay: ['cap', 'pay']};
/* ⚠ 默认周期跟随主站 DEFK（成本页已改为月付）——
   两处默认值不一致会让用户在两页看到不同的初始排名。 */
var CT = {m: 'cost', k: DEFK, o: 'best'};
var CP = {};
var cycleKeyword = '';
var cycleKeys = ['pay', 'cap', 'sec', 'cost'];

function cycleMatches(plan){
  return CP[plan.p] !== false && (plan.n + ' ' + plan.t + ' ' + (plan.l || ''))
    .normalize('NFKC').toLowerCase().includes(cycleKeyword);
}

function renderChart(){
  var box = document.getElementById('chart');
  if(!box) return;
  box.dataset.barMetric = CT.m === 'cap' ? 'capacity' : CT.m;
  document.querySelectorAll('#cycle-matrix [data-cycle-sort]').forEach(function(button){
    var key = button.dataset.cycleSort, heading = button.closest('th');
    button.textContent = CM[key].lb;
    if(key === CT.m) heading.setAttribute('aria-sort', (CT.o === 'best') !== CM[key].low ? 'descending' : 'ascending');
    else heading.removeAttribute('aria-sort');
  });
  var idx = MI[CT.m], low = CM[CT.m].low;
  var rows = [];
  for(var i = 0; i < CDATA.length; i++){
    var d = CDATA[i], v = cycleValues(d);
    if(v == null || !cycleMatches(d)) continue;
    rows.push({d: d, v: v[idx]});
  }
  document.getElementById('cycChip').textContent = rows.length + ' 档';
  var resetCycle = document.getElementById('cycle-reset');
  resetCycle.hidden = !cycleKeyword && !Object.values(CP).includes(false) && CT.o === 'best' && CAPU === 'm';
  document.querySelector('#metricSeg [data-m=cap]').textContent = CM.cap.lb;
  document.querySelectorAll('#capSeg2 button').forEach(function(button){
    button.setAttribute('aria-pressed', String(button.dataset.cap === CAPU));
  });
  if(!rows.length){
    box.innerHTML = '<tr class="cycle-empty"><td colspan="7">没有匹配档位。请换个关键词，或在筛选中选择更多平台。</td></tr>';
    return;
  }
  var vals = rows.map(function(x){ return x.v; });
  var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
  var best = low ? lo : hi;
  /* 归一化基准用【相对最优的倍数】而不是绝对差值。
     原因：单条成本 19.30～21.10 的前 12 名只差 9%，绝对刻度下条形几乎一样长（看不出差别），
     而尾部 106.29 是 5.51 倍 —— 两者无法在同一线性刻度上同时看清。
     改用 rel 之后再做平方根压缩：头部 100%→86% 可分辨，尾部压到 0。 */
  var maxRel = 1;
  for(var q0 = 0; q0 < rows.length; q0++){
    var r0 = low ? rows[q0].v / best : best / rows[q0].v;
    if(r0 > maxRel) maxRel = r0;
  }
  var relSpan = (maxRel - 1) || 1;
  rows.sort(function(a, b){ return low ? a.v - b.v : b.v - a.v; });   /* 先固定排成「最优在前」 */
  for(var j0 = 0; j0 < rows.length; j0++) rows[j0].rk = j0 + 1;          /* 名次永远以「最优＝1」为准 */
  if(CT.o === 'worst') rows.reverse();                                   /* 再按需翻转显示顺序 */
  var h = '';
  for(var j = 0; j < rows.length; j++){
    var d = rows[j].d, v = rows[j].v;
    var rel = low ? v / best : best / v;            /* 1＝最优 */
    var t = Math.sqrt((rel - 1) / relSpan);         /* 0＝最优，1＝最差（平方根刻度） */
    var w = (1 - t) * 100;
    var rk9 = d.p + '|' + d.t + '|' + (d.l || '');
    var source = 'cost.html?period=' + CT.k + '&amp;model=0&amp;res=0#' + d.a;
    h += '<tr class="crow" data-plat="' + d.p + '" data-k="' + rk9 + '">'
      +  '<td class="crk' + (rows[j].rk <= 3 ? ' top3' : '') + '">' + String(rows[j].rk).padStart(2,'0') + '</td>'
      +  '<th scope="row" class="cycle-identity"><div>' + mkI('clogo', d)
      +  '<span><a href="' + source + '">' + d.n + '</a><span class="cycle-tier">' + d.t
      +  (d.l ? '<small>' + d.l + '</small>' : '') + '</span></span></div></th>';
    for (var key of cycleKeys) {
      var metricValue = cycleValues(d)[MI[key]];
      var number = CM[key].f(metricValue);
      if(key === 'cap') number = number.split(' · ')[0];
      if(key === 'cost') number = number.replace('/分钟', '');
      h += '<td data-cycle-metric="' + key + '"><span class="cycle-mobile-label">' + CM[key].lb
        + '</span><span class="cycle-number">' + number + '</span>'
        + (key === CT.m ? '<span class="cbar" aria-hidden="true"><i style="width:' + w.toFixed(1) + '%"></i></span>' : '') + '</td>';
    }
    h += '<td class="cycle-ratio"><span class="cycle-mobile-label">相对最优</span>' + (v / best).toFixed(2) + '\u00d7</td></tr>';
  }
  box.innerHTML = h;
}

/* 平台标：有 logo 走背景图类，没有的用品牌色方块 + 首字母 */
function mkI(cls, d){
  return '<i class="' + cls + ' ' + d.lg + (d.mk ? ' lg-mono' : '') + '">' + (d.mk || '') + '</i>';
}

/* ── 帕累托散点：横轴＝实付（对数），纵轴＝月产能 ──
   前沿判定：某档若存在另一档「更便宜 且 更能做」，则该档被支配，不在前沿上。
   这条线回答的是「花多少钱买到多少产能」，与上方「单价排名」是两个不同的问题。 */
function renderPareto(){
  var box = document.getElementById('pplot');
  if(!box) return;
  var ax = PAXES[CT.m], mx = ax[0], my = ax[1];
  var ix = MI2[mx], iy = MI2[my];
  var pts = [];
  for(var i = 0; i < CDATA.length; i++){
    var d = CDATA[i], v = cycleValues(d);
    if(v == null || !cycleMatches(d)) continue;
    pts.push({d: d, x: v[ix], y: v[iy], vm: v[MI[CT.m]],
              key: d.p + '|' + d.t + '|' + (d.l || '')});
  }
  box.closest('.pareto').hidden = pts.length < 2;
  if(pts.length < 2){ box.innerHTML = ''; return; }

  /* 归一化：跨度 ≥3 倍用对数（实付可达 250×，线性会把低价段压成一条竖线） */
  function norm(sel, lowBetter){
    var vs = pts.map(sel), lo = Math.min.apply(null, vs), hi = Math.max.apply(null, vs);
    var lg = (lo > 0 && hi / lo >= 3);
    var a = lg ? Math.log(lo) : lo, b = lg ? Math.log(hi) : hi, sp = (b - a) || 1;
    pts.forEach(function(q){
      var t = ((lg ? Math.log(sel(q)) : sel(q)) - a) / sp;
      var bt = lowBetter ? (1 - t) : t;                 /* 优度：1＝最好 */
      /* ⚠ 位置用优度，不用原始值 —— 两轴统一「右上角最好」。
         与 pareto_block() 必须同一公式。 */
      q['p' + (sel === XS ? 'x' : 'y')] = 3 + bt * 94;
      q['b' + (sel === XS ? 'x' : 'y')] = bt;
    });
  }
  function XS(q){ return q.x; }
  function YS(q){ return q.y; }
  norm(XS, MLOW[mx]);
  norm(YS, MLOW[my]);

  var x0 = Math.min.apply(null, pts.map(XS)), x1 = Math.max.apply(null, pts.map(XS));
  var fld = document.querySelector('#paretoHd span');

  /* 前沿：把两轴都换算成「优度」，不被任何点支配（两轴都更优）者入列 */
  /* 名次必须与上方列表完全一致：同一指标、同一比较器、同一份 CDATA 顺序。
     ⚠ 不能用「成本名次」—— 切到「每月可生成」时列表第一是即梦，散点却会标小云雀。 */
  var rankOrder = pts.slice().sort(function(a, b){
    return CT.m === 'cap' ? (b.vm - a.vm) : (a.vm - b.vm);
  });
  var rankOf = {};
  for(var r9 = 0; r9 < rankOrder.length; r9++) rankOf[rankOrder[r9].key] = r9 + 1;

  /* 连线机制已按用户要求移除 —— 只保留散点与交互 */
  var h = '';
  /* 按名次倒序绘制：并列同坐标的点会重叠，让 rank 1 最后画、显示在最上层 */
  pts.sort(function(a, b){ return (rankOf[b.key] || 0) - (rankOf[a.key] || 0); });
  for(var m = 0; m < pts.length; m++){
    var q = pts[m], key = q.d.p + '|' + q.d.t + '|' + (q.d.l || '');
    var qrk = rankOf[key] || 0;
    h += '<span class="pp' + (qrk === 1 ? ' rk1' : '') + '"'
      +  ' data-k="' + key + '" data-rk="' + qrk + '"'
      +  ' style="left:' + q.px.toFixed(2) + '%;bottom:' + q.py.toFixed(2) + '%">'
      +  mkI('', q.d)
      +  '<b>' + q.d.p + ' ' + q.d.t + (q.d.l ? ' · ' + q.d.l : '')
      +  '<s>第 ' + qrk + ' 名 · ' + CM[mx].f(q.x) + ' · ' + CM[my].f(q.y) + '</s></b></span>';
  }
  box.innerHTML = '<span class="pcorner" aria-hidden="true">最好 ↗</span>' + h;
  var a0 = document.getElementById('px0'), a1 = document.getElementById('px1');
  /* 轴已按优度反转：左端＝最差，右端＝最优 */
  if(a0) a0.textContent = '← ' + (MLOW[mx] ? '更贵' : '更少') + ' ' + CM[mx].f(x1);
  if(a1) a1.textContent = CM[mx].f(x0) + (MLOW[mx] ? ' 更省' : ' 更多') + ' →';
  /* 标题随指标变 —— 否则用户切了指标，图变了标题还写着「花多少钱买到多少产能」 */
  if(fld) fld.textContent = '每个点代表一个档位。越往右，' + (capChanged(CT.k) ? '整期产能' : '月产能')
    + '越高。越往上，' + CM[my].lb + '越低。';
}

/* 指标元信息：标题、副标、轴方向 —— 用户要求「切指标时标题要变成解释标题」 */
var METAM = {
  cost: ['每分钟成本', '按首期实付除以整期可生成的分钟数排名。'],
  cap:  ['可生成时长', '按订阅积分可生成的累计时长排名。'],
  sec:  ['每秒成本', '按每秒视频的成本排名，越低越省。'],
  pay:  ['周期实付', '按选定会员周期的首期实付排名，越低越省。']
};

function cycSync(){
  ['metricSeg|m', 'cycSeg|k', 'ordSeg|o'].forEach(function(pair){
    var kv = pair.split('|');
    Array.prototype.forEach.call(document.querySelectorAll('#' + kv[0] + ' button'), function(b){
      var active = b.dataset[kv[1]] === CT[kv[1]];
      b.classList.toggle('on', active);
      b.setAttribute('aria-pressed', String(active));
    });
  });
  var n = document.querySelectorAll('#cycPlat .pfb.on').length;
  var tot = document.querySelectorAll('#cycPlat .pfb').length;
  var e1 = document.getElementById('cycPlatN'); if(e1) e1.textContent = n + '/' + tot;
  CM.cap.lb = capLab(CT.k);      /* 换周期后指标名跟着变 */
  var e2 = document.getElementById('cycNow');
  if(e2) e2.textContent = CM[CT.m].lb + ' \u00b7 ' + PERLB[CT.k] + ' \u00b7 ' + (CT.o === 'best' ? '最优在前' : '最差在前');
  var e4 = document.getElementById('cycTitle');
  if(e4) e4.textContent = METAM[CT.m][0] + '排名';
  var e5 = document.getElementById('cycSub');
  if(e5) e5.textContent = METAM[CT.m][1] + ' 仅计完整的 30 秒任务。分月发放逐月取整，一次到账按整期取整。';
  updateMoSum();
}

document.addEventListener('DOMContentLoaded', function(){
  function onSlide(el){
    if(!el) return;
    el.addEventListener('input', function(){
      NMON = sliderToN(el.valueAsNumber);
      CQ_LAST = null;
      syncSlider(false);                                /* 量程/文字跟上，不回写 value */
      linkN(NMON, el);
      updateMoSum();
      renderRec(el); rerank(el);
    });
  }
  onSlide(document.getElementById('tgt'));

  /* 可直接输入产量。输入框与滑块同一刻度（条/月 或 条/季、条/年），
     故换算复用 sliderToN()。 */
  var nIn = document.getElementById('nv');
  if(nIn){
    var applyN = function(){
      if(!nIn.validity.valid || !Number.isFinite(nIn.valueAsNumber)) {
        nIn.value = nToSlider(NMON);
        return;
      }
      NMON = sliderToN(nIn.valueAsNumber);
      CQ_LAST = null;
      syncSlider(true);
      linkN(NMON, null);
      updateMoSum();
      renderRec(null, true); rerank();
    };
    nIn.addEventListener('change', applyN);
    nIn.addEventListener('keydown', function(ev){ if(ev.key === 'Enter'){ ev.preventDefault(); applyN(); } });
  }

  /* 按项目反查：输入即算预览，点按钮应用（会改写月产量，故不自动应用） */
  var pjN = document.getElementById('pjN'), pjM = document.getElementById('pjM');
  if(pjN && pjM){
    pjN.addEventListener('input', projectNeed);
    pjM.addEventListener('input', projectNeed);
    projectNeed();
  }
  var pjGo = document.getElementById('pjGo');
  if(pjGo){
    pjGo.addEventListener('click', function(){
      var need = projectNeed();
      if(need == null) return;
      NMON = need;
      CQ_LAST = null;
      syncSlider(true);
      linkN(NMON, null);
      updateMoSum();
      renderRec(null, true); rerank();
      renderBudget();
    });
  }

  /* 预算反查：输入即算（首页实例） */
  var hbIn = document.getElementById('hbud');
  if(hbIn){
    hbIn.addEventListener('input', renderBudget);
    hbIn.addEventListener('change', renderBudget);
  }
  var hbR = document.getElementById('hbudR');
  if(hbR){
    hbR.addEventListener('input', function(){
      if(hbIn) hbIn.value = budFromSlider(parseFloat(hbR.value));
      renderBudget();
    });
  }
  var hSeg = document.getElementById('hbudSeg');
  if(hSeg){
    Array.prototype.forEach.call(hSeg.querySelectorAll('button'), function(b){
      b.addEventListener('click', function(){
        HPK = b.getAttribute('data-k');
        renderBudget();
      });
    });
  }
  renderBudget();

  /* 侧栏功能分区切换 */
  var moSeg = document.getElementById('moSeg');
  if(moSeg){
    Array.prototype.forEach.call(moSeg.querySelectorAll('button'), function(b){
      b.addEventListener('click', function(){
        MO = b.getAttribute('data-mo');
        applyMo();
      });
    });
    applyMo();
  }

  /* 产能口径开关：两页各有一组（成本页 capSeg / 全清单页 capSeg2），任一页点了全站同步 */
  Array.prototype.forEach.call(document.querySelectorAll('#capSeg button, #capSeg2 button'), function(b){
    b.addEventListener('click', function(){
      CAPU = b.getAttribute('data-cap');
      applyCap();
      if (document.getElementById('chart')) linkHover();
    });
  });

  Array.prototype.forEach.call(document.querySelectorAll('#presets .cqp'), function(b){
    b.addEventListener('click', function(){
      /* data-n 是【月产量】的预设值（5/10/30/50/100）——
         按钮上显示的数字会按口径换算（年付周期口径显示 60/120/360/600/1200），
         但这里始终是月产量。 */
      NMON = parseInt(b.dataset.n, 10);
      CQ_LAST = null;
      syncSlider(true);
      linkN(NMON, null);
      updateMoSum();
      renderRec(null, true); rerank();
    });
  });

  /* 查看方式 */
  Array.prototype.forEach.call(document.querySelectorAll('[data-seg="view"] button'), function(b){
    b.addEventListener('click', function(){ applyView(b.dataset.v); });
  });
  /* 承诺周期 */
  Array.prototype.forEach.call(document.querySelectorAll('#segA button'), function(b){
    b.addEventListener('click', function(){ applyPeriod(b.dataset.k); });
  });
  /* 平台筛选 */
  Array.prototype.forEach.call(document.querySelectorAll('#platFilter .pfb'), function(b){
    b.addEventListener('click', function(){
      b.classList.toggle('on');
      applyPlatFilter();
      rerank();
    });
  });

  /* 移动端底部抽屉 */
  var side = document.querySelector('.side'), scrim = document.getElementById('scrim');
  /* open＝可见；peek＝半开（默认）。拖动与吸附都走这里，状态只有一个来源。 */
  function setSheet(open, peek){
    if(side){
      side.classList.toggle('open', open);
      side.classList.toggle('peek', !!open && !!peek);
      side.classList.remove('dragging');
      side.style.maxHeight = '';
    }
    if(scrim) scrim.classList.toggle('open', open);
    /* 抽屉打开时把底部条推走 —— 否则它（z=50）会与滑上来的抽屉（z=60）顶边实时相撞。
       挂在 body 上而不是 .mobar 自己，是为了让 CSS 只认这一个状态来源。 */
    document.body.classList.toggle('sheet-on', !!open);
  }
  var moOpen = document.getElementById('moOpen');
  if(moOpen) moOpen.addEventListener('click', function(){
    var on = side && side.classList.contains('open');
    setSheet(!on, !on);                   /* 打开时默认半开（peek） */
  });

  /* ── 把手拖拽：上拉展开 / 下拉关闭，跟手 1:1，松手吸附三档 ──
     之前把手只是装饰，用户拉它没反应。 */
  (function(){
    var hd = side && side.querySelector('.sheet-hd');
    if(!hd) return;
    var VH = 0, startY = 0, startH = 0, dragging = false, FULL = 0, PEEK = 0;
    hd.addEventListener('pointerdown', function(e){
      if(e.target.closest('#sheetX')) return;      /* ✕ 只负责关闭，不参与拖拽 */
      dragging = true; VH = window.innerHeight;
      startY = e.clientY; startH = side.getBoundingClientRect().height;
      /* ⚠ 三档阈值必须按【内容自然高度】算，不能只看视口：
         内容只有 476px 时，按 844 视口算「全开」永远够不到，松手就会回落。 */
      var nat = side.scrollHeight;
      FULL = Math.min(nat, VH * 0.80);
      PEEK = Math.min(nat, VH * 0.42);
      side.classList.add('dragging');
      try{ hd.setPointerCapture(e.pointerId); }catch(err){}
    });
    hd.addEventListener('pointermove', function(e){
      if(!dragging) return;
      var h = startH - (e.clientY - startY);        /* 向上拖 → 变高 */
      side.style.maxHeight = Math.max(VH * 0.18, Math.min(FULL, h)) + 'px';
      side.classList.add('open');
      side.classList.remove('peek');
      scrim && scrim.classList.add('open');
    });
    function release(){
      if(!dragging) return;
      dragging = false;
      var h = side.getBoundingClientRect().height;
      side.classList.remove('dragging');
      side.style.maxHeight = '';
      if(h < PEEK * 0.66){ setSheet(false, false); }               /* 拖得很低 → 收起 */
      else if(h < (PEEK + FULL) / 2){ setSheet(true, true); }      /* 吸附：半开 */
      else { setSheet(true, false); }                               /* 吸附：全开 */
    }
    hd.addEventListener('pointerup', release);
    hd.addEventListener('pointercancel', release);
    hd.addEventListener('lostpointercapture', release);
  })();
  if(scrim) scrim.addEventListener('click', function(){ setSheet(false); });
  /* ✕ 关闭 —— 抽屉一打开就会盖住底部「调整」按钮，必须有独立出口 */
  var sx = document.getElementById('sheetX');
  if(sx) sx.addEventListener('click', function(){ setSheet(false); });
  document.addEventListener('keydown', function(e){
    if(e.key === 'Escape') setSheet(false);
  });
  /* 选完「查看方式」自动收起 —— 切了视图就该看内容，不该还挡着 */
  Array.prototype.forEach.call(document.querySelectorAll('[data-seg="view"] button'), function(b){
    b.addEventListener('click', function(){ setSheet(false); });
  });

  /* ── 三周期全清单页：四个控件组 ── */
  function cycBind(sel, attr, key){
    Array.prototype.forEach.call(document.querySelectorAll(sel + ' button'), function(b){
      b.addEventListener('click', function(){
        CT[key] = b.dataset[attr];
        cycSync(); renderChart(); renderPareto(); linkHover();
        if(key !== 'm') setSheet(false);   /* 选指标后收起抽屉，直接看排名 */
      });
    });
  }
  cycBind('#metricSeg', 'm', 'm');
  cycBind('#cycSeg', 'k', 'k');
  cycBind('#ordSeg', 'o', 'o');
  var cycleSearch = document.getElementById('cycle-search');
  if(cycleSearch) cycleSearch.addEventListener('input', function(){
    cycleKeyword = cycleSearch.value.trim().normalize('NFKC').toLowerCase();
    renderChart(); renderPareto(); linkHover();
  });
  document.querySelectorAll('#cycle-matrix [data-cycle-sort]').forEach(function(button){
    button.addEventListener('click', function(){
      var next = button.dataset.cycleSort;
      CT.o = next === CT.m && CT.o === 'best' ? 'worst' : 'best';
      CT.m = next;
      cycSync(); renderChart(); renderPareto(); linkHover();
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll('#cycPlat .pfb'), function(b){
    b.setAttribute('aria-pressed', 'true');
    b.addEventListener('click', function(){
      CP[b.dataset.p] = b.classList.toggle('on');
      b.setAttribute('aria-pressed', String(CP[b.dataset.p]));
      cycSync(); renderChart(); renderPareto(); linkHover();
    });
  });

  if(document.getElementById('viewSeg')){
    var saved = new URLSearchParams(location.search);
    var nMinutes = Number(saved.get('minutes'));
    if(nMinutes > 0 && nMinutes <= taskMinutes(200)) NMON = minuteTasks(nMinutes);
    applyView('all');
    applyPeriod(Object.hasOwn(CAPMONTHS, saved.get('period')) ? saved.get('period') : DEFK);
  }
  /* 排名行 ↔ 散点 双向联动：悬停任一侧，另一侧对应项高亮。
     这是这张图真正的「交互」—— 之前只有 tooltip，用户感觉点了没反应。 */
  function linkHover(){
    var rows = document.querySelectorAll('#chart .crow');
    Array.prototype.forEach.call(rows, function(el){
      if(el.dataset.linked) return;
      el.dataset.linked = '1';
      var k = el.dataset.k;
      el.addEventListener('mouseenter', function(){ mark(k, true); });
      el.addEventListener('mouseleave', function(){ mark(k, false); });
    });
    var dots = document.querySelectorAll('#pplot .pp');
    Array.prototype.forEach.call(dots, function(el){
      if(el.dataset.linked) return;
      el.dataset.linked = '1';
      var k = el.dataset.k;
      el.addEventListener('mouseenter', function(){ mark(k, true); });
      el.addEventListener('mouseleave', function(){ mark(k, false); });
    });
  }
  function mark(k, on){
    if(!k) return;
    Array.prototype.forEach.call(document.querySelectorAll('[data-k="' + k + '"]'), function(el){
      el.classList.toggle('hl', on);
    });
  }

  if(document.getElementById('chart')){
    document.getElementById('cycle-reset').addEventListener('click', function(){
      cycleKeyword = cycleSearch.value = '';
      CT.o = 'best';
      CP = {};
      CAPU = 'm';
      document.querySelectorAll('#cycPlat .pfb').forEach(function(button){
        button.classList.add('on');
        button.setAttribute('aria-pressed', 'true');
      });
      document.querySelectorAll('#capSeg2 button').forEach(function(button){
        button.classList.toggle('on', button.dataset.cap === CAPU);
      });
      cycSync(); renderChart(); renderPareto(); linkHover();
      cycleSearch.focus({preventScroll:true});
    });
    cycSync(); renderChart(); renderPareto(); linkHover();
  }
  updateMoSum();
});
"""


def sub_css(s):
    return s.replace("__SANS__", F_UI).replace("__DISP__", F_UI).replace("__MONO__", F_UI)


# ═══════════════════════════════════════════════════════════════════
# 4. 组件
# ═══════════════════════════════════════════════════════════════════
def promo():
    # 移动端只显示前半句 —— 整段在 390px 下要占三行，把首屏挤掉（用户反馈「观感不舒服」）
    return (f'<div class="promo"><span><b>价格说明：</b>{BRAND_CN}数据核对于 {UPDATED}'
            f'<i class="pmore">，价格和生成积分的采集日期见各平台来源</i></span>'
            f'<span class="tag2">核对日期 {UPDATED}</span></div>')


def nav(active):
    items = {}
    hints = {
        "home": "按用量或预算查成本",
        "glossary": "积分、费用和产能怎么算",
        "prompts": "搜索、收藏与复制电影技法",
    }
    for it in NAV:
        cls = ' class="active" aria-current="page"' if it["key"] == active else ""
        label = "首页总览" if it["key"] == "home" else it["label"]
        hint = f'<small>{hints[it["key"]]}</small>' if it["key"] in hints else ""
        items[it["key"]] = f'<a href="{it["href"]}"{cls}>{label}{hint}</a>'
    cost_group = " current" if active == "home" else ""
    resource_group = " current" if active in {"glossary", "prompts"} else ""
    desktop = (f'<details class="nav-group{cost_group}"><summary>成本榜</summary>'
               f'<div class="nav-submenu">{items["home"]}<a href="index.html#benchmark-board">完整榜单<small>筛选并比较会员档位</small></a>'
               f'<a href="index.html#compare-frontier">价格与产能<small>按投入查看各平台产能</small></a>'
               f'</div></details>{items["compare"]}{items["cost"]}{items["promotions"]}{items["events"]}{items["cycles"]}'
               f'<details class="nav-group{resource_group}"><summary>资料</summary>'
               f'<div class="nav-submenu">{items["glossary"]}{items["prompts"]}</div></details>')
    mobile = "".join(items.values()).replace(items["home"], items["home"] + '<a href="index.html#benchmark-board">完整榜单</a>')
    return (f'<header class="nav"><div class="inner">'
            f'<a class="brand" href="index.html">'
            f'<svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false">'
            f'<path fill="currentColor" d="{BRAND_MARK_PATH}"/></svg>'
            f'<span class="bw"><b>{BRAND}</b><span class="brand-studio">{STUDIO}</span></span></a>'
            f'<nav class="menu" aria-label="主导航">{desktop}</nav>'
            f'<span class="spec">{SPEC}</span>'
            f'<button type="button" id="theme-toggle" class="theme-toggle" aria-label="切换到深色模式" hidden>'
            f'<svg class="theme-icon theme-moon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M20.8 14a9 9 0 0 1-10.9-10.8A9 9 0 1 0 20.8 14Z"/></svg>'
            f'<svg class="theme-icon theme-sun" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">'
            f'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg></button>'
            f'<button type="button" class="nburger" id="nBurger" aria-label="导航菜单" '
            f'aria-expanded="false" aria-controls="nDrop"><i></i><i></i><i></i></button>'
            f'</div>'
            f'<div class="ndrop" id="nDrop"><nav aria-label="手机导航">{mobile}</nav></div></header>')


def foot():
    return (f'<footer class="site-footer"><div class="footer-main">'
            f'<span class="footer-credit">© {YEAR} {STUDIO}</span>'
            f'<nav aria-label="页脚导航"><a href="index.html">成本榜</a>'
            f'<a href="cost.html">会员报价</a>'
            f'<a href="glossary.html#scope">计算口径</a>'
            f'<a href="#" id="introAgain">新手引导</a>'
            f'<a href="{SITE.get("issues", "#")}" target="_blank" rel="noopener">问题反馈</a></nav>'
            f'</div></footer>')



def sec_head(num, title, desc=""):
    sd = f'<div class="sd">{desc}</div>' if desc else ""
    return f'<div class="sechead"><h2><span class="ey">{num}</span>{title}</h2>{sd}</div>'


def table(headers, rows, cls="tw scroll-y", tid=""):
    """headers: [(文本, 是否可排序的 data-key or None)]"""
    th = ""
    for h in headers:
        txt, key = h[0], h[1]
        th += f'<th onclick="sortBy(\'{key}\',this)" class="ctr">{txt}</th>' if key \
              else f'<th class="ctr">{txt}</th>'
    idattr = f' id="{tid}"' if tid else ""
    return f'<div class="{cls}"><table{idattr}><thead><tr>{th}</tr></thead>' \
           f'<tbody>{rows}</tbody></table></div>'


MAIN_TB = {k: main_rows_for(k) for k, _l, _m, _f in PERIODS}
MAIN_N = {k: len([r for r in ROWS if k in r["byP"]]) for k, _l, _m, _f in PERIODS}
main_rows = MAIN_TB["y"]      # 兼容旧引用（自检里用到）

# 三张周期表整块预渲染，切周期只切可见性（不做单元格级 JS 重写）
PT_TABLES = ""
for _k, _lbl, _mo, _f in PERIODS:
    _on = " on" if _k == _DEFAULT_K else ""
    _tid = "main" if _k == "y" else "main-" + _k
    PT_TABLES += (
        f'<div class="pt{_on}" data-pt="{_k}">'
        + table([("#", "v"), ("平台", None), (T("jifenDang", "档位"), None), (PT_HEAD[_k][0], "p"),
                 ('<span data-caph="1">' + T("yueChanNeng") + '</span><br>'
                 '<span class=hm>按完整任务取整</span>', "v"),
                 (T("yuanFenZhong", "每分钟成本") + "<br><span class=hm>用满产能 / 当前用量</span>", "v"),
                 (T("danTiaoChengBen", f"{SEC_PER_CLIP} 秒成本"), None)],
                MAIN_TB[_k], "tw scroll-y tw-main", _tid)
        + "</div>\n")


# ═══════════════════════════════════════════════════════════════════
# 5. 页面
# ═══════════════════════════════════════════════════════════════════
# ═══════════ 明细表行（6 组）═══════════
lad_rows = ""
for _i, _x in enumerate(LADDER):
    _r = _x["row"]
    _lo, _hi = _x["lo"], _x["hi"]
    _range = f"{_lo}–{_hi}" if _lo != _hi else str(_lo)
    lad_rows += (
        f'<tr><td class="num mono">{_range} 条/月</td>'
        f'<td><span class="dot" style="background:{_r["color"]}"></span>'
        f'{_r["plat"]} {tname(_r)}</td>'
        f'<td class="num strong">{money(_r["priceCNY"])}</td>'
        f'<td class="num">{_r["mCap"]} 条 · {_r["mCap"] / PER_MINUTE:g} 分钟</td>'
        f'<td class="num">¥{f2(_r["perVideo"] * PER_MINUTE)}</td>'
        f'<td class="num">{_r["perVideo"]/BEST:.2f}×</td></tr>')

# 在同一平台内比较相邻的年付积分档。
marg_rows = ""
for _m in sorted(MARGINAL, key=lambda x: x["mCost"]):
    _ratio = _m["mCost"] / BEST
    marg_rows += (
        f'<tr><td><span class="dot" style="background:{_m["color"]}"></span>{_m["plat"]}</td>'
        f'<td>{tname(_m["a"])} → {tname(_m["b"])}</td>'
        f'<td class="num">{money(_m["dPrice"])}</td>'
        f'<td class="num">+{_m["dCap"]:.0f}</td>'
        f'<td class="num strong">¥{f2(_m["mCost"])}</td>'
        f'<td class="num">{_m["avg"]:.2f}</td>'
        f'<td class="ctr">{_ratio:.2f}×</td></tr>')

retry_rows = "".join(
    f'<tr><td><span class="dot" style="background:{COLOR[_r["plat"]]}"></span>{_r["plat"]}</td>'
    f'<td class="ctr"><span class="tag v-good">{_r["retry"]}</span></td>'
    f'<td>{_r["basis"]}</td></tr>'
    for _r in COST["retryPolicy"])

# 三周期全清单（表）：与主表同序（按年付单条成本升序）—— 自检逐行比对依赖这一点
ap2_rows = ""
for _r in sorted(ROWS, key=lambda x: x["perVideo"]):
    _c = ""
    for _k in ("m", "q", "y"):
        if _k in _r["byP"]:
            _v = f'¥{f2(_r["byP"][_k]["perVideo"])}'
            _c += ('<td class="num"><span class="strong">' + _v + "</span></td>"
                   if _k == _r["bestP"] else f'<td class="num">{_v}</td>')
        else:
            _c += '<td class="num sub">—</td>'
    _pl = {"y": "年付", "q": "季付", "m": "月付"}.get(_r["bestP"], "—")
    ap2_rows += (
        f'<tr><td><span class="dot" style="background:{_r["color"]}"></span>{_r["plat"]}</td>'
        f'<td>{tname(_r)}</td>{_c}'
        f'<td class="ctr"><span class="tag v-good">{_pl}</span></td></tr>')

def source_link(label, url):
    label = escape(label)
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{label} ↗</a>' if url else label


def cash(value, currency):
    return f"{CU[currency]}{value:,}"


def membership_price(option, currency, price_key, renewal_key, period, default_date):
    pay = option.get(price_key)
    if pay is None:
        return '<td class="sub">未提供</td>'
    renewal = option.get(renewal_key)
    extra = [f'续费 {cash(renewal, currency)}' if renewal is not None else "续费价未展示"]
    list_price = option.get("listPrice", {}).get(period)
    if list_price is not None:
        extra.insert(0, f'页面原价 {cash(list_price, currency)}')
    if period == "y" and option.get("yearOneOff"):
        extra = ["一次性购买"]
    if period == "m" and option.get("mOneOff"):
        extra = ["一次性购买"]
        if list_price is not None:
            extra.insert(0, f'页面原价 {cash(list_price, currency)}')
    if period == "m" and option.get("monthOneOffPrice"):
        extra.append(f'单月一次性 {cash(option["monthOneOffPrice"], currency)}')
    if period == "y" and option.get("annualMonthlyRate"):
        extra.insert(0, f'页面月均 {cash(option["annualMonthlyRate"], currency)}')
    if period == "y" and option.get("annualCoupon"):
        extra.insert(0, f'含 {cash(option["annualCoupon"], currency)} 券')
    account_price = option.get("accountPrice", {}).get(period)
    if account_price is not None and account_price != pay:
        extra.insert(0, f'历史登录价 {cash(account_price, currency)}')
    first_month = option.get("firstMonthCredits", {}).get(period)
    if first_month is not None and first_month != option["credits"]:
        extra.append(f'首月 {first_month:,} 积分')
    price_date = option.get("priceDates", {}).get(period, default_date)
    if price_date:
        extra.append(f'报价 {escape(price_date)}')
    return f'<td class="num">{cash(pay, currency)}<br><small>{" · ".join(extra)}</small></td>'


membership_rows = ""
membership_platforms = set()
for plan in COST["plans"]:
    plat = plan["platform"]
    currency = PLATFORMS[plat]["currency"]
    for option in plan["credits"]:
        monthly = option["credits"]
        anchor = ""
        if plat not in membership_platforms:
            anchor = f' id="{membership_anchor(plat)}"'
            membership_platforms.add(plat)
        points = f'{monthly:,} / 月'
        if "y" in UPFRONT_PERIODS.get(plat, []):
            points = f'{12 * monthly:,} 分 / 年<br><small>年付一次到账</small>'
        if option.get("modelUnsupported"):
            points += '<br><small>不支持对比模型</small>'
        plan_key = f"{plat}/{plan['tier']}/{monthly}"
        membership_rows += (
            f'<tr{anchor} data-membership="{escape(plat)}"><td>{plogo(plat)}{source_link(plat, REVIEW[plat]["url"])}</td>'
            f'<td>{escape(plan["tier"])}</td><td class="membership-credit-record" '
            f'data-membership-credits="{escape(plan_key, quote=True)}">{points}</td>'
            f'{membership_price(option, currency, "m", "mRenewal", "m", REVIEW[plat]["priceDate"])}'
            f'{membership_price(option, currency, "q", "qRenewal", "q", REVIEW[plat]["priceDate"])}'
            f'{membership_price(option, currency, "price", "renewal", "y", REVIEW[plat]["priceDate"])}</tr>'
        )

def membership_details(back_href=None):
    back_link = f'\n      <a id="membership-back" href="{escape(back_href, quote=True)}">返回成本榜</a>' if back_href else ""
    return f"""
<details id="membership-prices" style="margin:14px 0">
  <summary>{len(PLATFORMS)} 家平台会员价格与积分档<span class="chev">›</span></summary>
  <div class="dbody">
    <p>月付、季付和年付均列整个周期的报价快照。¥ 为人民币，$ 为美元。最新优惠见<a href="promotions.html">限时活动</a>。</p>
    <div class="record-tools">
      <label class="record-filter">平台
        <select id="membership-platform">
          <option value="">全部平台</option>
          {"".join(f'<option>{escape(p)}</option>' for p in PLATFORMS)}
        </select>
      </label>
      <div class="membership-credit-controls" id="membership-credit-controls" hidden>
        <label class="record-filter">生成规格<select id="membership-credit-spec">
          {"".join(f'<option value="{i}">{escape(label)}</option>' for i, label in enumerate(CANVAS["columns"]))}
        </select></label>
        <label class="record-filter">产能周期<select id="membership-credit-period">
          {"".join(f'<option value="{key}">{label}</option>' for key, label, _, _ in PERIODS)}
        </select></label>
        <span>Seedance 2.5 · 16:9 · 全能参考 · {SEC_PER_CLIP} 秒/次</span>
      </div>{back_link}
    </div>
    {table([("平台", None), ("会员", None), ("积分与产能", None), ("月付", None), ("季付", None), ("年付", None)], membership_rows, "tw records-table")}
    <p class="canvas-footnote">按基础额度估算整条视频。分月发放的全周期产能按月取整，一次到账的按全期额度取整。</p>
  </div>
</details>
"""

canvas_model_names = ("标准版", "Flash", "样片")
canvas_states = {"会员解锁": "需会员", "画布未显示": "画布未显示", "仅 480p": "仅 480p"}


def canvas_table(rows, label):
    headers = "".join(
        f'<th scope="col" data-canvas-column="{i // 2}">'
        f'<span class="canvas-all-label">{canvas_model_names[i // 2]} </span>{RESOLUTIONS[i % 2]}</th>'
        for i in range(6)
    )
    return (f'<div class="tw records-table canvas-table"><table aria-label="{label}">'
            f'<thead><tr><th scope="col">平台</th>{headers}</tr></thead><tbody>{rows}</tbody></table></div>')


canvas_rows = ""
canvas_cost_rows = ""
sample_rows = "".join(
    f'<tr id="sample-{escape(s["id"])}"><td>{escape(s["platform"])}</td><td>{escape(s["spec"])}</td><td>{escape(s["value"])}</td>'
    f'<td style="white-space:normal">{escape(s["detail"])}</td><td>{source_link(s["kind"], s["url"])}</td></tr>'
    for s in CANVAS["samples"]
)
for plat, readings in CANVAS["rows"].items():
    display = DISPLAY_NAMES.get(plat, plat)
    platform_label = f'{plogo(plat, "comparison-mark")}{display}'
    samples = [s for s in CANVAS["samples"] if s["platform"] == plat]
    if samples:
        platform_label += (f'<small class="canvas-meta"><a href="#sample-{samples[0]["id"]}">'
                           f'{len(samples)} 条样本</a></small>')
    cells = []
    for i, reading in enumerate(readings):
        column = f'data-canvas-column="{i // 2}"'
        links = "".join(
            f'<small class="canvas-meta"><a href="#sample-{s["id"]}">样本 · {escape(s["value"])}</a></small>'
            for s in samples if CANVAS["columns"][i] in s.get("relatedSpecs", [])
        )
        if isinstance(reading, str):
            cells.append(f'<td {column}><span class="canvas-state">{escape(canvas_states.get(reading, reading))}</span>{links}</td>')
            continue
        credits = reading["credits"] if isinstance(reading, dict) else reading
        note = ""
        if isinstance(reading, dict):
            if "original" in reading:
                note = f'<small class="canvas-meta">原 <s>{reading["original"]:,}</s></small>'
            if "sourceDate" in reading:
                note = f'<small class="canvas-meta">留档 · {escape(reading["sourceDate"])}</small>'
            if "label" in reading:
                note = (f'<small class="canvas-meta">{source_link(reading["label"], reading["url"])}'
                        f' · {escape(reading["date"])}</small><small class="canvas-meta">{escape(reading["detail"])}</small>')
        minute_credits = credits * PER_MINUTE
        cells.append(f'<td {column} data-canvas-credit="{credits}" data-canvas-minute-credit="{minute_credits:g}">'
                     f'<strong>{minute_credits:,.0f} 积分/分钟</strong>'
                     f'<small class="canvas-meta">{SEC_PER_CLIP} 秒扣 {credits:,} 分</small>{note}{links}</td>')
    canvas_rows += f'<tr><th scope="row">{platform_label}</th>{"".join(cells)}</tr>'
    for key, label, months, _ in PERIODS:
        options = [r for r in COMPARISON_ROWS if r["plat"] == plat and key in r["byP"]]
        cells = []
        for i, reading in enumerate(readings):
            column = f'data-canvas-column="{i // 2}"'
            quotes = [r["byP"][key] for r in options if applies_to(reading, r["tier"], key)]
            per_credit = min((Decimal(str(q["payCNY"])) / (q["cr"] * months) for q in quotes), default=None)
            if options and not quotes:
                cells.append(f'<td {column}><span class="canvas-state">该周期缺少适用费率</span></td>')
                continue
            if isinstance(reading, str) or per_credit is None:
                status = f'无{label}' if per_credit is None else canvas_states.get(reading, reading)
                cells.append(f'<td {column}><span class="canvas-state">{escape(status)}</span></td>')
                continue
            credits = reading["credits"] if isinstance(reading, dict) else reading
            price = per_credit * credits
            provenance = '<small class="canvas-meta">扣分沿用留档</small>' if isinstance(reading, dict) and "sourceDate" in reading else ""
            if isinstance(reading, dict) and "label" in reading:
                provenance = f'<small class="canvas-meta">{escape(reading["label"])} · {escape(reading["detail"])}</small>'
            minute_cost = price * Decimal(str(PER_MINUTE))
            cells.append(f'<td {column} data-canvas-cost="{cents(price)}" data-canvas-minute-cost="{cents(minute_cost)}">'
                         f'<strong>¥{f2(minute_cost)}/分钟</strong>'
                         f'<small class="canvas-meta">{SEC_PER_CLIP} 秒 ¥{f2(price)}</small>{provenance}</td>')
        canvas_cost_rows += (
            f'<tr data-canvas-period="{key}"><th scope="row">{platform_label}'
            f'<small class="canvas-unfiltered-period"> · {label}</small></th>{"".join(cells)}</tr>'
        )
CANVAS_DETAILS = f"""
<details id="canvas-comparison">
  <summary>画布扣分与每分钟成本<span class="chev">›</span></summary>
  <div class="dbody" id="canvas-data">
    <p class="canvas-context">参考规格为 Seedance 2.5、16:9、全能参考、{SEC_PER_CLIP} 秒/次。每分钟指标按相同任务的累计时长折算。</p>
    <div class="canvas-controls" hidden>
      <label class="record-filter">模型<select id="canvas-model">
        {"".join(f'<option value="{i}">{name}</option>' for i, name in enumerate(canvas_model_names))}
      </select></label>
      <label class="record-filter">对比项<select id="canvas-measure">
        <option value="credits">每分钟积分</option><option value="cost">每分钟成本</option>
      </select></label>
      <div id="canvas-period-field" hidden><label class="record-filter">会员周期<select id="canvas-period">
        {"".join(f'<option value="{key}">{label}</option>' for key, label, _, _ in PERIODS)}
      </select></label></div>
    </div>
    <div data-canvas-view="credits">
      {canvas_table(canvas_rows, "各分辨率的分钟积分与原始任务扣分")}
      <p class="canvas-footnote">「需会员」表示采集账号看不到扣分。划线数字为画布当时显示的原扣分。</p>
    </div>
    <div data-canvas-view="cost">
      {canvas_table(canvas_cost_rows, "各平台各周期理论最低每分钟成本")}
      <p class="canvas-footnote">这里按每积分价格折算理论费率，未扣除不足一条的余分。榜单按整条任务计算产能，金额为人民币。</p>
    </div>
    <h3>其他规格与用户样本</h3>
    <p>以下记录保留原始时长、画幅和参考素材条件，仅供查阅。</p>
    {table([("平台", None), ("任务规格", None), ("积分", None), ("适用条件", None), ("来源", None)], sample_rows, "tw records-table")}
    <a class="canvas-proof" href="#pricing-evidence">查看会员页与画布截图</a>
  </div>
</details>
"""


src_rows = "".join(
    f'<tr><td>{source_link(x["page"], x.get("url"))}</td><td style="white-space:normal">{escape(x["data"])}</td></tr>'
    for x in COST["sources"])

review_rows = ""
for plat, review in REVIEW.items():
    state = BASELINE_READINGS[plat]
    reading_label = f'{CPV[plat]:,}' if plat in CPV else canvas_states.get(state, state)
    reading_date = state.get("sourceDate") if isinstance(state, dict) else None
    date_label = (f'<br><small>{reading_date or review["creditDate"]}'
                  f'{" 留档" if reading_date else ""}</small>' if plat in CPV else "")
    if isinstance(state, dict) and "label" in state:
        date_label = f'<br><small>{escape(state["date"])} · {escape(state["label"])}</small>'
    note = review.get("creditNote", "")
    sources = " · ".join(source_link(s["label"], s["url"]) for s in review.get("priceSources", []))
    review_rows += (
        f'<tr><td>{source_link(plat, review["url"])}'
        f'<br><small>报价 {review["priceDate"]}</small></td>'
        f'<td style="white-space:normal">{escape(review["pricingNote"])}'
        + (f'<br><small>{sources}</small>' if sources else "")
        + (f'<br><small>{escape(note)}</small>' if note else "")
        + f'</td><td class="num">{reading_label}{date_label}</td></tr>'
    )

REVIEW_DETAILS = f"""
<details id="pricing-sources" style="margin:14px 0">
  <summary>平台报价与积分来源<span class="chev">›</span></summary>
  <div class="dbody">
    {table([("平台官网", None), ("价格口径与采集说明", None), (BASELINE_LABEL + " / 30 秒", None)], review_rows, "tw")}
  </div>
</details>
""" if REVIEW else ""

EVIDENCE = COST.get("evidence", [])
evidence_cards = {platform: [] for platform in REVIEW}
for shot in EVIDENCE:
    name = shot["file"]
    if os.path.basename(name) != name or not os.path.isfile(os.path.join(ROOT, "img", "pricing", name)):
        raise ValueError(f"截图文件不存在：{name}")
    caption = escape(f'{shot["platform"]} · {shot["label"]} · {shot["date"]}')
    src = f'img/pricing/{escape(name, quote=True)}'
    evidence_cards[shot["platform"]].append(
        f'<figure class="proof-shot"><a href="{src}" target="_blank" rel="noopener">'
        f'<img src="{src}" alt="{caption}" loading="lazy" decoding="async"></a>'
        f'<figcaption>{caption}</figcaption></figure>'
    )
evidence_groups = "".join(
    f'<details class="proof-group" id="evidence-{index}"><summary>{plogo(plat, "comparison-mark")}'
    f'{escape(DISPLAY_NAMES.get(plat, plat))}<small>{len(cards)} 张</small><span class="chev">›</span></summary>'
    f'<div class="dbody"><p>{source_link("官方会员或活动入口", REVIEW[plat]["url"])}</p><div class="proof-grid">'
    f'{"".join(cards)}</div></div></details>'
    for index, (plat, cards) in enumerate(evidence_cards.items(), 1) if cards
)
EVIDENCE_DETAILS = f"""
<details id="pricing-evidence" style="margin:14px 0">
  <summary>会员页与画布截图 · {len(EVIDENCE)} 张<span class="chev">›</span></summary>
  <div class="dbody">
    <p>采集日期见各截图图注。点击平台展开，点击图片可查看原尺寸。</p>
    {evidence_groups}
  </div>
</details>
""" if evidence_groups else ""

# ═══════════ 平台级周期对照 ═══════════
pp_rows = ""
for _x in PERIOD_PLAT:
    if not _x["hasQ"]:
        _tag, _jlbl, _adv, _q = "v-warn", "未收录季付", "以可核实的周期报价为准", "—"
    elif _x["trapN"]:
        _tag, _jlbl = "v-bad", f'{_x["trapN"]} 档倒挂'
        _adv = "有档位承诺越久越贵，<b>买前先比对短周期</b>"
        _q = f'{_x["qLo"]:.2f}–{_x["qHi"]:.2f}×'
    else:
        _tag, _jlbl, _adv = "v-good", "未发现倒挂", "按预计使用时长选择周期"
        _q = f'{_x["qLo"]:.2f}–{_x["qHi"]:.2f}×'
    pp_rows += (
        f'<tr><td><span class="dot" style="background:{_x["color"]}"></span>{_x["plat"]}</td>'
        f'<td class="num">{_x["yLo"]:.2f}–{_x["yHi"]:.2f}×</td>'
        f'<td class="num">{_q}</td>'
        f'<td class="ctr"><span class="tag {_tag}">{_jlbl}</span></td>'
        f'<td style="white-space:normal">{_adv}</td></tr>')

trap_rows = ""
for _t in TRAPS:
    _r = _t["row"]
    trap_rows += (
        f'<tr><td><span class="dot" style="background:{_r["color"]}"></span>{_r["plat"]}</td>'
        f'<td>{tname(_r)}</td>'
        f'<td class="ctr"><span class="tag v-bad">{_t["long"]} 比 {_t["short"]} 贵</span></td>'
        f'<td class="num">¥{f2(_r["byP"][_t["lkey"]]["perVideo"])} '
        f'<s>vs ¥{f2(_r["byP"][_t["skey"]]["perVideo"])}</s></td>'
        f'<td class="num neg">+{_t["pct"]*100:.1f}%</td>'
        f'<td class="num">¥{_t["longPay"]:,.0f} <s>vs ¥{_t["shortPay"]:,.0f}</s></td></tr>')

# ═══════════ 全场极值（首页与成本页共用）═══════════
_best = min(ROWS, key=lambda r: r["perVideo"])
_second = sorted(ROWS, key=lambda r: r["perVideo"])[1]
_mid = next(r for r in ROWS if r["plat"] == "小云雀" and r["tier"] == "高级会员"
            and r["monthly"] == 12000)
_top = max(LADDER, key=lambda x: x["hi"])["row"]
_hg = min((r for r in ROWS if r["plat"] == "Higgsfield"), key=lambda r: r["perVideo"])


# ═══════════ KPI 条（每个周期各一套）═══════════
# 不同周期的「最优档」往往不是同一个档位，所以 KPI 必须跟着周期换，
# 不能拿年付的数字在季付/月付下继续显示。
def kpis_for(key):
    cand = [r for r in ROWS if key in r["byP"]]
    if not cand:
        return []
    best = min(cand, key=lambda r: r["byP"][key]["perVideo"])
    worst = max(cand, key=lambda r: r["byP"][key]["perVideo"])

    def cheapest_for(n, stack=1):
        ok = []
        for r in cand:
            cap = r["byP"][key]["cap"]
            if cap <= 0:
                continue
            cnt = int(math.ceil(n / cap - 1e-9))
            if cnt <= stack:
                ok.append((cnt * r["byP"][key]["payCNY"], cnt, r))
        if not ok:
            return None
        tot, cnt, r = min(ok, key=lambda x: x[0])
        return {"row": r, "total": tot, "cnt": cnt}

    # 首卡把「周期」写进措辞 —— 用户在季付页看到 ¥30.00，必须知道
    # 这是「¥8,189 换 273 条」的单价，而不是某个孤立的月单价。
    # 已决定周期的用户关心的就是「这一笔钱在本周期内买到了什么」。
    _b = best["byP"][key]
    _pn = {"y": "年付", "q": "季付", "m": "月付"}[key]
    _mo = {"y": 12, "q": 3, "m": 1}[key]
    # 卡片只有约 12 个汉字宽，所以拆成两行：
    #   标签行＝「季付最优 · 即梦超级」  说明行＝「¥8,189 换 273 条」
    # 档位名去掉「会员」与积分档后缀（表里有全称），否则两行都放不下。
    _short = best["tier"].replace("会员", "")
    out = [(f'{_pn}最优 · {best["plat"]}{_short}', f'¥{f2(_b["perVideo"] * PER_MINUTE)}/分钟',
            f'{money(_b["payCNY"])} 换 {_b["periodCap"] / PER_MINUTE:,.1f} 分钟', True)]
    _u = {"y": "/年", "q": "/季", "m": "/月"}[key]
    for n in (30, 90):
        lbl = f"{n / PER_MINUTE:g} 分钟/月 · 最省"
        c = cheapest_for(n)
        if c:
            # data-n 供前端按产能口径幂等重建标签 —— 没有它就只能单向替换，
            # 切回「每月」时标签再也回不去
            out.append((f'<span data-n="{n}">{lbl}</span>', f'{money(c["total"])}<i class="u">{_u}</i>',
                        f'{c["row"]["plat"]} {tname(c["row"])}'
                        + (f' × {c["cnt"]}' if c["cnt"] > 1 else ''), False))
    hg = [r for r in cand if r["plat"] == "Higgsfield"]
    if hg:
        hb = min(hg, key=lambda r: r["byP"][key]["perVideo"])
        out.append(("海外平台溢价",
                    f'{hb["byP"][key]["perVideo"] / best["byP"][key]["perVideo"]:.2f}×',
                    f'Higgsfield {hb["tier"]}', False))
    out.append(("最差 ÷ 最省",
                f'{worst["byP"][key]["perVideo"] / best["byP"][key]["perVideo"]:.2f}×',
                f'{worst["plat"]} {tname(worst)}', False))
    return out


KPI_SETS = {k: kpis_for(k) for k, _l, _m, _f in PERIODS}
def _period_wins():
    """逐档位比三周期，统计各周期「最便宜」的胜出次数。

    两个必须的额外口径：
    - 只统计该档位真实提供的周期（Seko 无季付、Higgsfield 无季付）
    - 月付积分可能与年付不同（即梦标准会员），故分开取 cr
    """
    win = {"y": 0, "q": 0, "m": 0}
    q_total = q_lose_m = 0
    for row in ROWS:
        v = {key: price["perVideo"] for key, price in row["byP"].items()}
        if len(v) < 2:
            continue
        win[min(v, key=v.get)] += 1
        if "q" in v and "m" in v:
            q_total += 1
            if v["m"] < v["q"]:
                q_lose_m += 1
    return win, q_total, q_lose_m


PWIN, Q_TOTAL, Q_LOSE_M = _period_wins()


def _champ(key):
    pool = [r for r in ROWS if key in r["byP"]]
    return min(pool, key=lambda r: r["byP"][key]["perVideo"])


CHAMP = {k: _champ(k) for k in "yqm"}

# 跨周期卡：时点结论不随「当前周期」变，故三组都带同一份。
# 只放 KPI 里没有的信息 —— 月付冠军（KPI 只在年付档位下给单条最优）与季付结论。
_MC = CHAMP["m"]; _YB = CHAMP["y"]
_MCQ = _MC["byP"]["m"]["perVideo"]; _YBQ = _YB["byP"]["y"]["perVideo"]
EXTRA_KPI = (
    f'<div class="kb"><s>月付满产最低</s><b>¥{_MCQ * PER_MINUTE:,.2f}/分钟</b>'
    f'<em>{_MC["plat"]} {tname(_MC)}</em></div>'
    f'<div class="kb"><s>季付比月付便宜</s>'
    f'<b>{sum(1 for r in ROWS if "q" in r["byP"] and "m" in r["byP"] and r["byP"]["q"]["perVideo"] < r["byP"]["m"]["perVideo"] - 1e-9)} / {Q_TOTAL} 档</b>'
    f'<em>同一档位的满产每分钟成本</em></div>'
)

KPI_BARS = ""
for _k, _lbl, _mo, _f in PERIODS:
    _cells = "".join(
        f'<div class="kb{" hi" if _hi else ""}"><s>{_t}</s><b>{_v}</b><em>{_sub}</em></div>'
        for _t, _v, _sub, _hi in KPI_SETS[_k]) + EXTRA_KPI
    KPI_BARS += f'<div class="kbar{" on" if _k == _DEFAULT_K else ""}" data-kbar="{_k}">{_cells}</div>\n'

# ═══════════ 反查结果的服务端初始态（N=30）═══════════
_init_s = best_single(CQ_DEFAULT, _DEFAULT_K)
_init_c = best_combo(CQ_DEFAULT, _DEFAULT_K)
_init_minutes = CQ_DEFAULT * MONTHOF[_DEFAULT_K] / PER_MINUTE
_init_combo_html = ""
if _init_s:
    _init_combo_html += (
        f'<tr><td>单一账号最省<br><span class="sub">1 个平台 · 1 个账号</span></td>'
        f'<td data-l="档位组合"><span class="dot" style="background:{_init_s["row"]["color"]}"></span>'
        f'{_init_s["row"]["plat"]} {tname(_init_s["row"])}'
        f'{" × " + str(_init_s["n"]) if _init_s["n"] > 1 else ""}</td>'
        f'<td class="num strong" data-l="该周期支出">{money(_init_s["total"])}</td>'
        f'<td class="num" data-l="实际产能">{_init_s["cap"] / PER_MINUTE:.1f} 分钟/月</td>'
        f'<td class="num" data-l="每分钟成本">¥{_init_s["total"] / _init_minutes:,.2f}</td></tr>')
if _init_c:
    _lbl = '<span class="combo-plus">+</span>'.join(
        f'<span class="dot" style="background:{u["r"]["color"]}"></span>'
        f'{u["r"]["plat"]} {tname(u["r"])}'
        f'{" × " + str(u["n"]) + " 个账号" if u["n"] > 1 else ""}' for u in _init_c["items"])
    _acct = sum(u["n"] for u in _init_c["items"])
    _np = len({u["r"]["plat"] for u in _init_c["items"]})
    _init_combo_html += (
        f'<tr><td>组合订阅最省<br><span class="sub">可跨平台 + 同平台多账号</span></td>'
        f'<td data-l="档位组合">{_lbl}<span class="combo-note">共 {_acct} 个账号 · {_np} 个平台</span></td>'
        f'<td class="num strong" data-l="该周期支出">{money(_init_c["total"])}</td>'
        f'<td class="num" data-l="实际产能">{_init_c["cap"] / PER_MINUTE:.1f} 分钟/月 '
        f'<span class="sub">合计产能</span></td>'
        f'<td class="num" data-l="每分钟成本">¥{_init_c["total"] / _init_minutes:,.2f}</td></tr>')



GLOS_JSON = json.dumps({x["k"]: {"t": x["t"], "s": x["s"], "l": x["l"]}
                        for x in GLOSSARY["terms"]}, ensure_ascii=False)


INTRO = """
<div id="intro" role="dialog" aria-modal="true" aria-label="新手引导">
  <div class="icard">
    <button type="button" class="ix" aria-label="跳过引导">\u2715</button>

    <div class="is on">
      <div class="ieyebrow">01 / 这是什么</div>
      <h2>用统一规格比较视频成本</h2>
      <p>各平台的积分价值不同。先选模型、画质和用量，再按实付金额、每月积分和画布扣分计算。</p>
    </div>

    <div class="is">
      <div class="ieyebrow">02 / 怎么看</div>
      <h2>从成本榜找到合适的档位</h2>
      <ul>
        <li>打开「筛选」，填写每月用量或预算。</li>
        <li>用榜单比较首期实付、月产能和每条成本。</li>
        <li>点档位旁的加号，把两到四档放在一起比。</li>
      </ul>
    </div>

    <div class="is">
      <div class="ieyebrow">03 / 看之前请知道</div>
      <h2>核对价格和扣分依据</h2>
      <ul>
        <li>在会员报价页查看采集日期和活动条件。</li>
        <li>成本榜按单账号和基础积分计算。</li>
        <li>画布扣分待核实时，可先比较报价和每月积分。</li>
      </ul>
    </div>

    <div class="ifoot">
      <div class="idots"><i class="idot on"></i><i class="idot"></i><i class="idot"></i></div>
      <div class="ibtns">
        <button type="button" class="ibtn iprev" style="visibility:hidden">上一步</button>
        <button type="button" class="ibtn pri inext">下一步</button>
      </div>
    </div>
  </div>
</div>
"""


GUIDE = """
<div class="guide" id="guide">
  <span class="g-lead">第一次来？</span>
  <span class="g-step">① 先看上面的结论条</span>
  <span class="g-step">② 拖动「月产量」看你的场景</span>
  <span class="g-step">③ 看不懂的词点一下就有解释</span>
  <a href="glossary.html" class="g-link">术语表</a>
  <button type="button" class="g-x" id="guideX">不再提示</button>
</div>
"""


THEME_SCRIPT = """
(function(){
  const root = document.documentElement;
  const browserColor = document.querySelector('meta[name="theme-color"]');
  function applyTheme(theme){
    root.dataset.theme = theme;
    browserColor.content = theme === 'light' ? '#ffffff' : '#0f1113';
  }
  try {
    applyTheme(localStorage.getItem('caliber.theme') === 'dark' ? 'dark' : 'light');
  } catch (_) {}
  document.addEventListener('DOMContentLoaded', () => {
    const toggle = document.getElementById('theme-toggle');
    function updateToggle(){
      const label = root.dataset.theme === 'dark' ? '切换到浅色模式' : '切换到深色模式';
      toggle.setAttribute('aria-label', label);
      toggle.title = label;
    }
    toggle.addEventListener('click', () => {
      const theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
      applyTheme(theme);
      try { localStorage.setItem('caliber.theme', theme); } catch (_) {}
      updateToggle();
    });
    updateToggle();
    toggle.hidden = false;
  });
})();
"""


def page(title, desc, nav_html, body, cost_js=False, canon=None, extra_css="", extra_js="", self_imgs=False):
    if canon is None:
        # A missing URL can be nested several levels below the site root.
        nav_html, body = (re.sub(r'href="([a-z]+\.html)', r'href="/\1', part) for part in (nav_html, body))
    main_tag = re.search(r"<main\b[^>]*>", body)
    skip_link = ""
    if main_tag:
        target = re.search(r'\bid="([^"]+)"', main_tag[0])
        main_id = target[1] if target else "main-content"
        attributes = ' tabindex="-1"' if target else f' id="{main_id}" tabindex="-1"'
        body = body[:main_tag.end() - 1] + attributes + body[main_tag.end() - 1:]
        skip_link = f'<a class="site-skip" href="#{main_id}">跳到主要内容</a>'
    js = JS.replace("__COST__", COST_JS) if cost_js else JS.replace("__COST__", "")
    js = js.replace("__MAX_STACK__", str(MAX_STACK))
    js = js.replace("__GLOS__", GLOS_JSON).replace("__DEFK__", _DEFAULT_K).replace("__SECCLIP__", str(SEC_PER_CLIP))
    if cost_js:
        js = js.replace("__PLANS__", json.dumps(
            [{"plat": r["plat"], "tier": r["tier"], "label": r["label"], "color": r["color"],
              # pc = 各周期实付（折 CNY）；cp = 各周期月产能。缺该周期则为 null
              "pc": {k: (round(r["byP"][k]["payCNY"], 2) if k in r["byP"] else None) for k in "yqm"},
              "totalClips": {k: p["periodCap"] for k, p in r["byP"].items()},
              "cp": {k: (r["byP"][k]["cap"] if k in r["byP"] else None) for k in "yqm"}}
             for r in ROWS], ensure_ascii=False))
        js = js.replace("__PTN__", json.dumps(MAIN_N, ensure_ascii=False))
        js = js.replace("__CDATA__", json.dumps(
            [{"p": r["plat"], "t": r["tier"], "l": r["label"], "c": r["color"],
              "n": DISPLAY_NAMES.get(r["plat"], r["plat"]), "a": membership_anchor(r["plat"]),
              "lg": PLAT_LG[r["plat"]], "mk": PLAT_MONO.get(r["plat"], ""),
              "rk": {k: r["byP"][k]["rank"] for k in r["byP"]},
              "v": {k: ([r["byP"][k]["perVideo"], r["byP"][k]["cap"],
                         r["byP"][k]["perVideo"] / SEC_PER_CLIP,
                         r["byP"][k]["payCNY"], r["byP"][k]["periodCap"]] if k in r["byP"] else None)
                    for k in "yqm"}}
             for r in ROWS], ensure_ascii=False))
    # ── 分享卡片 ──
    # 站点的定位是「定向分享文档」（全站 noindex + robots Disallow），
    # 所以**链接被贴出去是唯一入口**，缩略图直接决定点开率。
    # og:image 用【同源绝对地址】：og 规范要求绝对 URL（微信等抓取器不解析相对路径），
    # 但 /og.png 仍是本站自己的资源，不产生跨域请求 —— 与「零外部请求」原则不冲突。
    # canon = 该页的**干净 URL**（CF Pages 会把 /cost.html 308 跳到 /cost，
    # canonical 必须取后者）；为 None 的页面（404）不发卡片：不给错误页做分享预览。
    imgsrc = " 'self'" if self_imgs else ""
    og_extra = ""
    if canon is not None:
        og_extra = f"""<meta property="og:type" content="website">
<meta property="og:site_name" content="{BRAND}">
<meta property="og:locale" content="zh_CN">
<meta property="og:url" content="{SITE_URL}/{canon}">
<meta property="og:image" content="{SITE_URL}/og.png">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{BRAND} — {SITE['tagline']}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{BRAND} · {title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{SITE_URL}/og.png">
"""
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="format-detection" content="telephone=no,email=no,address=no">
<meta name="theme-color" content="#ffffff">
<meta name="color-scheme" content="light dark">
<meta name="description" content="{desc}">
<meta property="og:title" content="{BRAND} · {title}">
<meta property="og:description" content="{desc}">
{og_extra}<title>{BRAND} · {title}</title>
<link rel="icon" type="image/svg+xml" sizes="any" href="{FAVICON_URL}">
<link rel="apple-touch-icon" href="{FAVICON_URL}">
<!-- ============================================================
     {FP_WORK}　|　{FP_EDITION}
     {COPY}
     数据更新日期：{UPDATED}　作者：{OWNER}
     {TERMS}
     ============================================================ -->
<meta name="author" content="{OWNER}">
<meta name="copyright" content="{COPY}">
<meta name="rights" content="{TERMS}">
<meta name="dcterms.rights" content="{COPY}">
<meta name="fingerprint" content="{FP_WORK}">
<meta name="edition" content="{FP_EDITION}">
<meta name="robots" content="noindex, nofollow, noarchive, nosnippet, noimageindex, notranslate, noai, noimageai">
<meta name="googlebot" content="noindex, nofollow, noarchive, nosnippet, noimageindex">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:{imgsrc}; font-src 'self'; connect-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'">
<meta http-equiv="X-Content-Type-Options" content="nosniff">
<meta name="referrer" content="no-referrer">
<script>{THEME_SCRIPT}</script>
<style>{sub_css(CSS)}{extra_css}{PLATFORM_MARK_CSS}{TYPE_FONT_CSS if canon is not None else TYPE_FONT_CSS.replace('url("fonts/', 'url("/fonts/')}</style></head><body>

{promo()}
{skip_link}
{nav_html}
{body}

{INTRO}
<script>{js}{extra_js}</script>
</body></html>"""


METRIC_IDX = {"cost": 0, "cap": 1, "sec": 2, "pay": 3}
METRIC_LOW = {"cost": True, "cap": False, "sec": True, "pay": True}   # 越低越好?
METRIC_UNIT = {"cost": "元/分钟", "cap": "分钟/月", "sec": "元/秒", "pay": "元"}
# 两轴＝（月产能 × 当前指标），两个轴都按【优度】画 —— 右上角永远最好。
# ⚠ 曾经的配对是「该周期实付 × 当前指标」，但实付与产能强正相关：
#   花得多才做得多，于是点云从左上斜到右下，**【右上角是空的】**，
#   与用户「右上角最厉害」的直觉冲突。
#   换成「产能 × 单条成本」后，最优档位（便宜且能做）真正落在右上角。
#   指标本身就是「月产能」时，Y 用单条成本 —— 否则 X≡Y 退化成对角线。
PARETO_AXES = {"cost": ("cap", "cost"), "cap": ("cap", "cost"),
               "sec": ("cap", "sec"), "pay": ("cap", "pay")}


def _title(m):
    return METRIC_LBL[m]


def _fmt_axis(metric, v):
    if metric == "cost":
        return f"¥{v * PER_MINUTE:,.2f}/分钟"
    if metric == "cap":
        return f"{v / PER_MINUTE:,.2f} 分钟"
    if metric == "sec":
        return f"{v:.3f}"
    return money(v)


def pareto_block(key="y", metric="cost"):
    """帕累托散点（服务端渲染）。

    ⚠ 归一化与前沿判定必须与前端 renderPareto() 完全一致，
      否则首页（静态渲染）与全清单页（JS 重绘）会画出两张不同的图。
    """
    mx, my = PARETO_AXES[metric]
    pts = []
    for r in ROWS:
        p = r["byP"].get(key)
        if not p or p["payCNY"] <= 0 or p["cap"] <= 0:
            continue
        vec = [p["perVideo"], p["cap"], p["perVideo"] / SEC_PER_CLIP, p["payCNY"]]
        pts.append({"r": r, "x": vec[METRIC_IDX[mx]], "y": vec[METRIC_IDX[my]]})
    if len(pts) < 2:
        return ""

    def norm(vals):
        lo, hi = min(vals), max(vals)
        # 跨度 ≥3 倍用对数：实付跨度可达 250×，线性会把低价段压成一条竖线
        log = (lo > 0 and hi / lo >= 3)
        if log:
            a, b = math.log(lo), math.log(hi)
            return [((math.log(v) - a) / ((b - a) or 1)) for v in vals], True
        return [((v - lo) / ((hi - lo) or 1)) for v in vals], False

    xs_raw = [q["x"] for q in pts]
    ys_raw = [q["y"] for q in pts]
    xp, xlog = norm(xs_raw)
    yp, ylog = norm(ys_raw)
    # 优度：X 越低越好则翻转
    bx = [(1 - t) if METRIC_LOW[mx] else t for t in xp]
    by = [(1 - t) if METRIC_LOW[my] else t for t in yp]
    for i, q in enumerate(pts):
        q["bx"], q["by"] = bx[i], by[i]
        # ⚠ 位置用【优度】而不是原始数值：两轴统一「越右/越上越好」。
        #   按原始值映射时，成本类指标（越低越好）会让最优点落在左下角，与直觉相反。
        #   内缩 3%~97%：点宽 19px 且 translate(-50%) 居中，直接映射 0~100 会让边缘点探头。
        q["px"], q["py"] = 3 + bx[i] * 94, 3 + by[i] * 94
        q["xlog"], q["ylog"] = xlog, ylog

    # 连线机制已按用户要求移除，只保留散点与交互。
    out = ""
    # 名次必须与上方列表一致：用【当前指标】在该周期下的排名，而不是全局年付名次。
    _mi = METRIC_IDX[metric if metric != "pay" else "pay"]
    _vm = {id(q): [q["r"]["byP"][key]["perVideo"], q["r"]["byP"][key]["cap"],
                   q["r"]["byP"][key]["perVideo"] / SEC_PER_CLIP,
                   q["r"]["byP"][key]["payCNY"]][_mi] for q in pts}
    _rankof = {}
    for _i, _q in enumerate(sorted(pts, key=lambda z: -_vm[id(z)]
                                   if metric == "cap" else _vm[id(z)]), 1):
        _rankof[id(_q)] = _i
    # ⚠ 按名次【倒序】绘制：并列同坐标的点会重叠，先画名次差的、后画名次好的，
    #   保证 rank 1 在最上层可见。
    for q in sorted(pts, key=lambda z: -_rankof[id(z)]):
        r = q["r"]
        sub = f' · {r["label"]}' if r.get("label") else ""
        rk = _rankof[id(q)]
        out += (f'<span class="pp{" rk1" if rk == 1 else ""}" '
                f'data-k="{r["plat"]}|{r["tier"]}|{r.get("label","")}" data-rk="{rk}" '
                f'style="left:{q["px"]:.2f}%;bottom:{q["py"]:.2f}%">'
                f'<i class="{PLAT_LG[r["plat"]]}"></i>'
                f'<b>{r["plat"]} {r["tier"]}{sub}'
                f'<s>第 {rk} 名 · {_fmt_axis(mx, q["x"])} · {_fmt_axis(my, q["y"])}</s></b></span>')

    x_lo, x_hi = min(xs_raw), max(xs_raw)
    _better = "更省" if METRIC_LOW[mx] else "更多"
    _worse = "更贵" if METRIC_LOW[mx] else "更少"
    # 轴已按优度反转：左端＝最差值，右端＝最优值
    xl = (f'<span id="px0">← {_worse} {_fmt_axis(mx, x_hi)}</span>'
          f'<span id="px1">{_fmt_axis(mx, x_lo)} {_better} →</span>')
    yl = f'纵轴＝{_title(my)}（{"越上越省" if METRIC_LOW[my] else "越上越多"}）'
    return ('<div class="pareto">'
            f'<div class="phd" id="paretoHd"><b>同样的预算，能换到什么</b>'
            f'<span>两个轴都是<b style="color:#D1FE17">越右／越上越好</b> —— '
            f'<i>右上角＝又能做又便宜</i>，左下角＝又贵又做不动。'
            f'横轴＝月产能（越右越多）｜{yl}｜每个点是一个档位。悬停看真实数值，也可与下方排名列表互相联动</span></div>'
            f'<div class="pplot" id="pplot" data-metric="{metric}">'
            f'<span class="pcorner" aria-hidden="true">最好 ↗</span>{out}</div>'
            f'<div class="pfoot">{xl}</div></div>')



# 手机端底部抽屉的头：把手 + 标题 + 关闭。
# ⚠ 之前没有它 —— 抽屉一打开就盖住底部「调整」按钮，遮罩只剩顶部一条，
#   用户找不到任何关闭入口，等于被困在抽屉里。
SHEET_HEAD = ('<div class="sheet-hd"><span class="grab"></span>'
              '<b>调整筛选</b>'
              '<button type="button" class="sheet-x" id="sheetX" '
              'aria-label="收起筛选">\u2715</button></div>')

# 侧栏平台筛选按钮（成本页与全清单页共用）
SIDE_PLAT = "".join(
    f'<button type="button" class="pfb on" data-p="{p["plat"]}">'
    f'{plogo(p["plat"], "pfbi")}{p["plat"]}</button>' for p in PLAT_SUM)
NTIER = len({r["tier"] for r in ROWS})

cycles_body = f"""
<main class="cycle-report" data-skip-intro>
  <header class="compare-heading">
    <div>
    <h1>会员周期排名</h1>
    <p>{SPEC}</p>
    <p class="compare-snapshot">数据快照 <time datetime="{UPDATED}">{UPDATED}</time></p>
    </div>
    <nav class="compare-jump-links" aria-label="详细排名目录">
      <a href="index.html#benchmark-board">规格成本榜</a><a href="cost.html#compare-records-title">数据来源</a>
    </nav>
  </header>
  <div class="cycle-periods" id="cycSeg" role="group" aria-label="会员周期">
    <button type="button" class="on" data-k="m" aria-pressed="true"><b>月付</b><span>1 个月</span></button>
    <button type="button" data-k="q" aria-pressed="false"><b>季付</b><span>3 个月</span></button>
    <button type="button" data-k="y" aria-pressed="false"><b>年付</b><span>12 个月</span></button>
  </div>
  <div class="cycle-rank-board">
    <div class="cycle-toolbar">
      <div class="cycle-axis">
        <div class="segv" id="metricSeg" role="group" aria-label="排名指标">
          <button type="button" class="on" data-m="cost" aria-pressed="true">每分钟成本</button>
          <button type="button" data-m="cap" aria-pressed="false">每月可生成</button>
          <button type="button" data-m="sec" aria-pressed="false">元/秒</button>
          <button type="button" data-m="pay" aria-pressed="false">该周期实付</button>
        </div>
      </div>
      <label class="compare-search cycle-search">
        <input id="cycle-search" type="search" placeholder="搜索平台或档位" aria-label="搜索平台或档位" autocomplete="off">
      </label>
      <details class="rank-filters" id="rank-filters">
        <summary aria-controls="rank-filter-panel"><span class="compare-filter-mark" aria-hidden="true"></span>筛选</summary>
        <div id="rank-filter-panel" class="filter-popover" role="region" aria-labelledby="rank-filter-title">
          <header class="filter-popover-heading">
            <h2 id="rank-filter-title">排名筛选</h2>
            <button type="button" class="filter-popover-close" aria-label="关闭筛选"></button>
          </header>
          <div class="rank-controls">
  <div class="sgroup">
    <div class="sgt">产能显示单位</div>
    <div class="segv" id="capSeg2" role="group" aria-label="产能口径">
      <button type="button" class="on" data-cap="m" aria-pressed="true">每月</button>
      <button type="button" data-cap="p" aria-pressed="false">整个周期</button>
    </div>
  </div>
  <div class="sgroup" id="sgOrder">
    <div class="sgt">排序</div>
    <div class="segv segk" id="ordSeg" role="group" aria-label="排序">
      <button type="button" class="on" data-o="best" aria-pressed="true">最优在前<span class="filter-order-mark" aria-hidden="true"></span></button>
      <button type="button" data-o="worst" aria-pressed="false">最差在前<span class="filter-order-mark" aria-hidden="true"></span></button>
    </div>
  </div>
  <div class="sgroup" id="sgPlat">
    <div class="sgt">平台<span class="sgchip" id="cycPlatN">{len(PLAT_SUM)}/{len(PLAT_SUM)}</span></div>
    <div class="pf" id="cycPlat">{SIDE_PLAT}</div>
  </div>
          </div>
        </div>
      </details>
      <a href="glossary.html#xiangDuiZuiYou" class="cycle-method">怎么看排名</a>
      <button type="button" id="cycle-reset" class="cycle-method" hidden>清除筛选</button>
    </div>
    <header class="cycle-board-head">
      <div><h2 id="cycTitle">每分钟成本排名</h2><p class="vsub" id="cycSub">按整期可生成的完整任务折算每分钟成本。</p></div>
      <span id="cycChip" role="status">{MAIN_N[_DEFAULT_K]} 档</span>
      <span id="cycNow">每分钟成本 · 月付 · 最优在前</span>
    </header>
    <table class="cycle-matrix" id="cycle-matrix" aria-label="会员周期排名">
      <thead><tr>
        <th scope="col">排名</th><th scope="col">平台与档位</th>
        {"".join(f'<th scope="col"><button type="button" data-cycle-sort="{key}">{METRIC_LBL[key]}</button></th>' for key in CYCLE_COLUMNS)}
        <th scope="col">相对最优</th>
      </tr></thead>
      <tbody id="chart" data-bar-metric="cost">{chart_rows("cost", _DEFAULT_K)}</tbody>
    </table>
  </div>
  {pareto_block("y")}
  <p class="cycle-source-note">{BASELINE_NOTE}</p>

<details class="cycle-records">
  <summary>会员报价与实测资料<span class="chev">›</span></summary>
  <div class="dbody">
    {membership_details().strip()}
    {CANVAS_DETAILS.strip()}
    {REVIEW_DETAILS.strip()}
    <p id="offers"><a href="promotions.html">查看限时活动与归档</a></p>
  </div>
</details>

  <div class="wrap" style="padding:0">
  <div class="sechead">
    <h2>原始数据与方法论</h2>
    <div class="sd">排名图背后的全部输入与计算链条：达标阶梯、边际成本、官方公示对照、失败退分、三周期全清单、方法论与原始清单。</div>
  </div>
  <details>
    <summary>展开全部对比数据与方法论<span class="chev">›</span></summary>
    <div class="dbody" style="padding-top:6px">

<div id="ladder">
  {sec_head("", "达标总支出阶梯", "每条 30 秒。逐档比较能持续满足每月用量的最低年费，按一个账号计算。每分钟成本以整期满产时长折算。")}
  {table([("目标月产量", None), ("最省方案", None), ("年支出", None), ("实际产能", None),
          ("满产元/分钟", None), ("相对最优", None)], lad_rows, "tw")}
</div>

<div id="margin">
  {sec_head("", "边际成本：升档值不值", f"从下一档升到上一档，每多买一条产能实际多花多少钱。标尺为全场最优 ¥{f2(BEST)}/条。")}
  {table([("平台", None), ("升档路径", None), ("Δ年费", None), ("Δ年产", None),
          ("边际单条", None), ("达档均值", None), ("边际成本 / 最优单条", None)], marg_rows)}
</div>

<div id="retry">
  {sec_head("", "失败重试成本", "下表保留 9 月测试结果，平台规则可能更新。")}
  {table([("平台", None), ("失败是否扣分", None), ("依据", None)], retry_rows, "tw")}
  <div class="note good" style="margin-top:14px">
    {COST["retryNote"]}
  </div>
  <details style="margin-top:14px">
    <summary>跨零点提交的积分归属差异<span class="chev">›</span></summary>
    <div class="dbody">{COST["crossMidnightNote"]}</div>
  </details>
</div>

<div id="allperiod">
  {sec_head("", "三周期全清单（表）", "各档在月付 / 季付 / 年付下的单条成本。加粗表示该档最低成本；「—」表示缺少该周期的报价或适用扣分。")}
  {table([("平台", None), ("档位", None), ("月付 / 条", None), ("季付 / 条", None),
          ("年付 / 条", None), ("最优周期", None)], ap2_rows, "tw")}
</div>

<div id="appendix">
  {sec_head("", "方法论与原始数据", "本节列出全部原始输入与计算链条，便于复核与复用。")}
  <details>
    <summary>计算口径与归一化链条<span class="chev">›</span></summary>
    <div class="dbody">
      <b>归一化链条：</b><br>
      ① <code>每月整条数 = 月积分 ÷ 每条扣分，向下取整</code>。每条 {SEC_PER_CLIP} 秒，每月分钟数为整条数 × {SEC_PER_CLIP} ÷ 60。<br>
      ② 按月发放的套餐逐月取整后合计，一次到账的套餐用整期总积分取整。每月可持续产能按整期条数除以月数后向下取整。<br>
      ③ <code>满产每分钟成本 = 周期首期实付 ÷ 整期可生成分钟数</code>。按用量比较时，周期实付除以每月目标时长与周期月数的乘积。每月不足一条按整条计。<br>
      ④ USD 档位按 <code>1 USD = {RATE} CNY</code>（{COST["fx"]["asOf"]} CFETS 中间价）折算<br><br>
      <b>数据范围：</b>已覆盖 <b>{SCOPE["current"]}</b>（{SCOPE_COVERED}）；{SCOPE_PENDING}尚未纳入。<br><br>
      <b>口径校验：</b>{COST["officialRateNote"]}
    </div>
  </details>
  <details>
    <summary>数据范围：本表覆盖到哪里<span class="chev">›</span></summary>
    <div class="dbody">
      <div class="note" style="margin:0 0 14px"><b>价格口径：</b>{COST["priceRule"]}</div>
      {table([("选项", None), ("状态", None), ("说明", None)],
             "".join(f'<tr><td>{x["label"]}</td>'
                     f'<td class="ctr"><span class="tag {"v-good" if x["done"] else "v-warn"}">{x["status"]}</span></td>'
                     f'<td style="white-space:normal">{x["note"]}</td></tr>' for x in SCOPE["items"]), "tw")}
      <div class="sub" style="margin-top:10px">{BASELINE_NOTE}</div>
    </div>
  </details>
  <details>
    <summary>单条积分消耗与规格<span class="chev">›</span></summary>
    <div class="dbody">
      <p>{SPEC}</p>
      {table([("平台", None), ("每分钟积分", None), (f"{SEC_PER_CLIP} 秒积分", None)],
             "".join(f'<tr><td><span class="dot" style="background:{COLOR[p]}"></span>{p}</td>'
                     f'<td class="num strong">{CPV[p] * PER_MINUTE:,.0f}</td><td class="num">{CPV[p]:,}</td></tr>' for p in CPV), "tw")}
    </div>
  </details>
  <details>
    <summary>数据来源（{len(COST["sources"])} 项）<span class="chev">›</span></summary>
    <div class="dbody">
      {table([("来源页", None), ("取得的数据", None)], src_rows, "tw")}
    </div>
  </details>
  <div class="note warn" style="margin-top:14px">
    <b>{COST["risks"][0]["title"]}</b><br>{COST["risks"][0]["body"][0]}<br><br>{COST["risks"][0]["body"][1]}
  </div>
</div>

    </div>
  </details>
{EVIDENCE_DETAILS}
  </div>
</main>
{foot()}
"""

OVERVIEW_PRICE_EXAMPLES = {
    campaign["platform"]: {
        "href": "promotions.html#" + campaign["id"],
        "detail": f'720p 活动参考 · 低至 ${campaign["minimumUsdPerSecond"] * 60:.2f}/分钟',
    }
    for campaign in PROMOTIONS["campaigns"] if "minimumUsdPerSecond" in campaign
}
HOME_VIEW, HOME_JS = compare_view(COMPARISON_ROWS, CANVAS["rows"], UPDATED, PERIODS, COLOR, PLAT_LG,
                                  UPFRONT_PERIODS, SEC_PER_CLIP, records_page="cost.html",
                                  price_examples=OVERVIEW_PRICE_EXAMPLES)
WORKSPACE_VIEW, WORKSPACE_JS = compare_view(
    COMPARISON_ROWS, CANVAS["rows"], UPDATED, PERIODS, COLOR, PLAT_LG, UPFRONT_PERIODS, SEC_PER_CLIP,
    records_page="cost.html", workspace=True
)
MEMBERSHIP_DATA = compare_dataset(COMPARISON_ROWS, CANVAS["rows"], PERIODS, COLOR, PLAT_LG, "cost.html",
                                  UPFRONT_PERIODS, SEC_PER_CLIP, UPDATED)
MEMBERSHIP_VIEW, MEMBERSHIP_JS = membership_budget_view(MEMBERSHIP_DATA)
RECORD_PANELS = [
    ("membership-prices", "会员价格", membership_details('index.html#compare-results')),
    ("canvas-comparison", "画布扣分", CANVAS_DETAILS),
    ("pricing-sources", "数据口径", REVIEW_DETAILS),
    ("pricing-evidence", "采集截图", EVIDENCE_DETAILS),
]
RECORD_TABS = "".join(f'<a href="#{key}">{name}</a>' for key, name, content in RECORD_PANELS if content)
RECORD_CONTENT = "\n".join(content.strip() for _, _, content in RECORD_PANELS if content)
cost_body = f"""
<main id="cost" class="compare-records records-page" data-skip-intro>
  <header class="compare-heading records-heading">
    <div>
    <h1 id="compare-records-title">会员报价与来源</h1>
    <p>按预算看可生成时长，再核对会员价格、积分和画布扣分。</p>
    <p class="compare-snapshot">数据快照 <time datetime="{UPDATED}">{UPDATED}</time></p></div>
    <nav class="compare-jump-links" aria-label="价格页导航">
      <a href="#record-sections">原始报价与来源</a><a href="#member-picker" class="records-primary">按预算选档位</a>
    </nav>
  </header>
{MEMBERSHIP_VIEW}
  <nav class="record-sections" aria-label="价格资料" id="record-sections">
    {RECORD_TABS}
  </nav>
  <div class="record-panels" id="record-panels">
{RECORD_CONTENT}
  </div>
  <p class="records-note" id="offers">{BASELINE_NOTE} <a href="promotions.html">查看限时活动与归档</a></p>
</main>
<details id="more" class="compare-advanced">
  <summary>进阶对比与多账号方案<span class="chev">›</span></summary>
  <div class="dbody"><a href="cycles.html">查看动态排名及完整计算方法</a></div>
  <div class="mobar">
    <span class="mosum" id="moSum">全档位对比 · 月付 · {30 / PER_MINUTE:g} 分钟/月</span>
    <button type="button" id="moOpen" aria-label="调整周期、月产量与平台筛选"><svg width="15" height="15" viewBox="0 0 15 15" fill="none" aria-hidden="true"><path d="M1 4.2h7M11.6 4.2H14M1 10.8h2.4M7 10.8h7" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><circle cx="9.8" cy="4.2" r="1.9" stroke="currentColor" stroke-width="1.7"/><circle cx="5.2" cy="10.8" r="1.9" stroke="currentColor" stroke-width="1.7"/></svg>调整</button>
  </div>
<div class="app">
<aside class="side">
  {SHEET_HEAD}
  <div class="sgroup">
    <div class="sgt">功能<span class="sgchip" id="moChip">排名</span></div>
    <div class="segv segk" id="moSeg" role="tablist" aria-label="功能分区">
      <button type="button" class="on" data-mo="rank" role="tab">排名<s>看谁最省</s></button>
      <button type="button" data-mo="lookup" role="tab">反查<s>我有条件，能买啥</s></button>
    </div>
  </div>
  <div class="sgroup" id="sgView" data-mo="rank">
    <div class="sgt">查看方式</div>
    <div class="segv" id="viewSeg" data-seg="view" role="tablist" aria-label="查看方式">
      <button type="button" class="on" data-v="all" role="tab">全档位对比<s>逐档成本 + 反查</s></button>
      <button type="button" data-v="period" role="tab">先别急着下单<s>看懂周期与倒挂</s></button>
    </div>
  </div>
  <div class="sgroup" data-mo="both">
    <div class="sgt">{T("chengnuoQi", "会员周期")}<span class="sgchip" id="segchipA">{len(ROWS)} 档</span></div>
    <div class="segv segk" id="segA" role="tablist" aria-label="会员周期">
      <button type="button" class="on" data-k="m" role="tab">月付<s>随时可停</s></button>
      <button type="button" data-k="q" role="tab">季付<s>锁 3 个月</s></button>
      <button type="button" data-k="y" role="tab">年付<s>锁 12 个月</s></button>
    </div>
  </div>
  <div class="sgroup" data-mo="both">
    <div class="sgt">产能显示单位<span class="sgchip">每月</span></div>
    <div class="segv" id="capSeg" role="tablist" aria-label="产能口径">
      <button type="button" class="on" data-cap="m" role="tab">每月<s>按月显示生成分钟</s></button>
      <button type="button" data-cap="p" role="tab">整个周期<s>按 ×3 / ×12 显示</s></button>
    </div>
    <div class="srow" style="margin-top:8px">
      <span style="font-size:11px;line-height:1.6;color:#7A8088">只影响「能做多少」的显示单位，不改变排名与结论。</span>
    </div>
  </div>
  <div class="sgroup" data-mo="both">
    <div class="sgt" id="nLbl">月生成时长</div>
    <input type="range" id="tgt" class="cqr" min="{1 / PER_MINUTE:g}" max="{200 / PER_MINUTE:g}" step="{1 / PER_MINUTE:g}" value="{30 / PER_MINUTE:g}" aria-label="目标生成分钟数">
    <div class="srow">
      <span class="nval"><input type="number" id="nv" class="nvi" min="0.01" max="{200 / PER_MINUTE:g}" step="0.01"
        inputmode="decimal" aria-label="生成分钟数"><i id="nU">分钟/月</i></span>
      <span class="sub" id="ndur">每月 30 条 · {30 / PER_MINUTE:g} 分钟</span>
    </div>
    <span class="presets" id="presets">
      <button type="button" class="cqp" data-n="10">{10 / PER_MINUTE:g} 分钟</button>
      <button type="button" class="cqp on" data-n="30">{30 / PER_MINUTE:g} 分钟</button>
      <button type="button" class="cqp" data-n="60">{60 / PER_MINUTE:g} 分钟</button>
    </span>
  </div>
  <div class="sgroup" data-mo="lookup">
    <div class="sgt">按项目反查<span class="sgchip">总量 ÷ 工期</span></div>
    <div class="pj" id="pjBox">
      <div class="pjh">按项目需要的总分钟数与工期计算<span>结果可应用到月生成时长</span></div>
      <div class="prow">
        <span class="budlbl">总量</span>
        <span class="nval"><input type="number" id="pjN" class="nvi budn" min="0.01" step="0.01"
          inputmode="decimal" value="30" aria-label="总生成分钟数" required><i>分钟</i></span>
        <span class="budlbl">工期</span>
        <span class="nval"><input type="number" id="pjM" class="nvi budn" min="1" step="1"
          inputmode="numeric" value="3" aria-label="工期月数" required><i>个月</i></span>
      </div>
      <button type="button" class="pjgo" id="pjGo">应用月生成时长</button>
      <div class="pjout" id="pjOut">= 10 分钟/月</div>
      <div class="pjnote">填写<b>需生成的总时长</b>，将计划重做的时长一并计入。</div>
    </div>
  </div>
  <div class="sgroup" data-mo="rank">
    <div class="sgt">平台<span class="sgchip" id="platN">{len(PLAT_SUM)}/{len(PLAT_SUM)}</span></div>
    <div class="pf" id="platFilter">{SIDE_PLAT}</div>
  </div>
</aside>

<div class="mainv">
  <div class="tabs" data-seg="view" role="tablist" aria-label="查看方式">
    <button type="button" class="on" data-v="all" role="tab">全档位对比<s>逐档成本 + 反查</s></button>
    <button type="button" data-v="period" role="tab">先别急着下单<s>看懂周期与倒挂</s></button>
  </div>
  <div class="vhead">
    <h2>{BASELINE_LABEL} · 进阶对比</h2>
    <div class="vmeta">
      <span><svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><rect x="1" y="2.2" width="10" height="9" rx="1.6" stroke="currentColor" stroke-width="1.1"/><path d="M1 5h10M4 1v2.4M8 1v2.4" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/></svg>数据时点 <b>{UPDATED}</b></span>
      <span><svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><rect x="1" y="1" width="10" height="10" rx="2" stroke="currentColor" stroke-width="1.1"/><path d="M3.4 8.4V6.2M6 8.4V3.8M8.6 8.4V5" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/></svg><b>{len(PLAT_SUM)}</b> 平台 · <b>{NTIER}</b> 会员档 · <b>{len(ROWS)}</b> 积分档</span>
      <span><svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><path d="M1.4 3.4h2.4l1-1.4h5.8v7.6H1.4z" stroke="currentColor" stroke-width="1.1" stroke-linejoin="round"/></svg>汇率 <b>1 USD = {RATE}</b></span>
      <span><svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><circle cx="6" cy="6" r="4.8" stroke="currentColor" stroke-width="1.1"/><path d="M6 3.4v2.8l1.8 1.2" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/></svg>{T("koujing", "口径")} <b>{SCOPE["currentShort"]}</b></span>
    </div>
  </div>

  {GUIDE}
    {KPI_BARS}

  <div class="vnote"><b>首期订阅成本</b> · {COST["priceRule"]}<br>{BASELINE_NOTE}</div>
<div class="vpanel" data-view="period" id="period">
  <div class="vptitle">先别急着下单<span>承诺越久越便宜？全场有 {len(TRAPS)} 处例外 —— 先看懂倒挂，再决定充哪个周期</span></div>
  <div class="chips">
    <span class="chip"><b>年付</b> ¥{f2(PERIOD_LEAD["y"]["cost"] * PER_MINUTE)}/分钟<s>{PERIOD_LEAD["y"]["who"]}</s></span>
    <span class="chip"><b>季付</b> ¥{f2(PERIOD_LEAD["q"]["cost"] * PER_MINUTE)}/分钟<s>{PERIOD_LEAD["q"]["who"]}</s></span>
    <span class="chip"><b>月付</b> ¥{f2(PERIOD_LEAD["m"]["cost"] * PER_MINUTE)}/分钟<s>{PERIOD_LEAD["m"]["who"]}</s></span>
  </div>
  <div class="note warn" style="margin-top:14px">
    <b>对比不同周期时要看的数字</b>
    <ul style="margin:8px 0 0">
      <li>按你计划使用的周期，比较首期实付、每月积分和续费金额。</li>
      <li>年付、季付的月产能按基础订阅积分估算。临时赠分、赠送条数和扣分折扣见活动栏。</li>
    </ul>
  </div>
  {table([("平台", None), ("年付 ÷ 月付", None), ("季付 ÷ 月付", None),
          ("判定", None), ("建议", None)], pp_rows)}
  <details style="margin-top:14px">
    <summary>周期倒挂全清单（{len(TRAPS)} 处 / {TRAP_TIERS} 个会员档）<span class="chev">›</span></summary>
    <div class="dbody">
      {table([("平台", None), ("档位", None), ("倒挂组合", None), ("单条成本", None),
              ("溢价", None), ("实付对照", None)], trap_rows, "tw")}
      <div class="sub" style="margin-top:10px">
        溢价 = 长周期满产单条成本 ÷ 短周期满产单条成本 − 1。按各自首购价比较。连续购买短周期时还需核对续费价格。
      </div>
    </div>
  </details>
</div>

<div class="vpanel on" data-view="all" id="table">
  <div class="reco">
    <div class="recot">按月生成分钟数反查 · 最省方案<span>以每次 {SEC_PER_CLIP} 秒核算完整任务</span></div>
    <div class="tw tw-rec"><table><thead><tr>
      <th>方案类型</th><th>档位组合</th><th class="ctr">该周期支出</th>
      <th class="ctr">实际产能</th><th class="ctr">每分钟成本</th></tr></thead>
      <tbody id="rec">{_init_combo_html}</tbody></table></div>


    <div class="scopenote">本站只算<b>产出量的成本性价比</b> —— 不含有效出片率、ROI、其他模型与画质。
      <a href="glossary.html#scope">算什么 · 不算什么 ›</a></div>

    <details class="tiny">
      <summary>组合订阅怎么算的<span class="chev">›</span></summary>
      <div class="dbody">
        可跨平台组合，同一积分档最多 {MAX_STACK} 个账号。分开计算每个账号能完成的整条视频，再将产能相加，零散余分不能合并。
        组合估算假设各账号均有对应首购资格，购买前请逐一核对。
      </div>
    </details>
  </div>
    <div class="vptitle">全部档位 · 按当前周期支出排名<span>名次按首期实付向下排列。每分钟成本上行按整期可完成的任务估算，下行按所填时长和完整任务估算。<br><b style="color:#D1FE17">参考规格</b> {SPEC}<br>以单平台、单账号核对目标时长。额度不足的档位置灰，<b id="coverN" style="color:#D1FE17">—</b>。</span></div>
  {PT_TABLES}
</div>
</div>
  <div class="scrim" id="scrim"></div>
</div>

</details>
{foot()}
"""

# ── 首页 ──────────────────────────────────────────────────────────
TYPE_FONT_CSS = '''
@font-face {
  font-family: "Geist";
  src: url("fonts/Geist-Variable.woff2") format("woff2");
  font-style: normal;
  font-weight: 100 900;
  font-display: swap;
}
@font-face {
  font-family: "Caliber Wordmark";
  src: url("fonts/caliber-wordmark.woff2") format("woff2");
  font-style: normal;
  font-weight: 900;
  font-display: swap;
  unicode-range: U+41-43,U+45,U+49,U+4C,U+52;
}
@font-face {
  font-family: "Caliber UI";
  src: url("fonts/caliber-han.woff2") format("woff2");
  font-style: normal;
  font-weight: 100 900;
  font-display: swap;
  unicode-range: U+2E80-9FFF,U+F900-FAFF,U+FE10-FFEF,U+20000-2FA1F;
}
@font-face {
  font-family: "Caliber UI";
  src: url("fonts/caliber-latin.woff2") format("woff2");
  font-style: normal;
  font-weight: 100 900;
  font-display: swap;
  unicode-range: U+0020-024F,U+1E00-22FF,U+2600-26FF;
}
'''
home_body = f"""
{HOME_VIEW}
  <aside class="home-resources" aria-label="预算与来源">
    <details id="budget" class="compare-home-budget">
    <summary>预算与升档门槛<span class="chev">›</span></summary>
    <div class="dbody">
      <p>{SPEC}</p>
  <div class="bud budhome">
    <div class="budrow">
      <label class="budlbl" for="hbud">预算</label>
      <span class="nval">¥<input type="number" id="hbud" class="nvi budn" min="0" max="1000000" step="0.01"
        inputmode="decimal" value="3000" aria-label="预算金额"></span>
      <span class="segv segk budseg" id="hbudSeg" role="tablist" aria-label="会员周期">
        <button type="button" class="on" data-k="m" role="tab">月付</button>
        <button type="button" data-k="q" role="tab">季付</button>
        <button type="button" data-k="y" role="tab">年付</button>
      </span>
    </div>
    <input type="range" id="hbudR" class="cqr budr" min="0" max="1000" step="1"
      value="450" aria-label="预算滑块">   <!-- 450 → ¥3,000，与数字框默认值一致 -->
    <div class="budout budbig" id="hbudOut" role="status">—</div>
    <div class="budtip">{BASELINE_NOTE}</div>
  </div>
    </div>
    </details>
    <nav class="compare-record-links" aria-label="核对价格与来源">
      <a href="cost.html#membership-prices">会员价格明细</a>
      <a href="cost.html#pricing-evidence">数据来源和截图</a>
    </nav>
  </aside>
{foot()}
"""


# ── 术语表页 ──────────────────────────────────────────────────────
GLOS_ROW = "".join(
    f'<article class="gterm" id="{x["k"]}">'
    f'<h2><a href="#{x["k"]}">{x["t"]}</a></h2><div><p class="gs">{x["s"]}</p>'
    f'<p class="gl">{x["l"]}</p></div></article>'
    for x in GLOSSARY["terms"])
GLOS_INDEX = "".join(f'<a href="#{x["k"]}">{x["t"]}</a>' for x in GLOSSARY["terms"])

GLOS_JS = r"""
(function(){
  const search = document.getElementById('glossary-search');
  const clear = document.getElementById('glossary-clear');
  const count = document.getElementById('glossary-count');
  const empty = document.getElementById('glossary-empty');
  const shortcuts = document.getElementById('glossary-shortcuts');
  const terms = [...document.querySelectorAll('.gterm')];
  const index = document.querySelectorAll('.glossary-index a');
  function filterTerms() {
    const words = search.value.normalize('NFKC').trim().toLowerCase().split(/\s+/).filter(Boolean);
    let matches = 0;
    terms.forEach((term, i) => {
      const text = term.textContent.normalize('NFKC').toLowerCase();
      const match = words.every(word => text.includes(word));
      term.hidden = index[i].hidden = !match;
      if (match) matches++;
    });
    count.textContent = matches + ' 个术语';
    empty.hidden = matches > 0;
    clear.hidden = !search.value;
    shortcuts.hidden = Boolean(words.length);
    highlightTerm(terms.find(term => !term.hidden)?.id);
  }
  search.addEventListener('input', filterTerms);
  clear.addEventListener('click', () => {
    search.value = '';
    filterTerms();
    search.focus();
  });
  function highlightTerm(id) {
    index.forEach(link => {
      if (link.hash === '#' + id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }
  function markTerm() {
    const target = terms.find(term => '#' + term.id === location.hash);
    if (target?.hidden) {
      search.value = '';
      filterTerms();
      target.scrollIntoView({block:'start'});
    }
    highlightTerm(target?.id || terms[0]?.id);
  }
  let scheduled = false;
  window.addEventListener('scroll', () => {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => {
      const boundary = Math.max(120, innerHeight * .27);
      const item = terms.find(term => !term.hidden && term.getBoundingClientRect().bottom > boundary);
      if (item) highlightTerm(item.id);
      scheduled = false;
    });
  }, {passive:true});
  window.addEventListener('hashchange', markTerm);
  markTerm();
})();
"""

glossary_body = f"""
<main class="compare-page glossary-page" data-skip-intro>
  <header class="compare-heading">
    <div><h1>计算口径与术语</h1><p>查看视频规格、积分换算、每分钟成本和月产能的定义。</p></div>
    <nav class="compare-jump-links" aria-label="口径相关页面">
      <a href="index.html#benchmark-board">查看成本榜</a><a href="cost.html#pricing-sources">核对数据来源</a>
    </nav>
  </header>
  <nav id="glossary-shortcuts" class="resource-shortcuts" aria-label="常查口径">
    <a href="#danTiaoJiFen"><span><strong>用什么规格测</strong><small>分辨率、任务时长和单次扣分</small></span><i class="workspace-arrow" aria-hidden="true"></i></a>
    <a href="#yuanFenZhong"><span><strong>每分钟多少钱</strong><small>从一条视频的价格换算到每分钟</small></span><i class="workspace-arrow" aria-hidden="true"></i></a>
    <a href="#yueChanNeng"><span><strong>一个月能做多少</strong><small>从会员积分算可完成的任务数</small></span><i class="workspace-arrow" aria-hidden="true"></i></a>
  </nav>
  <div class="glossary-tools">
    <label class="compare-search"><input type="search" id="glossary-search" placeholder="搜索术语或解释" aria-label="搜索术语或解释"></label>
    <button type="button" id="glossary-clear" hidden>清除搜索</button>
    <span id="glossary-count" role="status">{len(GLOSSARY["terms"])} 个术语</span>
  </div>
  <div class="glossary-layout">
    <nav class="glossary-index" aria-label="术语目录">
      <strong>术语目录</strong>{GLOS_INDEX}
    </nav>
    <div class="glist">{GLOS_ROW}<p id="glossary-empty" hidden>未找到相关术语，请换个关键词。</p></div>
  </div>
</main>
{foot()}
"""


# ── 404 页 ────────────────────────────────────────────────────────
NOTFOUND_BODY = f"""
<main class="compare-page notfound-page" data-skip-intro>
  <header class="compare-heading">
    <div><span class="notfound-code">404</span>
    <h1>找不到这个页面</h1>
    <p>链接可能已过期。回到成本榜，或选择要查看的内容。</p>
    <a class="notfound-home" href="index.html">返回首页 <i aria-hidden="true" class="workspace-arrow"></i></a></div>
  </header>
  <nav class="notfound-links" aria-label="可访问页面">
    <a href="index.html#benchmark-board">会员档位榜</a>
    <a href="cost.html">会员报价与来源</a>
    <a href="promotions.html#promotion-ranking">限时活动榜单</a>
    <a href="events.html">赛事活动</a>
    <a href="prompts.html">提示词库</a>
  </nav>
</main>
{foot()}
"""


# ═══════════════════════════════════════════════════════════════════
# 5b. 提示词库（Cinematique）
# ═══════════════════════════════════════════════════════════════════
CINE_CSS = r"""
.libbar{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 12px;
  align-items:center;padding:7px;border-radius:var(--card-radius);background:var(--toolbar-bg)}
.libbar label{display:grid;gap:4px;min-width:0;font-size:13px;font-weight:700}
.libbar input{width:100%;min-height:44px;padding:8px 13px;border:1px solid transparent;border-radius:999px;
  background:var(--studio-panel);color:var(--studio-text);font:inherit;font-weight:500}
.libbar .compare-search{position:relative;display:block;min-width:0}
.libbar .compare-search input{padding-inline-start:37px}
.libbar input::placeholder{color:var(--studio-muted);opacity:1}
.libactions{display:flex;gap:6px;flex-wrap:wrap}
.libbar .lib-note{margin:6px 0 0;color:var(--studio-muted);font-size:var(--type-caption)}
.lib-subject{position:static;margin:0;border:0;border-radius:999px}
.lib-subject summary{display:flex;align-items:center;justify-content:center;gap:7px;min-height:44px;padding:5px 12px;
  border-radius:999px;font-size:var(--type-caption);white-space:nowrap;cursor:pointer}
.lib-subject summary::after{content:"";width:6px;height:6px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:translateY(-2px) rotate(45deg)}
.lib-subject[open] summary::after{transform:translateY(1px) rotate(225deg)}
.lib-subject-content{position:absolute;z-index:5;top:calc(100% + 7px);right:0;width:min(100%,420px);padding:14px;
  border:1px solid var(--studio-line);border-radius:var(--card-radius);background:var(--studio-panel);box-shadow:0 6px 18px var(--studio-shadow)}
.lib-subject-content input{background:var(--studio-control)}
.lib-results-head{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:4px 16px;margin-bottom:13px}
.lib-results-head h2{margin:0;font-size:var(--type-section);line-height:1.2;font-weight:var(--weight-section)}
.libcnt{display:block;color:var(--studio-muted);font-size:13px;font-variant-numeric:tabular-nums}
.lib-copy-status{margin:0 0 10px;font-size:var(--type-caption)}
.lib-copy-status:empty{display:none}
.libbtn,.pcbtn{min-height:40px;background:var(--studio-control);border:1px solid transparent;color:var(--studio-text);
  border-radius:999px;padding:6px 11px;font:inherit;font-size:var(--type-caption);font-weight:670;cursor:pointer}
.libactions .libbtn,.lib-subject summary{min-height:44px;white-space:nowrap;background:var(--studio-panel)}
.libbtn:hover,.pcbtn:hover{background:var(--studio-control);border-color:var(--studio-accent)}
.libbtn.on,.pcbtn.fv.on{background:var(--studio-select);color:var(--studio-accent);border-color:var(--studio-rule)}
.library-layout{display:grid;grid-template-columns:184px minmax(0,1fr);gap:25px;margin-top:19px;align-items:start}
.library-index{position:sticky;top:calc(var(--navh) + 12px);min-width:0;padding:12px 7px;border-radius:var(--card-radius);background:var(--toolbar-bg)}
.library-index strong{display:block;margin:0 0 8px 9px;font-size:14px}
.libcategories{display:flex;flex-direction:column;gap:2px;max-height:calc(100vh - var(--navh) - 52px);overflow:auto;scrollbar-width:thin}
.libcat{display:flex;flex:none;align-items:center;gap:6px;min-height:34px;
  background:transparent;border:0;color:var(--studio-muted);font:inherit;font-size:13px;
  justify-content:space-between;padding:5px 9px;border-radius:7px;cursor:pointer;text-align:left}
.libcat:hover{background:var(--studio-panel);color:var(--studio-text)}
.libcat.on{background:var(--studio-ink);color:var(--studio-bg);font-weight:700}
.libcat .n{color:inherit;font-size:12px;font-variant-numeric:tabular-nums;flex:none}
.libmain{min-width:0;margin:0}
.pc-zoom{display:block;position:relative;width:100%;padding:0;border:0;border-radius:var(--card-radius) var(--card-radius) 0 0;overflow:hidden;background:var(--studio-control);cursor:zoom-in}
.pc-zoom .pcimg{transition:transform 240ms var(--studio-ease)}
.pc-zoom:is(:hover,:focus-visible) .pcimg{transform:scale(1.035)}
.pc-preview{width:min(920px,94vw);max-height:90dvh;margin:auto;padding:12px;border:0;border-radius:var(--surface-radius);background:var(--studio-panel);color:var(--studio-text)}
.pc-preview::backdrop{background:rgb(7 10 15 / 74%)}
.pc-preview header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 6px 10px}
.pc-preview h2{margin:0;font-size:var(--type-section)}
.pc-preview img{display:block;width:100%;max-height:68dvh;object-fit:contain;border-radius:var(--card-radius)}
body:has(.pc-preview[open]){overflow:hidden}
@media(prefers-reduced-motion:reduce){.pc-zoom .pcimg{transition:none}}
.libcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,265px),1fr));gap:16px 14px}
.pcard{display:flex;flex-direction:column;min-width:0;border:1px solid var(--studio-line);border-radius:var(--card-radius);background:var(--studio-panel)}
.pcbody{display:flex;flex:1;flex-direction:column;min-width:0;gap:6px;padding:14px}
.pcimg{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;border-radius:var(--card-radius) var(--card-radius) 0 0;background:var(--studio-control)}
.pctitle{margin:0;color:var(--studio-text);font-size:17px;font-weight:750;line-height:1.35;overflow-wrap:anywhere}
.pccat{font-size:12px;color:var(--studio-muted)}
.pcdesc{font-size:14px;line-height:1.6;color:var(--studio-text)}
.pcprompt{margin:auto 0 0;border-width:1px 0 0 !important;border-radius:0}
.pcprompt summary{padding:7px 0;min-height:40px;color:var(--studio-text);font-size:var(--type-caption)}
.pcprompt summary::after{content:"";height:6px;width:6px;margin-right:3px;border:solid currentColor;
  border-width:0 1.5px 1.5px 0;transform:rotate(45deg)}
.pcprompt[open] summary::after{transform:rotate(225deg)}
.pcp{font-family:__MONO__;font-size:13px;line-height:1.6;color:var(--studio-muted);
  background:var(--studio-bg);border:1px solid var(--studio-line);border-radius:8px;
  padding:9px 11px;white-space:pre-wrap;overflow-wrap:anywhere;max-height:156px;overflow:auto}
.pcp .sb{color:var(--studio-accent);font-weight:700}
.pcact{display:flex;gap:5px;flex-wrap:wrap;margin-top:0;padding-top:4px}
.pcbtn.pri{background:var(--studio-action);border-color:var(--studio-action);color:var(--studio-on-action)}
.pcbtn.pri:hover{filter:brightness(.92)}
.libmore{display:flex;justify-content:center;margin-top:20px}
.libempty{grid-column:1/-1;color:var(--studio-muted);font-size:14px;text-align:center;padding:35px 0}
.libsrc{margin-top:28px;padding-top:15px;border-top:1px solid var(--studio-line);
  color:var(--studio-muted);font-size:13px;line-height:1.8;overflow-wrap:anywhere}
@media(max-width:780px){
  .library-layout{grid-template-columns:minmax(0,1fr);gap:11px}
  .library-index{position:static;padding:7px}
  .libcategories{flex-direction:row;max-height:none;overflow-x:auto;padding:5px;background:var(--studio-control);border-radius:9px}
  .libcat{min-height:36px}
}
@media(max-width:460px){
  .libbar{grid-template-columns:minmax(0,1fr)}
  .libactions{gap:4px}
  .libactions .libbtn,.lib-subject summary{padding-inline:8px}
}
"""

CINE_JS = r"""
(function(){
  var DATA = __CINE__;
  var ALL = DATA.entries;
  var STEP = 48, shown = STEP;
  var SKEY = 'hx-cine-fav-v1';
  var fav = {};
  try {
    const saved = JSON.parse(localStorage.getItem(SKEY) || '{}');
    if (saved && typeof saved === 'object' && !Array.isArray(saved)) fav = saved;
  } catch(e) { fav = {}; }
  function saveFav(){ try { localStorage.setItem(SKEY, JSON.stringify(fav)); } catch(e){} }

  var order = [], cnt = {};
  for (var i=0;i<ALL.length;i++){
    var c = ALL[i].c;
    if (cnt[c] === undefined){ cnt[c] = 0; order.push(c); }
    cnt[c]++;
  }
  var state = { cat: '', q: '', sub: '', favOnly: false };

  var $ = function(id){ return document.getElementById(id); };
  var sideEl = $('libSide'), cardsEl = $('libCards'), cntEl = $('libCnt'),
      moreEl = $('libMore'), qEl = $('libQ'), sEl = $('libS'), favBtn = $('libFav'), clrBtn = $('libClr');
  const preview = $('lib-preview');
  const previewImage = preview.querySelector('img');
  preview.querySelector('button').addEventListener('click', () => preview.close());
  preview.addEventListener('click', event => {
    if (event.target === preview) preview.close();
  });

  /* 分类按钮 */
  var html = '<button type="button" class="libcat" data-c="">全部<span class="n">' + ALL.length + '</span></button>';
  for (var i=0;i<order.length;i++){
    html += '<button type="button" class="libcat" data-c="' + esc(order[i]) + '">' + esc(order[i])
          + '<span class="n">' + cnt[order[i]] + '</span></button>';
  }
  sideEl.innerHTML = html;

  function esc(s){
    return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }

  function hay(r){
    return (r.t + ' ' + r.d + ' ' + r.p + ' ' + r.i + ' ' + r.c + ' ' + r.k).toLowerCase();
  }
  var HAY = [];
  for (var i=0;i<ALL.length;i++) HAY.push(hay(ALL[i]));

  function match(){
    var words = state.q.toLowerCase().split(/\s+/);
    for (var w=0;w<words.length;w++) if (words[w] === '') { words.splice(w,1); w--; }
    var out = [];
    for (var i=0;i<ALL.length;i++){
      var r = ALL[i];
      if (state.cat && r.c !== state.cat) continue;
      if (state.favOnly && !fav[r.i]) continue;
      if (words.length){
        var h = HAY[i], ok = true;
        for (var w=0;w<words.length;w++){ if (h.indexOf(words[w]) < 0){ ok = false; break; } }
        if (!ok) continue;
      }
      out.push(r);
    }
    return out;
  }

  function applyPrompt(p){
    if (!state.sub) return p;
    var s = state.sub;
    return p.split('[Subject]').join(s);
  }
  function core(p){
    var s = p.split('\n')[0].trim();
    var m = s.search(/[。！？!?]/);
    if (m > 0) s = s.slice(0, m + 1);
    if (s.length > 170) s = s.slice(0, 170);
    return s;
  }
  function hl(p){
    return esc(p).replace(/\[Subject\]/g, '<span class="sb">[Subject]</span>');
  }

  var cur = [];
  function render(reset){
    if (reset) shown = STEP;
    cur = match();
    var n = Math.min(shown, cur.length);
    cntEl.textContent = '显示 ' + n.toLocaleString('zh-CN') + ' / ' + cur.length.toLocaleString('zh-CN') + ' 条';
    $('lib-results-title').textContent = state.favOnly ? (state.cat || '全部技法') + ' · 收藏'
      : state.cat || '全部技法';
    favBtn.classList.toggle('on', state.favOnly);
    favBtn.setAttribute('aria-pressed', String(state.favOnly));
    sideEl.querySelectorAll('.libcat').forEach(function(button){
      var active = button.getAttribute('data-c') === state.cat;
      button.classList.toggle('on', active);
      button.setAttribute('aria-pressed', String(active));
    });
    var h = '';
    for (var i=0;i<n;i++){
      var r = cur[i];
      h += '<article class="pcard" data-id="' + esc(r.i) + '">'
         + (r.im ? '<button type="button" class="pc-zoom" aria-haspopup="dialog" aria-label="放大查看' + esc(r.t) + '">'
            + '<img class="pcimg" src="' + esc(r.im) + '" alt="' + esc(r.t) + '" loading="lazy" decoding="async" onerror="this.parentElement.remove()"></button>' : '')
         + '<div class="pcbody"><h3 class="pctitle">' + esc(r.t) + '</h3>'
         + '<div class="pccat">' + esc(r.c) + '</div>'
         + '<div class="pcdesc">' + esc(r.d) + '</div>'
         + '<details class="pcprompt"><summary>查看提示词</summary><div class="pcp">' + hl(applyPrompt(r.p)) + '</div></details>'
         + '<div class="pcact">'
         + '<button type="button" class="pcbtn pri" data-a="copy">复制提示词</button>'
         + '<button type="button" class="pcbtn" data-a="core">复制核心</button>'
         + '<button type="button" class="pcbtn fv' + (fav[r.i] ? ' on' : '') + '" data-a="fav" aria-pressed="' + Boolean(fav[r.i]) + '">'
         + (fav[r.i] ? '已收藏' : '收藏') + '</button>'
         + '</div></div></article>';
    }
    cardsEl.innerHTML = h || '<div class="libempty">没有匹配的条目，换个词或清空筛选。</div>';
    moreEl.style.display = cur.length > n ? 'flex' : 'none';
    moreEl.innerHTML = cur.length > n
      ? '<button type="button" class="libbtn" id="libMoreBtn">继续加载（剩余 ' + (cur.length - n) + '）</button>' : '';
    var mb = $('libMoreBtn');
    if (mb) mb.onclick = function(){
      const previous = shown;
      shown += STEP;
      render(false);
      const next = cardsEl.children[previous];
      next?.querySelector('button,summary')?.focus({preventScroll:true});
      next?.scrollIntoView({block:'nearest'});
    };
  }

  /* 事件 */
  sideEl.addEventListener('click', function(e){
    var b = e.target.closest ? e.target.closest('.libcat') : null;
    if (!b) return;
    state.cat = b.getAttribute('data-c');
    try { location.hash = state.cat ? 'cat=' + encodeURIComponent(state.cat) : ''; } catch(err){}
    render(true);
  });
  cardsEl.addEventListener('click', function(e){
    const zoom = e.target.closest('.pc-zoom');
    if (zoom) {
      const image = zoom.querySelector('img');
      previewImage.src = image.src;
      previewImage.alt = image.alt;
      $('lib-preview-title').textContent = image.alt;
      preview.showModal();
      return;
    }
    var b = e.target.closest ? e.target.closest('.pcbtn') : null;
    if (!b) return;
    var card = b.closest('.pcard'), id = card.getAttribute('data-id'), r = null;
    for (var i=0;i<ALL.length;i++) if (ALL[i].i === id) { r = ALL[i]; break; }
    if (!r) return;
    var a = b.getAttribute('data-a');
    if (a === 'copy') copy(applyPrompt(r.p), b, '已复制');
    else if (a === 'core') copy(applyPrompt(core(r.p)), b, '已复制核心');
    else {
      if (fav[id]) delete fav[id]; else fav[id] = 1;
      saveFav();
      b.classList.toggle('on', !!fav[id]);
      b.setAttribute('aria-pressed', String(Boolean(fav[id])));
      b.textContent = fav[id] ? '已收藏' : '收藏';
      if (state.favOnly) render(false);
    }
  });
  function copy(text, btn, msg){
    var done = function(){
      var old = btn.dataset.originalLabel || btn.textContent;
      btn.dataset.originalLabel = old;
      clearTimeout(btn.restoreLabel);
      btn.textContent = msg;
      btn.restoreLabel = setTimeout(function(){ btn.textContent = old; }, 1100);
    };
    var tryFallback = function(){
      if (fallback(text)) done();
      else $('lib-copy-status').textContent = '复制失败。可展开提示词并手动复制。';
    };
    $('lib-copy-status').textContent = '';
    if (navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(done, tryFallback);
      return;
    }
    tryFallback();
  }
  function fallback(text){
    var focused = document.activeElement, copied = false;
    var ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly','');
    ta.style.position = 'fixed'; ta.style.left = '-9999px';
    document.body.appendChild(ta); ta.select();
    try { copied = document.execCommand('copy'); } catch(e){}
    document.body.removeChild(ta);
    if (focused) focused.focus({preventScroll:true});
    return copied;
  }

  var timer = null;
  qEl.addEventListener('input', function(){
    clearTimeout(timer);
    var v = this.value;
    timer = setTimeout(function(){ state.q = v.trim(); render(true); }, 140);
  });
  sEl.addEventListener('input', function(){
    state.sub = this.value.trim();
    $('lib-subject-label').textContent = state.sub ? '已设置主体' : '替换模板主体';
    cardsEl.querySelectorAll('.pcp').forEach(function(preview, i){
      preview.innerHTML = hl(applyPrompt(cur[i].p));
    });
  });
  var subjectPicker = sEl.closest('details');
  subjectPicker.addEventListener('keydown', function(event){
    if (event.key !== 'Escape' || !subjectPicker.open) return;
    event.preventDefault();
    subjectPicker.open = false;
    subjectPicker.querySelector('summary').focus({preventScroll:true});
  });
  document.addEventListener('pointerdown', function(event){
    if (subjectPicker.open && !subjectPicker.contains(event.target)) subjectPicker.open = false;
  });
  favBtn.addEventListener('click', function(){
    state.favOnly = !state.favOnly;
    render(true);
  });
  clrBtn.addEventListener('click', function(){
    clearTimeout(timer);
    qEl.value = ''; state.q = ''; state.cat = ''; state.favOnly = false;
    try { location.hash = ''; } catch(e){}
    render(true);
  });
  document.addEventListener('keydown', function(e){
    if (e.key === '/' && !e.ctrlKey && !e.metaKey && !preview.open && document.activeElement !== qEl && document.activeElement !== sEl){
      e.preventDefault(); qEl.focus();
    }
  });

  /* 深链：#cat=摄影机运动 */
  function loadCategory(){
    const category = new URLSearchParams(location.hash.slice(1)).get('cat');
    const next = order.includes(category) ? category : '';
    if (state.cat === next && cardsEl.childElementCount) return;
    state.cat = next;
    render(true);
  }
  window.addEventListener('hashchange', loadCategory);
  loadCategory();
})();
"""

CINE_N = len(CINEMATIQUE["entries"])
CINE_CATS = len(set(e["c"] for e in CINEMATIQUE["entries"]))
_cine_entries = []
for _e in CINEMATIQUE["entries"]:
    _e2 = dict(_e)
    _rel = "img/cine/" + _e["i"] + ".webp"
    if os.path.exists(os.path.join(ROOT, _rel.replace("/", os.sep))):
        _e2["im"] = _rel          # 本地压缩图存在才输出；缺图自动退化为纯文字卡
    _cine_entries.append(_e2)
CINE_JSON = json.dumps({"source": CINEMATIQUE["source"], "sourceUrl": CINEMATIQUE["sourceUrl"],
                        "capturedAt": CINEMATIQUE["capturedAt"], "entries": _cine_entries},
                       ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

cine_body = f"""
<main class="compare-page prompt-page" data-skip-intro>
  <header class="compare-heading"><div><h1>电影技法与提示词库</h1>
    <p>{CINE_N:,} 条可复制的提示词，覆盖摄影机运动、灯光、构图、剪辑和镜头等 {CINE_CATS} 类技法。</p>
  </div></header>
  <div class="libbar" aria-label="提示词搜索与工具">
    <label class="compare-search"><input type="search" id="libQ" aria-label="搜索提示词" placeholder="搜索技法或提示词，如逆光、close-up"></label>
    <div class="libactions">
      <button type="button" class="libbtn" id="libFav" aria-pressed="false">只看收藏</button>
      <details class="lib-subject">
        <summary><span id="lib-subject-label">替换模板主体</span></summary>
        <div class="lib-subject-content">
          <label>角色或场景<input type="text" id="libS" aria-describedby="lib-subject-note"></label>
          <p class="lib-note" id="lib-subject-note">预览与复制时会替换模板中的 [Subject]。</p>
        </div>
      </details>
      <button type="button" class="libbtn" id="libClr">清空筛选</button>
    </div>
  </div>
  <div class="library-layout">
    <aside class="library-index">
      <strong>技法分类</strong>
      <nav class="libcategories" id="libSide" aria-label="技法分类"></nav>
    </aside>
    <section class="libmain" aria-labelledby="lib-results-title">
      <header class="lib-results-head"><h2 id="lib-results-title">全部技法</h2>
        <span class="libcnt" id="libCnt" role="status">{CINE_N:,} 条</span></header>
      <p class="lib-copy-status" id="lib-copy-status" role="status"></p>
      <div class="libcards" id="libCards"></div>
      <div class="libmore" id="libMore" style="display:none"></div>
    </section>
  </div>

  <dialog class="pc-preview" id="lib-preview" aria-labelledby="lib-preview-title">
    <header><h2 id="lib-preview-title"></h2><button type="button" class="libbtn">关闭预览</button></header>
    <img alt="" src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=">
  </dialog>
  <div class="libsrc">
    <b>来源与版权：</b>本页条目为 MOKE AIGC「Cinematique 电影技法与胶片词典」提示词库的<b>整理转载</b>，
    原文与提示词文本的著作权归原作者 / 原站点所有，本站不主张原创署名。
    采集时点 {CINEMATIQUE["capturedAt"]}，来源：<a href="{CINEMATIQUE["sourceUrl"]}" target="_blank" rel="noopener">{CINEMATIQUE["sourceUrl"]}</a>。
    本站仅作个人检索与索引用途；收藏与最近使用只存于当前浏览器。若原站调整内容或提出下架要求，请以原站为准。
  </div>
</main>
{foot()}
"""

# ═══════════════════════════════════════════════════════════════════
# 6. 输出 + 自检
# ═══════════════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════════════
# 6. 输出 + 自检
# ═══════════════════════════════════════════════════════════════════
PAGES = {
    "index.html": page("视频生成成本榜", f"{BRAND} — {SITE['tagline']}。AI 视频生成平台的成本对比，统一口径折算，只给可复核的结果。",
                       nav("home"), home_body, cost_js=True, canon="", extra_css=COMPARE_CSS,
                       extra_js=HOME_JS + DISCLOSURE_JS),
    "cost.html": page("会员报价与来源", f"{len(ROWS)} 个可比较的会员档位，附实测画布扣分、平台活动、采集截图与进阶对比。",
                      nav("cost"), cost_body, cost_js=True, canon="cost", extra_css=COMPARE_CSS,
                      extra_js=MEMBERSHIP_JS + DISCLOSURE_JS + RECORD_CHOICES_JS, self_imgs=bool(EVIDENCE)),
    "promotions.html": page("限时活动", "AI 视频平台的会员折扣、积分消耗优惠和权益归档。",
                            nav("promotions"), promotions_view(PROMOTIONS, PLATFORMS, CANVAS, plogo, cash,
                                                              source_link, table, PERIODS, SEC_PER_CLIP, COST["fx"]) + foot(),
                            canon="promotions", extra_css=COMPARE_CSS + PROMOTION_CSS,
                            extra_js=PROMOTION_JS + DISCLOSURE_JS),
    "events.html": page("赛事活动", "AI 视频与创意平台的创作大赛、黑客松、挑战赛与影展排期及参赛规则。",
                        nav("events"), events_view(EVENTS, PLATFORMS, plogo, source_link) + foot(),
                        canon="events", extra_css=COMPARE_CSS + EVENTS_CSS,
                        extra_js=EVENTS_JS + DISCLOSURE_JS, self_imgs=True),
    "compare.html": page("会员方案对比", "按统一规格并排比较会员方案的实付、可生成时长、每分钟成本和画布积分。",
                         nav("compare"), WORKSPACE_VIEW + foot(), canon="compare",
                         extra_css=COMPARE_CSS, extra_js=WORKSPACE_JS + DISCLOSURE_JS),
    "cycles.html": page("三周期全清单", f"{len(ROWS)} 个可选积分档 × 年付/季付/月付三周期，按指标动态排名，附全部原始数据与计算方法。",
                        nav("cycles"), cycles_body, cost_js=True, canon="cycles",
                        extra_css=COMPARE_CSS, extra_js=DISCLOSURE_JS + membership_ledger_js(MEMBERSHIP_DATA) + RECORD_CHOICES_JS,
                        self_imgs=bool(EVIDENCE)),
    # ⚠ Cloudflare Pages 的 SPA 回落：输出目录里【有 404.html 就用它】，
    #   没有才回落到 index.html 并返回 200。`_redirects` 那条实测没拦住，
    #   404.html 是更可靠的开关。不挂进 nav，也不参与任何导航高亮。
    #   canon=None —— 不发分享卡片，不给错误页做分享预览。
    "404.html": page("页面不存在", "你要找的页面不存在。", nav(""), NOTFOUND_BODY, extra_css=COMPARE_CSS),
    "glossary.html": page("术语表", f"{len(GLOSSARY['terms'])} 条口径与指标定义：口径、单条成本、承诺期、倒挂、组合订阅等。",
                          nav("glossary"), glossary_body, canon="glossary", extra_css=COMPARE_CSS, extra_js=GLOS_JS),
    "prompts.html": page("提示词库", f"{CINE_N} 条电影技法与提示词模板：摄影机运动、灯光、构图、剪辑、胶片、镜头与大师肖像，可直接复制投喂 AI 生成器。",
                         nav("prompts"), cine_body, canon="prompts",
                         extra_css=sub_css(CINE_CSS) + COMPARE_CSS,
                         extra_js=CINE_JS.replace("__CINE__", CINE_JSON), self_imgs=True),
}


def _usable_dirs():
    """能写的发布目录。

    仓库外那份（../deploy）是给本机手动回滚包用的。在 CI 环境（Cloudflare
    构建容器）里，它的父目录是文件系统根，通常不可写 —— 那里必须**跳过而不是
    报错**，否则整次构建失败。仓库内那份才是 CI 真正需要的。
    """
    ok = []
    for d in DEPLOY_DIRS:
        try:
            os.makedirs(d, exist_ok=True)
            ok.append(d)
        except OSError as e:
            print("  · 跳过不可写的发布目录 %s（%s）" % (d, e.__class__.__name__))
    return ok


def write_all():
    # ROOT 那份供本地双击打开；发布目录内容逐字节相同
    dirs = _usable_dirs()
    # ⚠ 发布目录要【先清掉陈旧产物】再写 —— 生成器只覆盖不删除，
    #   删掉一个页面后旧 HTML 会一直留在发布包里（今天删排行榜页时踩到：
    #   仓库内那份删了，仓库外那份残留，打包时又冒出来）。
    #   只清已知的页面产物（PAGES 的键名 + .html），不碰 _headers 等附加文件。
    import glob
    for d in dirs:
        for f in glob.glob(os.path.join(d, "*.html")):
            if os.path.basename(f) not in PAGES:
                os.remove(f)
                print("  · 清掉陈旧产物 %s" % os.path.relpath(f, os.path.dirname(ROOT)))
    for d in (ROOT,) + tuple(dirs):
        os.makedirs(d, exist_ok=True)
    for name, html in PAGES.items():
        for d in (ROOT,) + tuple(dirs):
            with io.open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(html)
    # 公网附加文件：统一把作品指纹替换为当前值，并补上版本指纹
    for extra in ("_headers", "_redirects", "robots.txt", "LICENSE", "SECURITY.md"):
        src = os.path.join(ROOT, extra)
        if not os.path.exists(src):
            continue
        txt = io.open(src, encoding="utf-8").read()
        # 任何旧指纹（含 HX-CLB-XXXX / HX-CLB-WORK-XXXX）统一替换为当前作品指纹
        txt = re.sub(r"HX-CLB-[0-9A-Za-z-]+", FP_WORK, txt)
        comment = "# " if extra in ("_headers", "_redirects", "robots.txt") else ""
        edition_line = comment + "版本指纹 (Edition): " + FP_EDITION
        if "版本指纹" not in txt:
            txt = re.sub(r"(溯源指纹[^\n]*\n)",
                         r"\1" + edition_line + "\n", txt, count=1)
        else:
            txt = re.sub(r"(?m)^(?:# )?版本指纹 \(Edition\): HX-CLB-[0-9A-Za-z-]+$",
                         edition_line, txt, count=1)
        io.open(src, "w", encoding="utf-8").write(txt)
        for d in _usable_dirs():
            shutil.copy2(src, os.path.join(d, extra))
    # 二进制附加文件：**不能走上面那条路** —— 那一段会按 utf-8 读文件做指纹替换，
    # 碰到 PNG 会直接 UnicodeDecodeError。单独用 copy2 原样拷贝。
    for extra_bin in ("og.png",):
        src = os.path.join(ROOT, extra_bin)
        if not os.path.exists(src):
            print("  · 缺少 %s，跳过（跑 python build/make_og.py 生成）" % extra_bin)
            continue
        for d in _usable_dirs():
            shutil.copy2(src, os.path.join(d, extra_bin))
    for d in dirs:
        for font_asset in ("caliber-han.woff2", "caliber-latin.woff2", "caliber-wordmark.woff2",
                           "OFL-NotoSansSC.txt", "OFL-Inter.txt", "OFL-ArchivoBlack.txt", "Geist-Variable.woff2", "OFL-Geist.txt"):
            target = os.path.join(d, "fonts")
            os.makedirs(target, exist_ok=True)
            shutil.copy2(os.path.join(ROOT, "fonts", font_asset), target)
    # 提示词库配图：目录级同步（增量，按字节数判断是否需要重拷）
    _img_src = os.path.join(ROOT, "img", "cine")
    if os.path.isdir(_img_src):
        _n = 0
        for _d in _usable_dirs():
            _dst = os.path.join(_d, "img", "cine")
            os.makedirs(_dst, exist_ok=True)
            for _f in os.listdir(_img_src):
                _s, _t = os.path.join(_img_src, _f), os.path.join(_dst, _f)
                if not os.path.exists(_t) or os.path.getsize(_t) != os.path.getsize(_s):
                    shutil.copy2(_s, _t); _n += 1
        print("  配图同步：%d 个文件" % _n)
    # 赛事活动海报：目录级增量同步并清理发布目录中已下线的旧海报
    _ev_img_src = os.path.join(ROOT, "img", "events")
    if os.path.isdir(_ev_img_src):
        _ev_files = set(os.listdir(_ev_img_src))
        _en = 0
        for _d in _usable_dirs():
            _dst = os.path.join(_d, "img", "events")
            os.makedirs(_dst, exist_ok=True)
            for _old in list(os.listdir(_dst)):
                if _old not in _ev_files:
                    os.remove(os.path.join(_dst, _old))
            for _f in sorted(_ev_files):
                _s, _t = os.path.join(_ev_img_src, _f), os.path.join(_dst, _f)
                if not os.path.exists(_t) or os.path.getsize(_t) != os.path.getsize(_s):
                    shutil.copy2(_s, _t); _en += 1
        print("  赛事海报同步：%d 个文件（共 %d 张）" % (_en, len(_ev_files)))
    for d in dirs:
        if EVIDENCE:
            target = os.path.join(d, "img", "pricing")
            os.makedirs(target, exist_ok=True)
            for shot in EVIDENCE:
                name = shot["file"]
                shutil.copy2(os.path.join(ROOT, "img", "pricing", name), os.path.join(target, name))
    print("  静态文件指纹已同步：%s / %s" % (FP_WORK, FP_EDITION))


def selfcheck():
    """构建后自检：结构性问题必须在构建阶段暴露，而不是等到用户看见"""
    errs, warns = [], []
    for name, html in PAGES.items():
        o, c = len(re.findall(r"<div\b", html)), html.count("</div>")
        if o != c:
            errs.append(f"{name}: div 不配对 <div>={o} </div>={c}")
        if not html.startswith("<!DOCTYPE html>") or not html.rstrip().endswith("</html>"):
            errs.append(f"{name}: 文档首尾不完整")
        if html.count("<style>") != 1 or html.count("</style>") != 1:
            errs.append(f"{name}: style 标签数异常")
        if html.count("<script>") != 2 or html.count("</script>") != 2:
            errs.append(f"{name}: script 标签数异常")
        for tok in ("__PLANS__", "__PTN__", "__CDATA__", "__COST__", "__SANS__", "__DISP__", "__MONO__", "{f2(", "None"):
            if tok in html:
                errs.append(f"{name}: 残留占位符 {tok}")
        # ⚠ 只拦【资源加载】：src= 与 <link href=>。
        #   <a href="https://…"> 是导航链接（点了才走），不是资源请求 ——
        #   页脚的「问题反馈」外链就是它，早先判据过宽会把外链误判成外部依赖。
        _ext = re.search(r'src="https?://', html) or re.search(r'<link[^>]+href="https?://', html)
        if _ext:
            errs.append(f"{name}: 存在外部资源请求（应保持零外部依赖）")

        # ── 分享卡片 ──
        # 例外规则：og:image 允许出现绝对 URL，但**只允许指向本站自己**。
        # 卡片是本站唯一的流量入口（全站 noindex），一旦有人把外域图片塞进来，
        # 就等于在页面里挂了第三方请求 —— 这里把它锁死。
        if name == "404.html":
            if "og:image" in html:
                errs.append("404.html: 不该有分享卡片（不给错误页做预览）")
        else:
            for _k in ('property="og:image"', 'name="twitter:image"'):
                _m = re.search(_k + r'\s+content="([^"]+)"', html)
                if not _m:
                    errs.append(f"{name}: 缺少 {_k}（分享卡片）")
                elif _m.group(1) != SITE_URL + "/og.png":
                    errs.append(f"{name}: {_k} 不是本站地址 -> {_m.group(1)}")
            if 'name="twitter:card" content="summary_large_image"' not in html:
                errs.append(f"{name}: twitter:card 应为 summary_large_image")
            if 'property="og:image:width" content="1200"' not in html or \
               'property="og:image:height" content="630"' not in html:
                errs.append(f"{name}: og:image 尺寸声明缺失（部分平台据此决定是否出大图）")

    cost = PAGES["cost.html"]
    # 全站并集：JS/CSS/声明类检查必须在所有页面上找 —— 内容会随重构在页面间迁移，
    # 只查单页会在迁移后误报（三周期全清单迁到 cycles.html 时就撞过）
    _ALLHTML = "\n".join(PAGES.values())
    ids = set(re.findall(r'id="([a-z][a-z0-9-]*)"', cost))
    hrefs = set(re.findall(r'href="#([a-z][a-z0-9-]*)"', cost))
    miss = hrefs - ids
    if miss:
        errs.append(f"cost.html: 锚点无对应 id -> {sorted(miss)}")

    # 三张周期表结构一致：列数、行数、表头都须相同
    _ids = ("main", "main-q", "main-m")
    _cols = {}
    for _i in _ids:
        if f'id="{_i}"' not in cost:
            errs.append(f'cost.html: 缺少周期表 #{_i}')
            continue
        _blk = cost.split(f'id="{_i}"')[1]
        _th = len(re.findall(r"<th\b", _blk.split("</tr>")[0]))
        _td = len(re.findall(r"<td\b", _blk.split("</tr>")[1]))
        _cols[_i] = _th
        if _th != _td:
            errs.append(f'cost.html: #{_i} 表头 {_th} 列与数据行 {_td} 列不一致')
        _rows = len(re.findall(r"<tr\b", _blk.split("</tbody>")[0])) - 1   # 减去表头行
        if _rows != MAIN_N[{"main": "y", "main-q": "q", "main-m": "m"}[_i]]:
            errs.append(f'cost.html: #{_i} 行数 {_rows} 与数据层 {MAIN_N} 不符')
    if len(set(_cols.values())) > 1:
        errs.append(f"cost.html: 三张周期表列数不一致 {_cols}")
    n_th = _cols.get("main", 0)

    # ── 三周期全清单的「年付 / 条」列必须逐行等于主表单条成本 ──
    #    两表同序（均按 perVideo 升序）。这条检查的存在理由：曾把列序写成 年/季/月
    #    而表头写 月/季/年，整张表错位但每一列数字都「看起来合理」，肉眼与常规自检都抓不到。
    try:
        # 只取年付表（id="main" 之后到季付表之前），否则会把另外两张表的 data-rated 一并抓进来
        main_pv = re.findall(r'data-rated="([\d.]+)"',
                             cost.split('id="main"')[1].split('data-pt="q"')[0])
        # 新页里列序自检的锚点
        if 'id="main"' not in cost:
            raise RuntimeError('成本页缺少主表')
        # 三周期全清单表已迁到 cycles.html，改在那里比对
        blk = PAGES["cycles.html"].split('id="allperiod"')[1].split('id="appendix"')[0]
        tbl = re.search(r"<table.*?</table>", blk, re.S).group(0)
        heads = [re.sub(r"<[^>]+>", "", x).strip()
                 for x in re.findall(r"<th[^>]*>(.*?)</th>", tbl.split("</tr>")[0], re.S)]
        yi = next(i for i, hh in enumerate(heads) if hh.startswith("年付"))
        ap = []
        for rr in re.findall(r"<tr>(.*?)</tr>", tbl, re.S)[1:]:
            tds = re.findall(r"<td[^>]*>(.*?)</td>", rr, re.S)
            if len(tds) > yi:
                ap.append(re.sub(r"<[^>]+>", "", tds[yi]).replace("¥", "").replace(",", "").strip())
        if len(ap) != len(main_pv):
            errs.append(f"cost.html: 三周期全清单 {len(ap)} 行 vs 主表 {len(main_pv)} 行，行数不等")
        else:
            bad = [i for i, (a, b) in enumerate(zip(main_pv, ap), 1)
                   if abs(float(a) - float(b)) > 0.005]
            if bad:
                errs.append(f"cost.html: 三周期全清单「年付」列与主表单条成本不一致（第 {bad[:5]} 行）")
    except Exception as e:      # noqa: BLE001 —— 自检自身出错也必须暴露，不能静默
        errs.append(f"cost.html: 三周期全清单列序自检失败 -> {e!r}")

    # ── 数据范围文案一致性 ──
    #    页面上的口径声明必须与数据层同步。曾经的坑：数据层已扩到三周期，
    #    页面两处硬编码还写着「月度／季度会员后续补充」「仅在年费口径内成立」，
    #    与同一页的「已覆盖」表格自相矛盾，而所有结构与数值自检都是绿的。
    if SCOPE["current"] not in _ALLHTML:
        errs.append(f'全站未体现数据层口径范围「{SCOPE["current"]}」')
    for _stale in ("仅在年费口径内成立", "月度／季度会员后续补充",
                   "月度 / 季度 / 按次购买尚未纳入", "需单独归一化后并入"):
        if _stale in _ALLHTML:
            errs.append(f"残留过期口径文案「{_stale}」")

    # ── 死引用检查：防止后续改动留下指向已删元素的 JS / CSS ──
    js_all = "\n".join(re.findall(r"<script>(.*?)</script>", cost, re.S))
    ids_html = set(re.findall(r'id="([\w-]+)"', _ALLHTML))
    for eid in sorted(set(re.findall(r"getElementById\('([\w-]+)'\)", js_all))):
        if eid not in ids_html:
            errs.append(f"cost.html: JS 引用了不存在的元素 id -> #{eid}")
    _src = io.open(os.path.abspath(__file__), encoding="utf-8").read()
    css_block = _src[_src.index('CSS = r"""'):_src.index('JS = r"""')]
    # ⚠ 三个坑，早期版本都踩了，导致这条检查形同虚设：
    #   ① 在【整页】里搜类名 —— CSS 本身就在整页里，于是永远为真。
    #   ② 只搜成本页 —— 首页/榜单页用到的类会被误报。
    #   ③ 注释与 URL 里也含「.xxx」—— 须剔除注释，且点号前不能是字母（否则 www.w3.org 会抽出 .w3）
    css_block = re.sub(r"/\*.*?\*/", "", css_block, flags=re.S)
    _all = "\n".join(PAGES.values())
    _all_src = _all                       # 保留含 <script> 的版本，供运行时类扫描
    _all = re.sub(r"<style>.*?</style>", "", _all, flags=re.S)
    _all = re.sub(r"<script>.*?</script>", "", _all, flags=re.S)
    _used_cls = set()
    for _m in re.findall(r'class="([^"]*)"', _all):
        _used_cls.update(_m.split())
    # ⚠ 运行时注入的类也纳入「已用」集合。
    #   JS 里用 innerHTML 拼的 class 在静态 HTML 中必然搜不到，
    #   而这类写法会越来越多 —— 若只靠白名单，每新增一处就要手工登记，
    #   迟早漏掉，检查也就废了。改为直接扫 JS 字符串里的 class="…" 字面量。
    for _jsm in re.findall(r'class="([^"]*)"', "\n".join(
            re.findall(r"<script>(.*?)</script>", _all_src, flags=re.S))):
        _used_cls.update(_jsm.split())
    # 剩余白名单：只保留纯动态拼接、JS 里查不到字面量的类
    _RUNTIME_CLS = {"js", "in", "on", "top", "active", "pp", "pline", "combo-note", "tmx", "tip", "lg-mono", "ibody"}
    for cls in sorted(set(re.findall(r"(?<![\w./-])\.([A-Za-z][\w-]*)", css_block))):
        if cls not in _used_cls and cls not in _RUNTIME_CLS:
            errs.append(f"样式表里的 .{cls} 未在任何页面上使用")
    for m in re.finditer(r"^def (\w+)\(", _src, re.M):
        fn = m.group(1)
        if fn == "main":
            continue
        if len(re.findall(r"\b" + fn + r"\s*\(", _src)) <= 1:
            errs.append(f"build_site.py: 死函数 {fn}()")

    tmp = os.path.join(os.path.dirname(ROOT), "harvest", "_selfcheck.js")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    if NODE:
        for _js_page in ("cost.html", "events.html"):
            _page_js = "\n".join(re.findall(r"<script>(.*?)</script>", PAGES[_js_page], re.S))
            with io.open(tmp, "w", encoding="utf-8") as f:
                f.write(_page_js)
            r = subprocess.run([NODE, "--check", tmp], capture_output=True, text=True)
            if r.returncode != 0:
                errs.append(f"{_js_page}: JS 语法错误\n" + (r.stderr or "")[-500:])

    return errs, warns, n_th


errs, warns, n_th = selfcheck()
write_all()

print("=" * 78)
print(f"{BRAND} · {BRAND_CN}　指纹 {FP}")
print(f"口径 {SPEC}　|　汇率 1 USD = {RATE} CNY ({COST['fx']['asOf']})")
print("=" * 78)
print(f"{'#':>3}  {'平台':<11}{'档位':<10}{'积分档':<10}{'年费':>10}{'单条CNY':>9}{'元/秒':>7}{'月产能':>8}{'相对':>7}")
print("-" * 78)
for r in sorted(ROWS, key=lambda x: x["perVideo"]):
    price = f'{CU[r["cur"]]}{r["price"]:,}'
    print(f"{r['rank']:>3}  {r['plat']:<11}{r['tier']:<10}{(r['label'] or '-'):<10}{price:>10}"
          f"{r['perVideo']:>9.2f}{r['perSec']:>7.3f}{r['mCap']:>8.2f}{r['rel']:>7.3f}")
print("-" * 78)
print(f"共 {len(ROWS)} 档　最优 ¥{BEST:.2f}　最差 ¥{WORST:.2f}　极差 {WORST/BEST:.2f}×　"
      f"周期表 {len(PERIODS)} 张 × {n_th} 列")
print()
for name in sorted(PAGES):
    print("  %-24s %7d B" % (name, os.path.getsize(os.path.join(ROOT, name))))
print()
if errs:
    print("!! 自检未通过：")
    for e in errs:
        print("   -", e)
    raise SystemExit(1)
print("自检通过（13 项）：div 配对 / 文档完整 / style+script 标签 / 无残留占位符 / 零外部请求 / "
      "分享卡片 / 锚点有效 / 表头列数一致 / 三周期全清单列序 / JS 语法 / JS 引用的元素存在 / "
      "CSS 类页面存在 / 无死函数")
