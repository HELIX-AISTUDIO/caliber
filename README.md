# 画布平台 · Seedance 2.5 出片成本与性价比对比

**2026 年 12 月版**。订阅价格与固定规格扣分见[会员报价与来源](https://seedance-cost-benchmark.pages.dev/cost)和 `data/cost-seedance25.json`。活动页由 `data/promotions.json` 生成。下方「核心结论」保留首版历史快照。

站点默认口径为 **Seedance 2.5 标准版 · 480p · 16:9 · 30 秒 · 全能参考**。

会员报价覆盖十家平台，其中六家有标准版 480p 画布扣分记录。在可切换分辨率的页面选择 720p 时，即梦与 TapNow 使用 2026-09-21 留档积分。

---

## 这是什么

把有对应画布读数的会员档位折算成**同一条 30 秒视频的现金成本**，然后回答三个问题：

1. 每一档到底多少钱一条？
2. 按我的月产量，哪一档最省钱？
3. 这些平台的「便宜」是真规模效应，还是活动折扣撑起来的？

## 输出内容

| 章节 | 内容 |
|---|---|
| 计算口径 | 按订阅首期价格、周期基础积分和画布预估扣分计算 |
| 会员价格与积分档 | 月付、季付、年付首期和已核实的续费价 |
| 单条成本排行 | 对有画布读数或留档积分的档位排序，美元按采集日汇率折算 |
| 边际成本阶梯 | 每步升档值不值，标出各平台的「价格陷阱拐点」 |
| 达标总支出阶梯 | 按目标月产量反查最省档位（核心结论表） |
| 画布生成扣分 | 标准版、Flash、样片模式，各自对比 480p 和 720p |
| 活动及来源 | 平台活动、首购资格、赠送权益和采集当日截图 |
| 五类风险 | 含税务、积分清零、失败扣分等未纳入项 |

## 核心结论

> 以下数字保留 2026-09-21 的标准版 720p 历史快照。

| | 冠军 | 单条成本 | 本周期这笔钱 | 本周期总产出 |
|---|---|---|---|---|
| **月付** | 小云雀 超级会员 | **¥24.56** | ¥2,235 | 91 条 |
| **季付** | 即梦／小云雀 超级会员 | ¥30.00 | ¥8,189 | 273 条 |
| **年付** | 小云雀 高级会员 · 27.7K 档 | **¥19.30** | ¥10,699 | 554 条 |

- **年付最优 ¥19.30，最差 ¥106.29（Higgsfield Starter），极差 5.51 倍。**
- **季付全场无优势**：逐档位比三周期，年付胜出 43 次、月付 4 次、**季付 0 次**；
  另有 11 个档位「买 3 个月比按月买还贵」。**没有一档是季付最便宜。**
- **「单条成本最省」≠「花钱最省」**：年付单价冠军要 ¥10,699；月产 30 条时，
  买即梦高级会员 ¥7,799 反而更省（¥21.10/条）—— 因为冠军那档的产能用不完。
- **海外平台没有成本优势**：Higgsfield 最优档是全场最优的 **2.20 倍**。
- **积分随周期缩水会造成真实倒挂**：即梦标准会员月付给 4,000 积分、年付只给 2,210，
  于是年付单条成本比月付还贵 44%。

## 面向两类用户

| 用户 | 关心什么 | 站内对应 |
|---|---|---|
| **已决定买哪个周期** | 「这一笔钱在本周期内买到了什么」 | 切到该周期 → 各档位性价比排名；KPI 首卡写明「¥8,189 换 273 条」 |
| **还没想好周期与产量** | 「我大概做多少条，怎么买最省」 | 拖「月产量」滑块 → 跨周期反查最省方案 + 组合订阅 |

产能**间接决定性价比**（单条成本＝本周期实付 ÷ 本周期产能），故两者始终同屏呈现。

---

## 线上地址

**https://seedance-cost-benchmark.pages.dev**

托管于 Cloudflare Pages（Direct Upload）。2026-09-21 实测通过：

| 校验项 | 结果 |
|---|---|
| DNS | 172.66.44.147（Cloudflare 真实 IP） |
| 微信内置浏览器 UA | **HTTP 200** ✅ |
| Chrome UA | HTTP 200 ✅ |
| `X-Frame-Options` | `DENY` |
| `X-Robots-Tag` | `noindex, nofollow, noarchive, nosnippet, noimageindex, noai, noimageai` |
| `Content-Security-Policy` | `default-src 'none'` 起手，仅放行内联 style/script |
| `Referrer-Policy` / `X-Content-Type-Options` / `Permissions-Policy` | 均已下发 |

> `_headers` 在本托管上**由响应头实际下发**（非 `<meta>` 层面），因此 `frame-ancestors` 级别的防护也生效。

### 部署方式：已接 Git 自动部署

该项目已连接 `HELIX-AISTUDIO/caliber`，**`git push` 即上线**，无需手动上传。

| Cloudflare Pages 配置 | 值 |
|---|---|
| Production branch | `main` |
| Build command | （留空） |
| **Build output directory** | **`deploy`** |
| Root directory | `/` |

`deploy/` 是**仓库内**的发布包（含站点页面及图片），
由生成器与站点源码一起产出并提交 —— 因此发布出去的只有成品，源码与数据不外露。

> 生成器实际写两份：仓库内 `deploy/`（供 Cloudflare 发布）与仓库外 `../deploy/`
> （手动回滚包，Direct Upload 拖拽用）。两份内容逐字节相同。

**构建命令必须留空** —— 产物已在仓库里，不需要构建。填了只会多一类失败：

| 坑 | 说明 |
|---|---|
| **输出目录不能填 `.`** | Cloudflare 把它当字面路径，报 `Error: Output directory "." not found.`。必须填真实存在的相对路径（本仓库是 `deploy`） |
| **解释器是 `python3` 不是 `python`** | 构建镜像是 Linux，`python` 命令不存在。若确实要跑构建，写 `python3 build/build_site.py` |
| **改配置 ≠ 部署** | 保存构建配置后必须**再触发一次部署**，否则线上仍跑旧配置 |

> 这三条都是 2026-09-22 实际踩出来的。改配置类操作，**改完立刻触发部署并看构建日志**，
> 不要停在「配置看起来对」—— 站点当时是活的（旧部署），错误会一直藏着。

### 手动部署（备用）

若 Git 部署不可用，可用 `deploy/` 目录作为静态发布包。

---

## 部署要求（重要：微信内能否直开）

**本页若要发给别人在微信里点开，托管选择是决定性的。** 2026-09-21 实测各托管对「微信内置浏览器 UA」的响应：

| 托管 | 微信 UA 请求结果 | 微信内可直开 |
|---|---|---|
| **`*.app.workbuddy.host`（原托管）** | **HTTP 403 Forbidden** | ❌ 不可 |
| GitHub Pages（`*.github.io`） | HTTP 200 | ✅ 可 |
| Cloudflare Pages（`*.pages.dev`） | HTTP 200 | ✅ 可 |
| Netlify（`*.netlify.app`） | HTTP 200 | ✅ 可 |

### 结论

`workbuddy.host` **在服务端按 User-Agent 拦截所有含 `MicroMessenger` 的请求并直接返回 403**。这不是微信的域名黑名单，也不是需要备案的问题 —— 是托管方自己的策略。

因此：

- ❌ **前端改任何代码都无法绕过** —— 服务器根本没把 HTML 送出去，加「点右上角在浏览器打开」的引导遮罩同样看不到。
- ✅ **换到任一其他托管即可解决**，本页无需任何修改（页面本就是零外部依赖的单文件）。

### 推荐：Cloudflare Pages

理由有三：

1. 支持**直接拖拽文件夹上传**，不需要 git，不需要命令行，几分钟拿到 `*.pages.dev` 链接。
2. **不需要 ICP 备案**。
3. 本目录的 **`_headers` 会在 Cloudflare Pages 上真正生效** —— CSP、`X-Frame-Options`、`X-Robots-Tag: noai` 等响应头才会实际下发（GitHub Pages 会忽略 `_headers`，那些防护只停留在 `<meta>` 层面）。

若偏好 GitHub Pages：本目录已 `git init` 并提交完毕，建好空仓库后 `git push` 并在 Settings → Pages 开启即可。注意 `github.io` 在中国大陆网络下的连通性不稳定，建议先实测再对外分发。

---

## ⚠️ 价格时效性声明

会员价格、积分和限时权益随活动、渠道及账户资格变动。以价格页所标日期和对应官方来源为准。

请以下单时平台页面实际显示为准。

本作品的价值在于**方法**而非数字——归一化公式与阶梯算法在任何价格下都成立，把最新价格代入即可自行重算。

---

## 版权

版权所有 © 2026 HELIX AI Studio. **保留所有权利。**

溯源指纹：`HX-CLB-20260921-A215F0AB`

未经书面许可，**禁止**：复制或转载全文/部分内容、二次发布或镜像托管、商业使用、用于任何 AI 模型的训练或微调、移除版权声明与溯源指纹。
**允许**：转发原始链接、在注明作者与出处的前提下引用结论。

完整条款见 [LICENSE](./LICENSE)，保护措施及其技术边界见 [SECURITY.md](./SECURITY.md)。

---

## 技术说明

- **数据与页面分离**：所有内容来自 `data/*.json`，页面由 `build/build_site.py` 渲染。改数据不必碰模板。
- **单页零外部请求**：全站无 CDN、无外部字体、无统计脚本，CSS/JS 全内联。弱网与微信内都可秒开。
- **微信兼容**：适配 X5 内核（`backdrop-filter` 缺失时的 `@supports` 兜底、iOS 底部安全区、固定光晕合成层提升）。
- **移动端**：900 / 820 / 520px 三级断点，表格带横向滚动容器。
- **过渡动画**：`scroll-behavior:smooth` + 锚点 `scroll-margin-top` + IntersectionObserver 入场 + 子导航 scrollspy，全部有 `prefers-reduced-motion` 兜底。
- **打印友好**：`@media print` 浅色适配，存 PDF 时版权块与溯源指纹保留。

## 目录结构

```
index.html                 首页（构建产物）
cost.html                  平台成本对比（构建产物）
cycles.html                三周期全清单 · 动态排名（构建产物）
glossary.html              术语表（构建产物）
prompts.html               提示词库 · 电影技法与提示词（构建产物）
leaderboard-vlm.html       视觉理解模型排行榜（构建产物）
data/
  site.json                站点元数据：品牌、出品方、导航
  platforms.json           平台元数据：名称、颜色、币种、地区
  cost-seedance25.json     成本数据集：口径、汇率、单条积分、47 个积分档、风险项、来源
  glossary.json            术语词典：17 条口径与指标定义
  cinematique.json         提示词库数据集：2309 条技法 / 胶片 / 大师提示词（含来源与采集时点）
  leaderboard-vlm.json     排行榜数据集：维度权重、字段结构、entries
build/
  build_site.py            站点生成器（读 data/ → 输出六页 HTML）
  build_data.py            2026-09 首版数据初始化脚本
  audit_independent.py     独立数据审计（重算 + 与产物逐值对拍）
  smoke.js                 浏览器冒烟测试
  verify_all.py            产物结构自检
LICENSE                    版权许可条款
SECURITY.md                保护措施与技术边界说明
DESIGN.md                  设计系统（色板 / 字体 / 组件 / 多页面约定）
robots.txt                 反爬与反 AI 抓取指令
_headers                   Cloudflare Pages 安全响应头
.nojekyll                  GitHub Pages 用，禁 Jekyll 过滤
```

`deploy/` 为公网发布包（10 个文件，不含 `data/` 与 `build/`），由生成器自动产出。
**它在仓库内并已提交** —— Cloudflare Pages 连 Git 后从这里的产出发布，因此线上只有成品，源码与数据不外露。仓库外另有一份同名回滚包。

## 内容模型

四个概念，全站统一：

| 概念 | 含义 | 存放位置 |
|---|---|---|
| **平台 platform** | libtv / Neowow / 即梦 / 小云雀 / Higgsfield / Tapnow | `data/platforms.json` |
| **模型 model** | 被评测的模型 | `data/leaderboard-*.json` 的 `models` |
| **评测项 dimension** | 评分维度与权重 | `data/leaderboard-*.json` 的 `methodology.dimensions` |
| **数据点 entry** | 一条可比较的记录 | 各数据集的 `plans` / `entries` |

## 价格录入

在 `data/cost-seedance25.json` 更新会员报价快照、续费金额、积分及出处。`platformReview` 保存平台和报价的核对日期，各周期可通过 `priceDates` 单独标记日期。

限时权益维护在 `data/promotions.json`。每项活动保留来源和带时区的 `endsAt`，独立活动页按北京时间显示时间。官网只给截止日期时，取北京时间次日零点归档。浏览器到期后自动移入历史记录，旧活动的赠送成本按其留档报价和积分重算。

## 赛事活动与自动更新

独立赛事页 `events.html` 与会员积分核算完全隔离，数据维护在 `data/events.json`，自动监控源维护在 `data/event-sources.json`。浏览器端按实时时间自动流转「征集中 / 即将开赛 / 已结束」状态。

定时发现新赛事与规则变更由 GitHub Actions 工作流 `.github/workflows/sync-events.yml`（每天北京时间 09:00 运行，亦支持手动 `workflow_dispatch`）配合 `build/sync_events.py` 执行：

1. 在仓库 `Settings → Secrets and variables → Actions` 配置任一密钥以开启结构化抽取：
   - **推荐**：`GEMINI_API_KEY`（默认 `gemini-2.5-flash`，原生支持 Google Search 联网发现，可在 Variables 中用 `GEMINI_MODEL` 覆盖）
   - **备选**：`OPENAI_API_KEY`（兼容任意 OpenAI 格式接口，可在 Variables 中配置 `OPENAI_BASE_URL` 与 `OPENAI_MODEL`）
2. 在 `Settings → Actions → General` 勾选 `Allow GitHub Actions to create and approve pull requests`。
3. 巡检发现确凿新增或变更后，脚本先经强字段门禁校验，再依次跑完 `build/build_site.py` 与 `build/audit_independent.py`，全部通过才自动更新 `bot/sync-events` 分支并提 PR；确认合并进 `main` 后由 Cloudflare Pages 自动发布。未配密钥时自动降级为官方源可达性巡检。

## 周期结构（月付 / 季付 / 年付）

`PLANS[].credits[]` 每个选项带三个周期的实付总额：

| 键 | 含义 | 缺省行为 |
|---|---|---|
| `price` | 年付实付总额（主表基准） | 必填 |
| `m` | 首月实付 | 有月付时填写 |
| `q` | 首季实付 | 有季付时填写 |
| `mCr` / `qCr` | 对应周期的每月基础积分 | 缺省同年付积分 |
| `renewal` / `mRenewal` / `qRenewal` | 对应周期的续费实付 | 有官网依据时填写 |
| `priceDates` | 单档各周期的价格核对日期 | 缺省用平台日期 |

## 新人引导与术语出口

站点定位是专业测评，术语照用不换 —— 缺的只是「读者从哪知道它什么意思」：

| 组件 | 行为 |
|---|---|
| **新人引导弹窗** | 首次访问出现，3 步（这是什么 / 怎么看 / 看之前请知道），第 1 步就有 ✕ |
| **阅读路径条** | 常驻数据页顶部，可「不再提示」；给跳过弹窗或隔几天回来的人 |
| **术语提示** | 桌面悬停出浮层、手机点击就地展开；`T(key, label)` 支持保留页面现有用词只链词典 |
| **术语表页** | 17 条定义带锚点，可被任意页面的术语深链 |

## 产能口径开关

「能做多少」有两种看法，用户自选：

- **每月**（默认）：91 条/月 —— 跨周期比较时口径统一
- **整个周期**：季付 273 条/季、年付 1,092 条/年 —— 回答「这一笔钱买到多少产能」

**只改显示单位，不改比较逻辑** —— 年付「每年 360 条」与「每月 30 条」是同一件事，
两种口径下排名与结论完全一致。

## 独立数据审计

`build/audit_independent.py` —— **不复用 `build_site.py` 的任何计算函数**，
从原始 JSON 用另一套写法重推 133 条记录（47 档 × 可用周期），
再与 `cost.html` / `cycles.html` 的产物**逐值对拍**。

覆盖：基础常量边界 / 单条成本·产能·元每秒逐条重算 / 各周期极值 /
三张主表的数值与**排名顺序** / 并列检测 / 跨周期比价自洽。

> 为什么要独立写一遍：用同一套函数验同一套函数等于没验。
> 本脚本首次运行时曾抓出两处「站点对、脚本错」的误报，都追到了根因
> （前瞻正则漏匹配、月产能误用年付积分），没有靠放宽阈值蒙混过去。

## 填写表读写：格式容错

`site/build/form_io.py` 是填写表的读取适配层。**所有脚本一律走 `read_table()`，不要直接 `csv.reader`。**

原因（2026-09-21 事故）：用 Excel/WPS 打开 `包月包季数据填写表.csv` 后保存，
Excel 会强制写成 XLSX 二进制而扩展名仍是 `.csv` —— 下游一律 `utf-8-sig` 读，全部崩。
数据没丢，但整条流水线断掉。

`read_table()` 按**魔数**判断真实格式（`PK\x03\x04` = ZIP/XLSX），是 CSV 就按 CSV 读，
是 XLSX 就解析 `xl/worksheets/sheet1.xml`。**格式不影响流水线。**

配套脚本：

| 脚本 | 用途 |
|---|---|
| `build/form_io.py` | 格式容错读写（CSV ⇄ XLSX） |
| `build/sync_form.py` | 用 CSV 重新生成 md 表格块，保证两份逐格一致 |
| `build/verify_form.py` | 填写表体检：缺口 / 季付溢价 / 与数据层积分一致性 / 备注违规词 / 三周期单调性 / 年付无优惠 |
| `build/preview_periods.py` | 生成 `周期结构核对.md`（数据入库前的结论预演，非站点交付物） |

## 页面结构（5 页）

| 页面 | 内容 | 导航项 |
|---|---|---|
| `index.html` | 首页：两条对比线入口 | 首页 |
| `cost.html` | 平台成本对比：左栏选项 + 全档位对比 / 先别急着下单两个视图 | 平台成本对比 |
| `cycles.html` | **三周期全清单 · 动态排名**：左栏选指标/周期/排序/平台，主区动态出排名条；下方是该页原有的 6 组原始数据与方法论 | 三周期全清单 |
| `glossary.html` | **术语表**：17 条口径与指标定义，每条带锚点 | 术语表 |
| `prompts.html` | **提示词库**：2309 条电影技法与提示词模板，检索 / 板块筛选 / [Subject] 替换 / 一键复制 | 提示词库 |
| `leaderboard-vlm.html` | 视觉理解模型排行榜（待回填） | 视觉理解模型排行榜 |

> 原先「04 更多对比数据」整块嵌在成本页里，与成本页主表在语义上重复（都是成本数据），
> 且 6 组折叠表在长页里几乎没人展开。现已独立成页并重构为可交互的排名图 ——
> **成本页负责「看结论」，全清单页负责「查细节」**。

### 排名图的刻度（改前必读）

条长＝**相对最优倍数的平方根压缩**，不是数值比例：

```
rel = 越低越好的指标 → v / best；越高越好的指标 → best / v      （1 = 最优）
t   = sqrt((rel - 1) / (maxRel - 1))
条长 = (1 - t) × 100%
```

**为什么不用线性**：单条成本 19.30～21.10 的前 12 名只差 9%，线性刻度下条形几乎一样长
（实测 100% / 99.2% / 99.2%，肉眼无从分辨），而尾部 106.29 是 5.51 倍 —— 两者无法在同一线性刻度上同时看清。
平方根压缩后头部展开到 100%→86%，可分辨；尾部压到 0。

⚠ 服务端 `chart_rows()` 与前端 `renderChart()` 的刻度**必须完全一致**，
否则首屏（服务端渲染）与切换指标后（JS 重绘）的条长会不同 —— 已经踩过一次。

## 浏览器冒烟测试（强烈建议构建后跑）

```bash
# 需先指向托管 node 工作区的依赖（playwright-core）
NODE_PATH="<托管node>/workspace/node_modules" node build/smoke.js --shots
```

**为什么需要**：`build_site.py` 里的 12 项自检只能验证「能解析的东西」——
标签配对、列数、锚点、JS 语法、CSS 类是否被用到。而**已经发生过的线上问题全部是它抓不到的**：

| 事故 | 自检能否发现 |
|---|---|
| 周期按钮绿框不跟随（JS 选择器指向已改名的类，静默失效） | ✗ |
| 移动端侧栏吸顶挡住内容、控件被挤出视野 | ✗ |
| `buy` / `period` 视图横向溢出 775px（flex 交叉轴未 stretch） | ✗ |
| 手指停在表格上整页滑不动（`overscroll-behavior:contain` 吃掉手势） | ✗ |

这四类只有**真浏览器 + 真交互**能发现。冒烟测试覆盖桌面（1440×900）与手机（430×900）两档共 32 项，
包括：周期切换时按钮高亮/KPI/表格**三处必须同时跟随**、三个视图各自无横向溢出、
卡片区滚轮位移 > 100px、能滚到页底、抽屉开关、平台筛选、零 JS 报错。

失败时退出码为 1，可直接接进构建后钩子。依赖：`playwright-core` + 本机 Edge
（不下载浏览器，省几百 MB；`CALIBER_EDGE` 环境变量可覆盖浏览器路径）。

## 移动端结构（与桌面不同，改前先读）

| 控件 | 桌面 | 手机（≤1020px） |
|---|---|---|
| 全局导航 | 顶部横向菜单 | **汉堡菜单**（`#nBurger` / `#nDrop`） |
| 查看方式 | 左侧栏 | **内容区顶部横滚 tab**（`.tabs`，学 arena.ai：常驻可见优于藏起来） |
| 会员周期 / 月产量 / 平台 | 左侧栏常驻 | **底部摘要条 + 底部抽屉**（`#moOpen` → `.side.open`） |
| 数据表 | 7 列表格 | **每档一张两行卡片**（约 85px/档） |

三条踩过的坑（改动时务必保住）：
1. `.app` 窄屏转纵向时**必须显式 `align-items:stretch`** —— 否则交叉轴按内容宽度定尺寸，主区被 760px 表格撑宽、整页横向溢出
2. 内层滚动容器**不能用 `overscroll-behavior:contain`** —— 手机上手势会被它吃掉，页面滑不动
3. 窄屏卡片形态的 `overflow` 覆盖**必须用 `.tw.scroll-y.tw-main` 这个特异性** —— 只用 `.tw-main` 压不住 `.tw.scroll-y`

## 如何新增一个榜单页

三步，不需要碰模板：

1. 在 `data/` 新建 `<榜单>.json`，照 `leaderboard-vlm.json` 的字段结构填
   （`methodology.dimensions` 定权重、`entries` 放数据、`fieldSchema` 写字段说明）
2. 在 `build/build_site.py` 里加一个 `render_<榜单>()` —— 可直接复用排行榜页的渲染函数
3. 在 `data/site.json` 的 `nav` 数组加一项，导航自动出现

然后运行 `python build/build_site.py` 重新生成。**加数据即出榜，模板无需改动**（已实测验证）。

## 本地查看与构建

```bash
# 直接看（产物已在仓库内，无需构建）
双击 index.html

# 重新生成
python build/build_site.py

# 独立重算成本与产能，并与生成页面核对
python build/audit_independent.py
```

## 部署

```bash
python build/build_site.py     # 生成站点 + 刷新 deploy/
git push                       # Cloudflare 自动拉取并发布
```

详见上方「线上地址」与「部署方式」。

---

<sub>溯源指纹 HX-CLB-20260921-A215F0AB · 版权所有 (c) 2026 HELIX AI Studio</sub>
