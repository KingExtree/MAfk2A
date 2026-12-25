# campaign.json 体检报告

> 对照 `pipeline-guide` 的审查清单，对 `assets/resource/pipeline/campaign.json` 做静态审计。
> 审计日期：2026-11-24　审计对象：46 个节点 / 991 行　**本报告不修改任何代码**。
> 规范来源：`~/.dsh/skills/pipeline-guide/SKILL.md` + `field_reference.md`。
>
> **2026-11-24 更新**：第五节第 1、3 项已修复（见文末「修复记录」）。本文全部数据为**修复前基线**，用于对照。
>
> **2026-12-06 复核**：本文是**历史审计记录**，文中的节点数、`_550` 家族、缩放方案等都是当时的快照，不要当作现状。
> 当前 `campaign.json` 为 60 个节点，入口已改为「玩法目录 → 挂机关卡」，见文末「十二、2026-12-06 流程改版」；点歪兜底见「十三、2026-12-07」。
> `_550` 家族与 `tools/scale_*.py` 已删除；720/1080 结构对齐见文末「十一、当前结构快照」。

## 一、结论速览

| 指标 | 数值 |
| --- | --- |
| 节点总数 | 46（base 18 / `_550` 14 / `_1080` 14） |
| 真识别节点 | **9**（TemplateMatch：3 组胜负指示 + 3 组推荐阵容） |
| 默认 DirectHit 节点 | **37**（省略 `recognition` = 不看画面直接执行） |
| Click 动作 | 24（其中 **21 个**是"盲点 + 只有一个后继"） |
| 显式设置 `rate_limit` | **0**（全部继承默认 1000 ms） |
| 显式设置 `pre_delay` | **0**（全部继承默认 200 ms） |
| `next` 长度 ≥ 2 的节点 | **0**（长度分布：0 个后继 14 个，1 个后继 32 个） |
| 有 `on_error` 的节点 | 12 |
| 主链固定等待 | **10.1 秒**（不含识别、不含战斗本身） |

一句话：**这是一条"盲点为主、单一后继、靠固定延迟推进"的链路**，与 `pipeline-guide` 的"识别→操作→识别"核心原则正好相反。

## 二、逐条对照审查清单

| # | 清单项 | 结论 | 依据 |
| --- | --- | --- | --- |
| 1 | 字段名拼写、类型合法 | ✅ | `python tools/check_pipeline.py` 通过；46 个节点均有 `$__mpe_code` 位置 |
| 2 | 无不必要的 `pre_delay` / `post_delay` / `timeout` | ❌ | 31 个节点显式 `post_delay`（最高 2500 ms）；另有 15 个继承默认 200 ms；主链合计 10.1 s |
| 3 | `next` 覆盖所有可能画面（弹窗/加载/异常） | ❌ | 没有一条 `next` 有 2 个以上候选，全部是"唯一后继" |
| 4 | 每次点击后有识别验证 | ❌ | 21 个盲点点击中只有 `OpenRecommended` 之后有识别；`UseFormation → StartBattle` 是连续两次盲点 |
| 5 | ROI / target 基于统一基准 | ⚠️ | 项目用 720×1280 竖屏（与 guide 举例的 1280×720 方向相反，但内部自洽）；`_1080` 那套是手录，无换算一致性 |
| 6 | JSON 格式化 | ✅ | 4 空格缩进、LF 行尾，符合 `.gitattributes` / `.prettierrc` |
| 7 | `locales/` 多语言 | N/A | 全项目无 OCR 节点 |
| 8 | OCR `expected` 写完整文本 | N/A | 同上 |
| 9 | 优先用中间节点，避免重复点击 | ⚠️ | `StartBattle` 用了 `repeat: 3`（同坐标连点三次），正是 guide 警告的"重复点击可能作用于下一界面的其他元素" |
| 10 | 不引用内部节点 | N/A | 无 `__` 前缀节点 |

## 三、重点问题

### P0-1　没有回退链：`next` 全部是单后继

- 数据：`next` 长度分布 = 0 个后继 14 个节点 / 1 个后继 32 个节点 / ≥2 个 **0** 个节点。
- 影响：`pipeline-guide` 要求"扩充 next 列表，覆盖当前操作后所有可能画面，力争一次截图命中"。现在的写法里，任何一次识别偏差都没有第二候选，只能落到 `on_error`（而 46 个节点中只有 12 个有）。
- 建议：入口类节点（`CampaignPhantomEntry` / `CampaignNormalEntry` / `OpenRecommended`）的 `next` 扩成"目标 + `[JumpBack]` 回退 + `[JumpBack]` 弹窗/加载处理"三元组。

### P0-2　主链 10.1 秒固定等待

| 节点 | `pre_delay` | `post_delay` | `repeat` 额外 | 小计 |
| --- | --- | --- | --- | --- |
| CampaignPhantomEntry | 200（默认） | 2500 | 0 | 2700 |
| OpenRecommended | 200 | 2000 | 0 | 2200 |
| TryFormation | 200 | 200（默认） | 0 | 400 |
| UseFormation | 200 | 1000 | 0 | 1200 |
| StartBattle | 200 | 2000 | 1000（3 次点击间隔） | 3200 |
| WaitBattleEnd | 200 | 200（默认） | 0 | 400 |
| **合计** | | | | **10 100 ms** |

- 这还只是"一个阵容的一次尝试"。`campaign_state` 允许 10 个阵容 × 2 种关卡类型，全部失败再整轮重试。
- `post_delay` 分布：2500 ms × 6、2000 ms × 9、1500 ms × 3、1000 ms × 6、800 ms × 6、500 ms × 1。
- 建议：这些等待本质上是在"等画面切换"，属于 guide 说的"应该用识别节点解决，而不是延迟"。可改为 `post_wait_freezes`（等画面稳定）或直接在 `next` 里放目标节点的识别。

### P0-3　盲点链：点完不验证

- 21 个节点同时满足「默认 DirectHit」+「Click」+「唯一后继」，其中包括 `UseFormation → StartBattle` 这样的连续盲点段。
- 真机日志已经证明后果：`CampaignPhantomEntry` 一次点击坐标失效 → `Actuator::click failed to get target rect` → `PipelineTask node not completed` → `Tasker.Task.Failed`，整个任务 3 秒内结束。
- 建议：至少把"再次战斗（RETRY_BUTTON）/ 使用阵容（UseFormation）/ 开始战斗（StartBattle）"三处改为模板识别定位（识别到按钮再点，`target: true` 或指向识别节点），彻底摆脱坐标依赖。

### P1-1　默认 `rate_limit: 1000` 未显式清零

- 46 个节点没有一个设置 `rate_limit`，全部继承 1000 ms。
- 后果：`next` 识别不中时，以 1 秒/次的节奏重试；配合默认 `timeout: 20000`，单个节点最坏会白等 20 秒才走 `on_error`。
- 建议：对确认"点完就该切界面"的节点显式写 `rate_limit: 0`、`pre_delay: 0`；`post_delay` 按实际需要保留。注意 `rate_limit: 0` 会让失败重试变成高频轮询，需真机看 CPU 与响应。

### P1-2　`StartBattle` 的 `repeat: 3`

- 三套分辨率各有一个 `repeat: 3` + `repeat_delay: 500` 的开始战斗节点。
- guide 明确提醒：不要对同一按钮重复点击，第二次点击可能落在下一界面的别的元素上。
- 建议：`repeat` 改回 1，用 `next` 里的重试链（配合 `max_hit`）代替连点。

### P1-3　终端节点语义藏在 Python 里

- `next` 为空的 14 个节点中，`WaitBattleEnd` / `HandleVictory` / `CampaignRecover` 是"静态图里是终点、实际流向由 `override_next` 决定"。
- 后果：JSON 静态看不出流程图；接手的人（或下一个 agent）必须读 `my_action.py` 才知道走向。
- 建议（推荐做法）：把"等战斗结束"交给框架的识别循环——`WaitBattleEnd` 的 `next` 写成 `["HandleVictory", "HandleDefeat"]`，让这两个节点各自带 `VictoryIndicator` / `DefeatIndicator` 识别并把 `timeout` 设到 300000，就可以完全删掉 `WaitForBattleEnd` 里的 Python 轮询（也顺手解决"轮询间隔 3 秒"这个硬编码）。

### P2　跨分辨率一致性与重复维护

- `_1080` 坐标与 base 之间没有可复现的映射：同为 `y=1071` 的两个节点，在 `_1080` 下分别是 `916` 和 `911`（手录试错痕迹）。
- 一套流程手工三份（18 + 14 + 14），改一处要同步三处；目前只有 `tools/check_pipeline.py` 做"成对存在 + 越界"的结构性检查，查不出坐标含义漂移。
- 建议：短期靠检查脚本兜住"漏改/越界"，中期考虑单源 + 生成（但必须先有真机校准数据，否则自动缩放会静默改变现有行为）。

## 四、已经达标的项

- `on_error → CampaignRecover`（12 个关键节点）：这是本仓库目前唯一符合 guide "失败要有兜底"精神的部分。
- `tools/check_pipeline.py`：覆盖了"引用存在性、分辨率成对、坐标越界、模板存在"，属于 guide 审查清单第 1 条的自动化落地。

## 五、建议的修复顺序

| 顺序 | 动作 | 风险 | 收益 |
| --- | --- | --- | --- |
| 1 | 全节点显式 `rate_limit: 0` / `pre_delay: 0`，`post_delay` 按需下调 | 低（只影响等待） | 主链可省约 10×200 ms，失败重试更快 |
| 2 | `StartBattle` 去掉 `repeat: 3`，改 `next` 重试 | 低 | 消除 guide 点名的重复点击隐患 |
| 3 | `WaitBattleEnd` 的轮询改由 `next` + 识别 + `timeout` 承担 | 中（要改 3 个节点的 next 与识别） | 删掉 Python 轮询，静态图完整 |
| 4 | `UseFormation` / `StartBattle` / `RETRY_BUTTON` 改模板识别 | 中（要裁模板图） | 从"盲点"变"识别驱动"，直击当前主要失败模式 |
| 5 | 入口节点扩 `next` 回退链（`[JumpBack]`） | 中 | 点偏不再整链失败 |

> 说明：本报告只做静态审计，未在真机上验证任何改动效果。第 3~5 项建议先在 720×1280 真机上做单点验证，再推全流程。

---

## 六、修复记录（2026-11-24，只做"不需要截图"的部分）

### 已完成

| 项 | 改动 | 覆盖范围 |
| --- | --- | --- |
| 第五节 1 | 所有节点显式 `pre_delay: 0`、`rate_limit: 200` | 46 个节点 |
| 第五节 3 | `WaitBattleEnd`（×3）由 Custom 轮询动作改为「next 识别循环」：`next=[VictoryIndicator, DefeatIndicator]`、`timeout: 300000`、`rate_limit: 3000`、`on_error: [CampaignStop]`；同时删除 `agent/my_action.py` 里的 `WaitForBattleEnd` 自定义动作（约 40 行） | 3 个等待节点 + 1 个 Python 类 |
| 配套 | `VictoryIndicator` / `DefeatIndicator`（×3）补 `next` → 对应 `HandleVictory` / `HandleDefeat` | 6 个节点 |

**关于 `rate_limit: 200` 而不是 guide 建议的 0**：0 会让"识别不中"时的重试变成满速截图循环（本机截图约 49 ms/次），失败路径上每秒会打二十多张图；200 ms 已经把默认的 1 秒等待压到 1/5，又不至于把截图打满。这是对 guide 的**有意偏离**，已在此记录。

**效果（静态推算）**

- 主链固定等待：`10 100 ms → 8 700 ms`（省掉 6 次 `pre_delay` 200 ms 与等待节点自身的 200 ms）。
- 识别不中时的重试节奏：`1000 ms/次 → 200 ms/次`（同 20 s 超时下，最坏重试次数从 20 次升到 100 次，属预期）。
- 战斗结算等待：由 Python 每 3 秒轮询、最多 100 次，变成框架按 `rate_limit: 3000` 轮询、最多 100 次——节奏一致，但少了一个自定义动作，且流程图在 JSON 里完整可见。

### 暂缓：第五节第 2 项（`StartBattle` 的 `repeat: 3`）

复核后**推翻我自己在报告里的"低风险"判断**：`repeat: 3` 不是随手写的冗余，而是盲点点击之间唯一的重试手段——`UseFormation` 点完就切界面，`StartBattle` 只能靠"连点 3 次、间隔 500 ms"提高命中率。在没有识别节点之前删掉它，会把出手成功率往下压。

结论：这项应该和第 4 项（按钮模板识别）一起做，届时 `repeat` 可以直接删、改用 `next` 重试链 + `max_hit`。

### 待真机验证

1. `WaitBattleEnd` 的 `timeout: 300000` 是否覆盖最长战斗（含 5 分钟以上的挂机关）。
2. `rate_limit: 3000` 在该节点上的实际节奏是否符合"3 秒看一眼"的预期（若框架把它当作别处的限流，实际可能是 1 秒一轮——不影响正确性，只影响 CPU 与识别次数）。
3. 胜负识别命中后是否立即进入 `HandleVictory` / `HandleDefeat`（`VictoryIndicator` 的 `timeout: 1000` 只约束它自己到 `HandleVictory` 的那一跳，`HandleVictory` 是 DirectHit，应立即命中）。

### 仍未解决（等截图/真机）

- 第五节第 4 项：`UseFormation` / `StartBattle` / 重试按钮改模板识别——**已在第七节做完**（真机试点）。
- 第五节第 5 项：入口节点扩 `[JumpBack]` 回退链（需回退与弹窗节点）。
- 主链里 `post_delay: 2500/2000/1000` 在改造前**是承重结构**，不能单独下调；现在 `StartBattle` / `UseFormation` / `BattleRetry` 已有识别兜底，只剩入口那两跳还在靠转场等待。

## 七、真机试点：把盲点点击换成模板识别

### 7.1 这次能做的前提（环境侧，先说清楚）

游戏是 **High 完整性**进程，而 MaaFramework / 我们这边的合成输入都要过 UIPI。实测结论：**MFAAvalonia 必须以管理员身份运行**，否则表现为"识别到了、点了没反应、日志里也没有报错"。本次试点是在 windows-mcp（管理员 DSH 下的独立进程）里点鼠标验证的，链路为：

```
主城 → 点「先锋关卡 666」→ 赛季挂机关卡界面 → 点「幻灵挑战」/「挑战」→ 编队准备界面
```

客户区正好 720×1280（窗口 742×1336），**与 pipeline 基准 1:1**，所以截图坐标 = 客户区坐标，不需要缩放换算。这一点是本次能做模板识别的基础，之前的 1280×720 云游戏窗口做不到。

### 7.2 真实界面和 pipeline 假设的对照

| 节点 | pipeline 假设 | 真实界面（2026-11 版本） |
|---|---|---|
| `CampaignPhantomEntry` / `CampaignNormalEntry` | (190,1071) / (551,1071) 盲点 | ✅ 对得上：「幻灵挑战」/「挑战」正好在这两个位置 |
| `StartBattle` | (607,1193) 盲点、`repeat: 3` | ✅ 位置对得上：绿色「战斗」按钮；但不需要 `repeat` |
| `OpenRecommended` | ROI `[111,1128,178,135]` 里点「推荐阵容」 | ⚠️ 是同一个按钮，但文案改成了「**通关阵容**」；点它弹出推荐阵容面板 |
| `UseFormation` | (424,1054) 点「使用阵容」 | ✅ 对得上：那个位置是弹窗里的「**一键采用**」；准备界面上没有它，只有弹窗里有 |

结论：**这条三段链本身是对的**，变的只是按钮文案——`推荐阵容` → `通关阵容`、`使用阵容` → `一键采用`，箭头仍是弹窗右侧那个圆形 ▶（最多翻到第 10 个推荐阵容）。所以这一节最初那版"链路不成立"的判断是错的，已按实测更正。


### 7.3 已落地：三处盲点点击改成模板识别

四个模板（全部 `tools/make_template.py` 裁的，都在 `assets/resource/image/`）：

| 模板 | 尺寸 | 客户区位置 | 用途 |
|---|---|---|---|
| `clearance_formation_720p.png` | 162×118 | (120,1138)–(282,1256) | 准备界面「通关阵容」按钮 → `OpenRecommended` |
| `recommended_apply_720p.png` | 280×102 | (250,998)–(530,1100) | 弹窗「一键采用」按钮 → `RecommendedPanel` / `UseFormation` |
| `recommended_next_720p.png` | 50×54 | (642,650)–(692,704) | 弹窗右侧 ▶ 箭头（`TryFormation` 的落点校验用，见下） |
| `battle_button_720p.png` | 154×74 | (532,1158)–(686,1232) | 准备界面绿色「战斗」按钮 → `StartBattle` |
| `retry_button_720p.png` | 370×85 | (330,1160)–(700,1245) | 战败弹窗绿色「再次挑战」按钮 → `BattleRetry` |
| `victory_challenge_720p.png` | 190×57 | (500,1168)–(690,1225) | 胜利结算页右下角绿色「挑战」按钮 → `VictoryChallenge`（点它直接进下一关） |
| `phantom_challenge_720p.png` | 160×50 | (140,1103)–(300,1153) | 关卡选择页左侧「幻灵挑战」按钮 → `CampaignPhantomEntry` |
| `normal_challenge_720p.png` | 120×50 | (450,1103)–(570,1153) | 关卡选择页右侧「挑战」按钮 → `CampaignNormalEntry` |
| `town_stage_entry_720p.png` | 40×30 | (118,1230)–(158,1260) | 主界面左下角「先锋关卡」里的「关卡」二字 → `CampaignTownEntry` |

交叉验证（同一套 UI 静态资源，跨截图应当像素级一致；"不该命中"用来确认不误报）：

| 模板 | 同界面另一张 | 不该命中的界面 |
|---|---|---|
| `battle_button_720p` | 1.0000 | 关卡界面 0.3232 / 主城底栏 0.5091 |
| `clearance_formation_720p` | 1.0000 | 主城底栏 0.2201 / 关卡界面 0.4305 |
| `recommended_apply_720p` | 1.0000 | 弹窗底缘 0.5003 |
| `recommended_next_720p` | 1.0000 | — |
| `retry_button_720p` | 1.0000（另一次独立截图） | 关卡选择界面底栏 0.1363 |
| `victory_challenge_720p` | 1.0000（ROI 内 NCC 复算，落点 client (500,1168)） | 下一关准备界面底栏 0.5308 |
| `phantom_challenge_720p` | 1.0000 | 主城底栏 0.3639；右侧「挑战」按钮区 0.1701 |
| `normal_challenge_720p` | 1.0000 | 主城底栏 0.3778；左侧「幻灵挑战」按钮区 0.1490 |
| `town_stage_entry_720p` | 1.0000 | 关卡选择页底栏 0.2865 |

顺带一个发现：旧的 `Recommended_720p.png` 在这块按钮上还能打到 **0.9681**（默认阈值 0.8 就能过），所以它不是"完全失效"，而是"一直在凑合"——新版模板是 1.0000。旧文件现在没有节点引用了，`_550` / `_1080` 变体仍在用旧图。

节点改动：

- `OpenRecommended`：`TemplateMatch(clearance_formation_720p)` + Click，`next` → `RecommendedPanel`；旧模板 `Recommended_720p.png` 换掉。
- **新增 `RecommendedPanel`**：`TemplateMatch(recommended_apply_720p)` + `DoNothing`，`next` → `TryFormation`，`on_error` → `CampaignRecover`。它的作用是**给后面那串 Python 盲点翻身做守卫**——弹窗没打开就不许点箭头。
- `UseFormation`：`TemplateMatch(recommended_apply_720p)` + Click，`post_delay` 1000 → 300（弹出窗关掉后 `StartBattle` 会自己等按钮出现）。
- `StartBattle`：`TemplateMatch(battle_button_720p)` + Click，删 `repeat: 3` / `repeat_delay: 500`，`post_delay` 2000 → 1000。
- **新增 `BattleRetry`**：`TemplateMatch(retry_button_720p)` + Click，`next` → `OpenRecommended`，`on_error` → `CampaignRecover`。战败弹窗上那颗绿色按钮的实际文案是「**再次挑战**」（不是「再次战斗」），旧代码的 `RETRY_BUTTON` 盲点坐标 (511,1207) 换成这条链路。
  - 配套改了 `agent/my_action.py`：`CampaignNextFormation` 在"换下一个阵容"分支不再自己 `_click("RETRY_BUTTON")`，改为 `override_next(["BattleRetry"])`，把点击交给 pipeline。
- `BattleRetry_550` / `BattleRetry_1080`：这两个分辨率没有模板，保留原来的盲点坐标（(395,933) / (1197,1024)，与 `coords.py` 一致）作为兜底，行为与改造前相同。
- 所有 Click **都不写 `target`**——不写时框架点识别框中心，正好是按钮中心。

真机验证（这四个点击点我都按"模板中心"实点过一遍）：点「通关阵容」弹窗打开 ✓、点 ▶ 推荐阵容从「七七四十九」翻到「姜撞大菠萝」✓、点「一键采用」弹窗关闭且阵容生效 ✓。只剩「战斗」没实点（会真开打，留给你跑）。

`_550` / `_1080` 变体**未动**：本机只有 720p 现场，没有那两个分辨率的截图，凭猜写模板比盲点更危险。


### 7.4 顺带补的工具：`tools/make_template.py`

以前模板是"从编辑器截图里手抠"，尺寸和内容都靠眼睛。现在固定成三步：

```bash
python tools/make_template.py 截图.png --crop 532,1158,686,1232 --name battle_button_720p \
    --verify 另一张同界面.png --verify 不该命中的界面.png
```

裁 → 存进 `assets/resource/image/` → 打印每张验证图的最高分与位置。只依赖 numpy + Pillow（不需要 opencv）。这次的两个模板就是它裁的。

### 7.5 还剩下的盲点

1. **`TryFormation` 里的 ▶ 点击仍是 Python 按坐标点**（`coords.RIGHT_ARROW = (658,682)`，实测箭头圆心 (667,677)，都在按钮内）。它要按阵容序号点 N-1 次，次数是动态的，pipeline 的 `repeat` 表达不了，所以留在 Python；但现在前面有 `RecommendedPanel` 兜底、后面有 `UseFormation` 兜底，点空的后果从"整轮崩"降成"多翻一页/走恢复"。它的模板 `recommended_next_720p.png` 已经裁好放进 `assets/resource/image/` 了，哪天要改成"先识别再点"，素材是现成的。
2. **`_550` / `_1080` 两套节点还是盲点**（含刚加的 `BattleRetry_550` / `BattleRetry_1080`），等有那两个分辨率的机器再补模板。
3. 观察记录（留给后续决策）：准备界面上有游戏自带的「**自动挑战**」，关卡界面右侧还有「**连续代理**」。如果这两个能连续自动打，pipeline 也许只该负责"什么时候该换阵容"，重复战斗交给游戏自己。

### 7.6 真机第一轮跑通后暴露的两个流程问题

第一次完整跑通（模板加载修好之后）拿到两个真实问题，都不是识别问题：

| 现象 | 根因 | 处理 |
|---|---|---|
| 模板一直报 `templates or threshold is empty` | MPE 用**相对路径**加载 bundle（`path=.`），模板按进程 cwd 解析；加载资源和识别时 cwd 不一样，`./image/*.png` 全部落空（源码里路径不存在是静默 `continue`） | 建目录 junction 把 `image/` 放到两个可能 cwd 下（`/image`、`assets/image`），临时方案，见 7.6 说明 |
| 战斗胜利后直接回主页面，不继续下一关 | `CampaignResetFormation` 里盲点 `NEXT_BUTTON` (494,1210)，在当前版本结算页上不是「下一关」 | 删掉这次点击；新增 `VictoryChallenge` 节点识别结算页右下角的「挑战」按钮（`victory_challenge_720p.png`）并点它，直接进下一关的准备界面 |

**关于 junction**：这是绕开 MPE"相对路径 + cwd 漂移"的权宜之计。等确认 cwd 稳定在哪一层之后，只保留对应的那一个 junction；根治要在 MPE 侧用绝对路径加载 bundle，或在 agent 启动时 `os.chdir()` 到固定目录（当前 `agent/main.py` 已经 chdir 到仓库根，但资源加载发生在 MPE 主进程里，所以管不到它）。

### 7.7 硬约束：agent 自定义动作有 5 秒响应超时

第一版"等结算 6 秒"是写在 Python 里 `time.sleep(6)` 的，结果整轮任务在胜利那一刻失败：

```
09:18:21.855 AgentClient::action_agent  [node_name=HandleVictory] [custom_action=CampaignResetFormation]
09:18:26.863 WRN Transceiver::poll socket is not alive [elapsed=5002ms] [timeout_=5000ms]
09:18:26.863 ERR Transceiver::recv recv canceled
09:18:26.863 ERR AgentClient::action_agent failed to send_and_recv [req_id=21]
09:18:26.864 Node.Action.Failed → 09:18:28.872 Tasker.Task.Failed
```

框架侧等 agent 回包的上限是 **5000 ms**，超过就判 `socket is not alive`、节点失败；之后迟到的 `override_next` 打到已销毁的 context（`context not found [context_id=...]`）。

**规则**：任何自定义动作/识别里都不能做长时间等待，等待要放在节点字段里（框架侧计时，没有这个上限）。

**最终采用的等待布局**（用户指出"胜利后等 6 秒没有意义"）：

| 节点 | 字段 | 值 | 理由 |
|---|---|---|---|
| `HandleVictory` ×3 | `post_delay` | 1000 | 胜利后不需要空等，`VictoryChallenge` 自己会一直识别「挑战」 |
| `VictoryChallenge` | `post_delay` | 500 | 点完挑战给画面一点切换时间 |
| `OpenRecommended` ×3 | `pre_delay` | **1500** | **进入关卡有入场动画，动画期间「通关阵容」能被识别到但点不动**——`pre_delay` 的语义正是"识别到后、执行动作前的延迟" |

`CampaignFormationSelect` 的翻页间隔也从 0.5 s 压到 0.4 s（翻到第 10 个阵容时 9 次点击 ≈ 4.1 s，仍在 5 s 内）。

> 更精确的做法是 `pre_wait_freezes`（等到画面静止再动作，自适应动画时长），但它的对象格式本项目还没验证过，先用固定 `pre_delay` 稳妥；1500 ms 不够时再换。

### 7.8 入口也换成模板识别，并支持两个起始页面

原来入口是全套盲点：(190,1071) 点幻灵挑战、(551,1071) 点挑战。现在三处入口都改成识别后点：

| 节点 | 识别 | 动作 | 之后 |
|---|---|---|---|
| `CampaignTownEntry`（新） | 主界面左下角「先锋关卡」里的「关卡」二字，ROI `[60,1170,200,110]` | Click 识别框中心 | → `CampaignPhantomEntry` / `CampaignNormalEntry`（按模式） |
| `CampaignPhantomEntry` | 「幻灵挑战」按钮，ROI `[60,1020,340,140]` | Click | → `OpenRecommended` |
| `CampaignNormalEntry` | 「挑战」按钮，ROI `[420,1020,300,140]` | Click | → `OpenRecommended` |

**两种起始页面怎么同时支持**：靠 `next` 的**候选列表**，不是 `on_error` 回退。`CampaignInit` 在运行时把 `AutoCampaign` 的 `next` 改写成 `[CampaignTownEntry, 入口节点]`：

- 从主界面开始：`CampaignTownEntry` 认出「关卡」→ 点它进关卡页 → 它自己的 `next` 走入口节点；
- 已经在关卡页：`CampaignTownEntry` 认不到（实测该页底栏相关度只有 0.2865）→ 框架在**同一轮**里接着试入口节点。

**这里踩过一个坑（值得记住）**：第一版把"已在关卡页"的回退写在 `CampaignTownEntry.on_error` 里，用户实测"从关卡页开始没有反应"。原因是——**经过 `next` 进入的节点识别失败时，框架不会执行它自己的 `on_error`**，只会把整个候选列表一轮轮重试，直到父节点超时（默认 20 s）。日志里就是每秒五次的 `recognize_list [list=[CampaignTownEntry]]` 反复出现。所以跨页面分派必须用候选列表，`on_error` 只用于"真正失败后的兜底"。

两点设计取舍：

1. **「关卡」只裁两个字**（40×30）——按用户说明，前面的字/数字会变（`先锋关卡 676` 的编号每天在涨），只留稳定部分。靠 ROI 把它锁在左下角那块区域，避免匹配到「赛季挂机关卡」标题里的"关卡"。
2. **「挑战」模板不能和胜利结算页那颗混用**：结算页的「挑战」在 y 1168~1225，关卡页的在 y 1103~1153，靠 ROI 的 y 区间（1020~1160 vs 1120~1280）天然隔开，不互相误伤。

`_550` / `_1080` 三套入口节点仍保留原来的盲点坐标——那两个分辨率没有模板，等有机器再说。

### 7.9 点击没生效就再点的重试链（试点）

需求：每个按钮点完之后，如果画面没有变化，就再点一次，最多重复两次。

先明确一点：**maafw 没有"前后帧差分"的原语**。`post_wait_freezes` 是"等画面停止变化"，而点击没生效时画面本来就静止，它会立刻返回"稳定"，不会告诉你这次点击没生效。所以"是否生效"只能落在**下一屏能不能被认出来**上——这也正是本项目一直在用的思路。

**为什么不用 `max_hit` 限次**：`max_hit` 是"该节点在一次任务里最多命中几次"，而我们的流程是**一个任务里无限循环推关**，`OpenRecommended` 每过一关就要命中一次，设 `max_hit: 3` 会在第 3 关之后把它永久跳过。所以次数上限只能用"镜像节点"显式串成链。

试点两个节点（都是"点完应当立刻换屏"的）：

| 节点 | 动作 | `timeout`（给下一屏多久） | `next`（下一屏锚点） | `on_error`（再点一次） |
|---|---|---|---|---|
| `OpenRecommended` | 点「通关阵容」 | 2000 | `RecommendedPanel`（弹窗里的「一键采用」） | `OpenRecommendedRetry1` |
| `OpenRecommendedRetry1` | 同上 | 2000 | 同上 | `OpenRecommendedRetry2` |
| `OpenRecommendedRetry2` | 同上 | 2000 | 同上 | `CampaignRecover` |
| `UseFormation` | 点「一键采用」 | 2000 | `StartBattle`（弹窗关掉后会露出「战斗」） | `UseFormationRetry1` |
| `UseFormationRetry1` | 同上 | 2000 | 同上 | `UseFormationRetry2` |
| `UseFormationRetry2` | 同上 | 2000 | 同上 | `StartBattle`（让它自己认一次，认不出它走 Recover） |

代价与副作用：

- 正常路径**不受影响**：锚点一出现就继续，重试节点根本不执行。
- 失败一次多花约 2.5 s（重试节点的 `post_delay: 500` + `timeout: 2000`）。
- `OpenRecommended` 若误判重试，第二次点击会落在已经打开的弹窗背景上（=「点击空白处关闭」），把弹窗关掉；紧接着的重试又会把它打开——属于自我修复，最坏多两次点击。
- 「战斗」这一跳**故意没加**：点完要打完一整场，下一屏锚点几十秒后才出现，短 `timeout` 会误判成"没生效"而连点三次。

**扩展到入口与结算链路**（同一天做的第二批，节点数 56 → 66）：同样形状，`timeout` 放宽到 3000（这些点击后面跟着转场动画，3 秒才够）：

| 节点 | 点 | 锚点 | 两级重试后兜底 |
|---|---|---|---|
| `CampaignTownEntry` | 主界面「关卡」 | 模式对应的入口节点 | `CampaignRecover` |
| `CampaignPhantomEntry` | 「幻灵挑战」 | `OpenRecommended`（准备界面的「通关阵容」） | `CampaignRecover` |
| `CampaignNormalEntry` | 「挑战」 | 同上 | `CampaignRecover` |
| `VictoryChallenge` | 结算页「挑战」 | 同上 | `CampaignRecover` |
| `BattleRetry` | 「再次挑战」 | 同上 | `CampaignRecover` |

`CampaignTownEntry` 的重试节点有一个额外约束：它的 `next` 是**运行时**由 `CampaignInit` 改成当前模式的入口节点的（幻灵 / 普通），所以 `CampaignInit` 里那次 `override_pipeline` 必须把 `CampaignTownEntry`、`CampaignTownEntryRetry1`、`CampaignTownEntryRetry2` 三个一起改，否则普通模式会串到幻灵去。

同时把 `OpenRecommended`（及 `_550`/`_1080`）的 `pre_delay` 从 1500 降到 **500**——进关卡那一下动画其实没到 1.5 秒，500ms 就够点了。

### 7.10 分辨率支持：把 550×978 归一化到 720×1280

之前每个分辨率一套节点（`_550` 15 个、`_1080` 15 个），模板靠 `tools/scale_images.py` 的 `scale = (sx*sy)**0.5` 缩放复制。这条路的问题在于 `TemplateMatch` **没有尺度参数**——缩放出来的模板在非整数倍下重采样，文字和图标像素对不齐，阈值只能放松。

根因其实是**我们自己把框架的归一化关掉了**：`CampaignInit` 里调的 `set_screenshot_use_raw_size(True)`，而绑定自己的 docstring 就写着"此选项可能导致在不同分辨率的设备上坐标不正确"。

现在竖屏改成：

```python
context.tasker.controller.set_screenshot_target_long_side(1280)
```

- 720×1280：长边本来就是 1280，不变；
- 550×978：长边 978 → ×1.3088 → **720×1280**（比例 0.56237 vs 0.5625，差 0.02%，看不出形变）。

于是识别、模板、ROI、点击坐标全部落在 720 空间，点击由框架换算回真实分辨率。配套改动：

- `coords.RESOLUTION_SUFFIX["550x978"] = ""`（与 720 共用一套节点）；
- `coords._NORMALIZED_TO = {(550, 978): (720, 1280)}`，`set_resolution()` 先把真实分辨率换算到工作空间；
- `_RES_SUFFIX` 运行期只剩 `""` 和 `"_1080"` 两种。

`_550` 那 15 个节点**暂时保留但已无引用**——先不删，万一归一化在别的机器上有问题可以立刻回退。确认稳定后再清理，同时可以一并退役 `tools/scale_images.py` / `tools/scale_pipelines.py`。

横屏 1920×1080 本次不动：`_1080` 节点和 `raw_size` 策略保持原样。真要做，得单开一套横屏资产——长边归一后是 1280×720，而游戏内容是竖屏 letterbox 在中间，模板根本对不上。

验证方法：把游戏分辨率切到 550p 跑一次，日志应打印 `[CampaignInit] 分辨率=550x978（工作空间 720x1280）` 和 `已设置截图长边缩放为 1280`；`OpenRecommended` 能命中，就说明归一化和坐标换算都对。

## 八、重试链踩到的第一个真 bug：耐心太短 + 重试反而把弹窗关掉

现象（用户）：「不管成功还是失败，第二次进入点通关阵容时都点歪了，两个分辨率都会这样。」

日志（`maafw.log`，两次任务运行）给出的机制是两条独立缺陷叠在一起：

**① 弹窗只有 2 s 耐心。** `OpenRecommended.timeout` 是 2000 ms，也就是点完「通关阵容」只给弹窗 2 s 去被认出。实测弹窗滑入后「一键采用」有时要 2 s 之后才稳定到能被匹配，于是这一跳判失败。

**② 重试把已经打开的弹窗点关掉。** 判失败后进 `OpenRecommendedRetry1`，它重新点「通关阵容」——可这时弹窗其实**已经打开并盖住了那颗按钮**，这一下点的是弹窗背景，等于「点击空白处关闭」。接着 `Retry1` 自己也识别不到按钮（被弹窗盖住），`Retry2` 同样，最后 `[ERR][PipelineTask.cpp][L80] error handling loop detected [node.name=OpenRecommended]`，整条任务直接失败。这就是"第二次进入必定失败"的来源。

调参前后：

| 字段 | 之前 | 现在 | 理由 |
|---|---|---|---|
| `OpenRecommended.pre_delay` | 500 | **1200** | 500 ms 时点击落在准备界面的入场动画里，第一轮实测连点 3 次才打开弹窗 |
| `OpenRecommended.timeout` | 2000 | **4000** | 给弹窗滑入留时间 |
| `OpenRecommendedRetry1/2.timeout` | 2000 | **4000** | 同上 |
| `OpenRecommendedRetry2.on_error` | `CampaignRecover` | **`RecommendedPanel`** | 最后一次重试若连按钮都认不到，说明弹窗已开——先再看一眼弹窗，而不是直接走恢复 |
| `OpenRecommended.post_delay` | 2000 | **500** | 耐心已经交给 `timeout` 的轮询，这里不必再固定睡 2 s |

教训：**用"下一屏能不能认出"做点击生效判定时，`timeout` 必须比目标界面自身的动画时间长；而重试动作本身必须幂等**——像「通关阵容」这种"点开一个覆盖住按钮的弹层"的按钮，重试等同于关闭，所以重试前应先确认弹层没开。本项目当前是用"最后一次重试改去看弹层"来兜的；更彻底的做法是把重试拆成"先等待再判定"和"再点一次"两步。

## 九、第二个真 bug：对"点完就离页"的按钮，重试方向是反的

现象（用户）：「这次作战成功是进下一关时点歪了。」

日志（`maafw.log` 10:55:20–28）说明**点击根本没歪**：

```
10:55:22.125 run_action Click box=[451,1152,190,57] point=(529,1161) success=true  [name=VictoryChallenge]
10:55:25.769 VictoryChallengeRetry1 失败  box=[508,1210,190,57] score=0.191394
10:55:28.849 Task timeout [pretask.name=VictoryChallenge] [reco_timeout=3000ms]
             → PipelineTask bad next → error handling loop detected → Tasker.Task.Failed
```

- 22.1 s 点下去的那一刻，命中框正是结算页右下角的「挑战」按钮，`success=true`；
- 23.1–25.1 s `OpenRecommended` 在找准备界面的「通关阵容」，分数 0.12–0.15（关卡页特征），随后出现空帧——这一轮转场比之前慢，3 s 内没等到锚点；
- 25.8 s 重试节点再去认「挑战」，**按钮已经随离页消失**（0.19 分），两级重试必然全灭；
- 链尾兜底是 `CampaignRecover`，于是一次成功的点击被判成失败，还绕成 `error handling loop detected`。

**根因是重试的方向错了**：对"点完就离页"的按钮（先锋关卡、幻灵挑战、挑战、再次挑战、结算页挑战），点成功时按钮**本来就会消失**，"按钮还在不在"不能当作"上次有没有点上"的判据。所以重试链的尾巴不能落到 `CampaignRecover`，而应该落到**下一屏的锚点**上——锚点认不出才是真失败。

修法：

| 字段 | 之前 | 现在 |
|---|---|---|
| 五个导航类节点 `timeout` | 3000 | **4000**（给转场动画留时间） |
| `XRetry2.on_error` | `CampaignRecover` | 该族的 `next[0]`（下一屏锚点） |
| `CampaignTownEntry*` 的运行时 override | 只改 `next` | `Retry2` 连 `on_error` 一起改成当前模式的入口 |

这样三种情形都收敛到正确行为：

1. 点击成功、转场慢 → 重试认不到按钮（已经走人）→ 落回锚点，接着往下走；
2. 点击真的没点上、按钮还在 → 重试再点一次（用户要的机制）；
3. 两次都没点上 → 锚点也认不出 → 走各自的恢复链路。

顺带一个环境结论：**游戏窗口位置每次启动都会变**（本轮 `hwnd 27398256`，window `(1368,25)-(2110,1361)`、client 原点 `(1379,70)`；早先是 `(1714,0)` / `(1725,45)`）。但客户区始终是 720×1280，模板与 client 坐标系一一对应，**模板不需要跟着窗口位置改**——只有用桌面截图做辅助测量时才要重新读原点。

### 9.1 补刀：这次"点歪"还有第二个原因——模板没完整落在按钮内部

用户随后确认「点到了挑战按钮上面一点，导致返回了选关页面」，对照日志就能算出为什么：

- 旧模板 `victory_challenge_720p.png` 是 190×57，裁的时候**带进了按钮上方的页面空白**（按钮实际在 client y 1170~1265，模板覆盖 1160~1217 附近）；
- 命中框 `box=[451,1152,190,57]` 的中心是 `(546,1180)`，正好压在按钮**上边缘**；
- 实际点击点是 `(529,1161)`——比按钮上边缘还高 9 px，落在按钮外面的背景上。

也就是说：模板只要"跨在按钮边上"，命中框中心就可能落在按钮外面；此时即使识别分数满分（0.99），点击也会落空。

修法：把模板换成**完全位于按钮内部**的文字裁片——`victory_challenge_720p.png` 重裁为 160×60，取 client `(450,1172)-(610,1232)`，只含绿底 + 「挑战」二字（不含战力数字、不含按钮边），整页自匹配 1.0000；阈值同步放宽到 **0.80**（这张来自 719×1274 的截图，经 LANCZOS 重采样到 720×1280）。

通用规则（比"裁掉会变的东西"更进一步）：**模板必须完整落在按钮内部，并且四周留出容错边距**。这样即使点击点相对命中框中心有 ±20 px 的系统性偏差（本项目的 Win32 点击就有这个现象），也仍然落在按钮上。

## 十、1920×1080 横屏：另起一套，不与 720 共用模板

### 10.1 先测清楚：1080 是**真横屏 UI**，不是竖屏 letterbox

早先 1280×720 那次（`log_20260825_221853`）游戏把竖屏内容用黑边塞进横屏窗口，导致 `failed to get target rect`。这次把客户端调到 1920×1080 后实测是**另一种情况**：整屏都是游戏内容，UI 重新排版过——底栏在正中、先锋关卡在左下、世界在右下。

所以 1080 **不能**复用 720 的模板，也不能靠缩放模板凑合（`TemplateMatch` 没有尺度参数）。`_1080` 那 14 个盲点节点是逐个换成真机模板重建的。

窗口几何（`ctypes` + `EnumWindows` / `GetClientRect` / `ClientToScreen`，开头先 `SetProcessDpiAwarenessContext(-4)`）：hwnd 会变、窗口位置每次启动都会变，但**客户区恒为 1920×1080**，所以模板与客户区坐标一一对应，不需要跟着窗口位置改。

### 10.2 九张 1080 模板

客户端坐标，与 `campaign.json` 里的 ROI 同一坐标系：

| 模板 | 尺寸 | 位置 | 用途 |
|---|---|---|---|
| `town_stage_entry_1080p.png` | 82×20 | (30,1034) | 主界面左下「先锋关卡」 |
| `phantom_challenge_1080p.png` | 130×40 | (655,890) | 关卡页「幻灵挑战」 |
| `normal_challenge_1080p.png` | 105×42 | (1195,888) | 关卡页「挑战」 |
| `clearance_formation_1080p.png` | 87×84 | (545,958) | 准备界面「通关阵容」 |
| `start_battle_1080p.png` | 130×48 | (1215,968) | 准备界面绿色「战斗」 |
| `recommended_apply_1080p.png` | 158×52 | (940,864) | 推荐阵容弹窗「一键采用」 |
| `recommended_next_1080p.png` | 52×52 | (1188,556) | 弹窗右侧 ▶ 翻页箭头 |
| `victory_challenge_1080p.png` | 90×40 | (1135,994) | 结算页绿色「挑战」 |
| `retry_button_1080p.png` | 150×50 | (1118,1012) | 战败页「再次挑战」 |

取证方法：游戏必须在前台，用 `mcp__windows__Screenshot(region=客户区)` 截 1:1 帧，再用 `tools/make_template.py` 裁。**这个 Unity 窗口不支持 `PrintWindow`**（`GetLastError()=5`），后台抓图只会拿到被遮挡的桌面；进入关卡瞬间还有黑色斜线转场，要等 2~3 s 再截。

### 10.3 移植时踩到的五个坑（都是"720 有、1080 漏了"）

1. **候选列表少一项**：`CampaignInit` 里用 `[_task("CampaignTownEntry"), entry]` 才支持"主界面/关卡页"两种起步；1080 早期只走了 `entry`，主界面起步时 20 秒空转到超时，表现是"点了没反应"。
2. **`VictoryChallenge_1080` 不存在**：720 的 `VictoryChallenge` 是后来才加的，1080 没跟着建，而 `_task("VictoryChallenge")` 在 1080 下会拼出这个名字 → 断链。
3. **`CampaignResetFormation` 的分支**：原来 1080 走 `_entry_node(mode)`（关卡页入口模板），在结算页上认不出来 → 通关后卡住。现在三种分辨率统一走 `VictoryChallenge`。
4. **弹窗锚点漏配**：`OpenRecommended_1080.next` 直接写了 `TryFormation_1080`（无识别的 Custom 动作），点空也不会失败 → 重试链根本不触发。必须对齐 720：`next` 指向 `RecommendedPanel_1080`（认「一键采用」），认不出才算这次点击没生效。
5. **`pre_delay` 漏配**：720 的 `OpenRecommended` 有 `pre_delay: 1200`（进关卡有入场动画，动画期间能识别到按钮但点不动），1080 写成 0 → 必然点空。这条最容易漏，因为它是"数字"不是"结构"。

`tools/compare_families.py` 就是为第 5 类问题写的：逐字段比对 720 与 `_1080` 两个家族（动作类型、识别类型、`next`/`on_error` 的对应关系、`timeout`/`pre_delay`/`post_delay`/`rate_limit`/`repeat`），把"结构没对齐"一次性列出来。

### 10.4 重试链的收敛规则（两个分辨率共用）

```
主节点 --next(下一屏锚点)--> 成功
   \--timeout / 识别失败--> Retry1 --> Retry2 --> CampaignRecover
```

- **点击没生效**（按钮还在）→ 重试节点能重新识别到按钮 → 再点一次；
- **点击生效了**（按钮消失、页面已切走）→ 重试识别不到 → 落到 `CampaignRecover`。

> 更正（2026-12-07）：上一条只在「重试节点被命中执行过」时成立。重试节点如果**认不到**（按钮已随点击消失），框架会直接判 `error handling loop detected` 并让任务失败，不会再落到 `CampaignRecover`。现状与修法见「十四」。

**链尾绝不能指回祖先节点**（例如 `VictoryChallenge_1080Retry2 → OpenRecommended_1080`），否则框架判 `error handling loop detected`，整个任务瞬间失败。

### 10.5 超时：点击链路 5 s（2026-12-07 起）

2026-12-06 曾把"点完等下一屏"的节点统一成 12000 ms；实测转场不超过 5 s 后，2026-12-07 把当时显式写 12000 的 24 个节点（三组重试链、`CampaignStagePage`、`CampaignStageFallback`）统一降到 **5000 ms**，并给 720 侧的 `RecommendedPanel` / `StartBattle` 补上显式 5000——此前这两个 720 节点靠默认 20000，和 `_1080` 的 12000 并不一致。

| 节点 | 值 | 为什么不能跟着 5 s |
|---|---|---|
| `WaitBattleEnd` ×3 | 300000 | 要覆盖最长战斗 |
| `VictoryIndicator` / `DefeatIndicator` ×6 | 1000 | 是"胜负命中后跳往 HandleVictory/Defeat"的一跳，不是在等界面 |
| `CampaignStageProbe` ×2 | 3000 | 启动探测，不属于点击链路 |
| `CampaignOpenPlayMenu` / `CampaignOpenAfkStage` / `CampaignEnterStage*` / `CampaignVictoryContinue` / `HandleDefeat` ×2 | 默认 20000 | 这些节点失败会直接 `CampaignStop` 或 `CampaignRecover`，多等的代价比误判失败小；要降需单独评估 |

于是点空时一次补点最多等 5 s，三次全空（首点 + Retry1 + Retry2）最长约 15 s 加各节点 `post_delay`。

### 10.6 部署侧还有一个坑：目录联接会被"材料化"

MPE 用**相对路径**加载资源（`MaaResourcePostBundle [path=.]`），所以模板按 `<cwd>/image/` 找、agent 按 `<assets>/agent/main.py` 启动。开发树里靠两个目录联接把真实位置接过去：

```
image          -> assets/resource/image
assets/image   -> assets/resource/image
assets/agent   -> agent
```

它们一旦被某个工具还原成普通目录，就会留下陈旧副本：模板加载不到（报 `templates or threshold is empty`，其实是"文件没找到"）、agent 跑的是旧代码（**改了代码但完全没有效果**，而且没有任何报错）。

排查一句话：

```bash
powershell -NoProfile -Command "Get-Item image,assets\image,assets\agent | Select-Object Name,LinkType"
```

`LinkType` 不是 `Junction` 就是被还原了。修复：`python tools/fix_image_links.py` 重建两个 image 联接；`assets/agent` 需要手动 `New-Item -ItemType Junction -Target <绝对路径>`（用 `..\agent` 会被解析成上一级目录而失败）。

## 十一、当前结构快照（2026-12-06 复核）

- **节点**：56 = 720 家族 28 + `_1080` 对齐族 28（入口与结算已改为固定坐标，见「十二」）；`$__mpe_config_campaign` 不计入。
- **`_550` 家族已删除**：550×978 靠「长边归一化到 1280」共用 720 节点与模板，配套的 `tools/scale_images.py` / `tools/scale_pipelines.py` 已退役。
- **720/1080 对齐检查**：`python tools/compare_families.py` 现在只把**结构差异**（动作/识别类型、`next`/`on_error` 接线、节点缺失）判为失败（退出码 1），时序差异输出 `NOTE`，`--strict` 才一并失败。已接入 `.github/workflows/check.yml`，改 pipeline 时 CI 会拦住结构漂移。
- **本次对齐的尾部节点**（`on_error` 由 `CampaignRecover` 改为各自的 `next[0]`，与 720 行为一致；否则 1080 下重试第 2 次失败会直接跳恢复出口；这批节点随后在「十二」的入口/结算改版中整组删除）：
  `OpenRecommended_1080Retry2`、`VictoryChallenge_1080Retry2`、`BattleRetry_1080Retry2`、`UseFormation_1080Retry2`、`CampaignTownEntry_1080Retry2`、`CampaignPhantomEntry_1080Retry2`、`CampaignNormalEntry_1080Retry2`。
- **未引用素材**：
  - `Recommended_720p.png` / `Recommended_1080p.png`：旧版「通关阵容」模板，保留作比对基线（旧图仍能打到 0.9681，见正文模板比对一节）；
  - `recommended_next_720p.png` / `recommended_next_1080p.png`：弹窗翻页箭头素材，`TryFormation` 目前走坐标盲点，改成「先识别再点」时可直接用；
  - `Recommended_550p.png`、`victory_indicator_550p.png`、`defeat_indicator_550p.png` 已随 `_550` 家族删除。
- **已知时序差异**（逐分辨率现场调出，非结构问题，`compare_families.py` 会以 `NOTE` 列出）：`StartBattle_1080.pre_delay=1200`（720 为 0）、`BattleRetry_1080.post_delay=500`（720 为 1500）。若确认某条应与 720 一致，直接改 JSON，对应对齐后 `NOTE` 会消失。

## 十二、2026-12-06 流程改版：入口与结算点改成固定坐标

> 本节是**当前实现**，覆盖前面各节里关于入口按钮、结算页「挑战」按钮的描述。

改版需求（用户提出）：

1. 主界面起手不再识别「关卡」，固定走「玩法目录 → 挂机关卡」；
2. 赛季挂机关卡页不再识别「幻灵挑战」「挑战」，改为识别右下角「连续代理」确认已进页，再按模式点固定坐标；
3. 战斗结算页不再识别底部「挑战」按钮，直接点固定坐标；
4. 「玩法目录」「挂机关卡」改成截图识别，不再用固定坐标点；
5. 任务必须能从**主界面**和**赛季挂机关卡页**两种现场起手。

新链路（720 为基准，`_1080` 同名 + 后缀）：

| 节点 | 类型 | 720 参数 | 作用 |
|---|---|---|---|
| `AutoCampaign` | Custom `CampaignInit` | — | 读 attach、设分辨率、改写 probe/stage 的去向 → `[CampaignStageProbe, CampaignOpenPlayMenu]` |
| `CampaignStageProbe` | TemplateMatch `continuous_agent_720p.png`，ROI `[560,1140,160,140]`，`timeout` 3000 | — | 起手探测：已经在关卡页就直接进关；3 s 未命中则落到下一个候选 |
| `CampaignOpenPlayMenu` | TemplateMatch `play_menu_720p.png`，ROI `[200,1140,180,140]` | 点命中框，`target_offset [13,-47,0,0]` | 底栏「玩法目录」，`post_delay` 1200，失败 → `CampaignStop` |
| `CampaignOpenAfkStage` | TemplateMatch `afk_stage_card_720p.png`，ROI `[30,630,220,100]` | 点命中框，`target_offset [-7,-106,0,0]` | 玩法菜单「挂机关卡」卡片，`post_delay` 1500，失败 → `CampaignStop` |
| `CampaignStagePage` | TemplateMatch `continuous_agent_720p.png`，ROI `[560,1140,160,140]`，阈值 0.8 | — | 点完卡片后确认进页；`next` 运行时改成模式入口，失败 → `CampaignRecover`，`timeout` 5 s |
| `CampaignEnterStagePhantom` | Click | (175,1075) | 幻灵模式进关 → `OpenRecommended` |
| `CampaignEnterStageNormal` | Click | (540,1075) | 普通模式进关 → `OpenRecommended` |
| `CampaignVictoryContinue` | Click | (483,1209) | 结算页进下一关 → `OpenRecommended`，`pre_delay` 2000 等结算动画 |

- 起手双现场：`AutoCampaign.next = [CampaignStageProbe, CampaignOpenPlayMenu]`。在关卡页时 probe 立刻命中；在主界面时 probe 空转 3 s 后自动落到「玩法目录」分支。
- 删掉的节点与模板：`CampaignTownEntry*`、`CampaignNormalEntry*`、`CampaignPhantomEntry*`、`VictoryChallenge*` 及其 `_1080` 变体；模板 `town_stage_entry_*`、`normal_challenge_*`、`phantom_challenge_*`、`victory_challenge_*`。
- 新增模板：`continuous_agent_720p.png`（102×86，裁自 1:1 客户区 (590,1162)–(692,1248)，摩托车图标 + 「连续代理」）；`play_menu_1080p.png`（88×38，裁自 (874,1042)–(962,1080) 的「玩法目录」文字）；`afk_stage_card_1080p.png`（160×40，裁自 (704,554)–(864,594) 的「挂机关卡」文字）；`play_menu_720p.png`（98×58，裁自竖屏 1:1 客户区 (268,1216)–(366,1274)，图标下半 + 「玩法目录」文字）；`afk_stage_card_720p.png`（148×50，裁自竖屏 (58,656)–(206,706) 的「挂机关卡」文字）。
- 两张 720 模板均为**真机实测**：`play_menu_720p` 在主界面命中 1.0 @ (268,1216)、菜单页 0.89；`afk_stage_card_720p` 在玩法菜单命中 1.0 @ (58,656)、主界面仅 0.06，区分度足够。裁图都避开了会消失的橙色「新」角标，只取图标+文字。
- `target_offset` 是 `array<int,4>`（`[x,y,w,h]` 偏移量，四个值分别加到识别框上），不是 `[dx,dy]` 二元组；写在**节点顶层会被忽略**，必须放进 `action.param`。
- agent 侧对应改动：`_entry_node()` 指向 `CampaignEnterStagePhantom`/`CampaignEnterStageNormal`；`_set_stage_entry()` 同时改写 `CampaignStagePage.next` 与 `CampaignStageProbe.next`；`CampaignInit` 起手 `override_next(AutoCampaign, [CampaignStageProbe, CampaignOpenPlayMenu])`；`CampaignResetFormation` → `CampaignVictoryContinue`；`CampaignNextFormation`（换模式/重试）与 `CampaignRecover` 点返回后直接回 `CampaignStagePage`。
- 结算等待 = `HandleVictory.post_delay` + `CampaignVictoryContinue.pre_delay`。2026-12-07 调整：`post_delay` 1000 → 0、`WaitBattleEnd.rate_limit` 3000 → 500（结算页出现后 ≤0.5 s 内被识别到），`pre_delay` 保持 2000 不动 —— 现在从结算页出现到点下去约 2~2.5 s。若真机结算动画更慢，只改 `pre_delay`。
- **1080 实测**（1920×1080 客户区，2026-12-06 真机验证）：幻灵挑战 (685,912)、挑战 (1221,912)、结算页挑战 (1195,1023)；`CampaignStagePage_1080` 的 ROI `[1340,950,240,130]`，模板 `continuous_agent_1080p.png`（88×76）。玩法目录/挂机关卡的 1080 命中中心分别为 (918,1061)、(784,574)。
- 横屏 UI 的像素尺寸约是竖屏的 **0.844 倍**（1080/1280，UI 按屏幕高度缩放），所以 1080 模板都比 720 小一号，不能复用 720 图。


## 十三、2026-12-07 「点歪」兜底：把选关页加进 next 候选

现象（用户）：胜利后点结算页「挑战」进下一关、或战败后点「再次挑战」，有小概率点歪，
画面回到「赛季挂机关卡」选关页；此时 `OpenRecommended` 认不到准备页的「通关阵容」，
超时后走 `on_error → CampaignRecover`（点返回），从选关页再退一步往往还是错的，
两三次恢复额度耗尽，任务失败。

用户最初的建议是「`OpenRecommended.on_error` 指向 `CampaignEnterStagePhantom`」。方向对，但钩子不对：

- **`on_error` 在这条路上根本不会触发。** 候选节点识别不中时，框架只会在父节点上反复轮询
  `next` 列表，**不会执行候选自己的 `on_error`**——第七节 `CampaignTownEntry` 的教训就是这个
  （`docs` 里已经记过一次：从关卡页起手时 `CampaignTownEntry` 认不中，它的 `on_error` 一次都没跑）。
  胜利/战败链路里 `OpenRecommended` 是 `CampaignVictoryContinue` / `BattleRetry` 的 `next` 候选，
  点歪时它从没被选中，`on_error` 是死代码。
- **直接指 `CampaignEnterStagePhantom` 会串模式**：普通模式也会去点幻灵入口。
- 即便它生效，也要先干等父节点 `timeout`（`CampaignVictoryContinue` 没写，默认 20 s）才轮到兜底。

### 13.1 改法：把「已经回到选关页」当作一个候选画面

`next` 是每轮按顺序识别的，多一个候选在正常路径上零成本（准备页第一候选就命中），
点歪时选关页锚点一轮（约 200 ms）就能命中：

| 节点 | `next` 之前 | `next` 现在 |
|---|---|---|
| `CampaignVictoryContinue` / `_1080` | `[OpenRecommended(_1080)]` | `[OpenRecommended(_1080), CampaignStageFallback(_1080)]` |
| `BattleRetry` / `_1080` 及其 `Retry1` / `Retry2` | `[OpenRecommended(_1080)]` | 同上 |

新增两个节点（720/1080 各一，结构对齐）：

| 节点 | 识别 | 动作 | 时序 |
|---|---|---|---|
| `CampaignStageFallback` | `TemplateMatch` `continuous_agent_720p.png`，ROI `[560,1140,160,140]`，阈值 0.8 | `DoNothing` | `post_delay` 800、`timeout` 5000 |
| `CampaignStageFallback_1080` | `TemplateMatch` `continuous_agent_1080p.png`，ROI `[1340,950,240,130]`，阈值 0.8 | `DoNothing` | `post_delay` 800、`timeout` 5000 |

`next` 由 `_set_stage_entry()` 在运行期改成**当前模式**的入口（`CampaignEnterStagePhantom` /
`CampaignEnterStageNormal`），所以普通模式不会串到幻灵；`on_error` → `CampaignRecover`。
十二节里「`_set_stage_entry()` 同时改写 `CampaignStagePage.next` 与 `CampaignStageProbe.next`」
现在要加上第三个 `CampaignStageFallback.next`——漏改就会串模式。

**为什么新开节点、不复用 `CampaignStagePage`**：正常流程里 `CampaignStagePage` 是点完「挂机关卡」后
立刻确认进页，转场已由 `CampaignOpenAfkStage.post_delay`(1500) 等过；兜底这条路上选关页是刚弹回来的，
需要单独一个 `post_delay` 等它稳定（800 ms 是起点，真机若更慢只改这一个节点，不影响每次正常进关）。

### 13.2 落点与失败面

兜底命中后链路是 `CampaignStageFallback → 当前模式入口 → OpenRecommended`，即回到正常进关链路，
阵容索引、模式都不变（胜利时 `CampaignResetFormation` 已把索引重置为 1；战败时索引是刚算出的下一个）。

- 入口那一下也点空 → `CampaignEnterStage*.on_error → CampaignRecover` 才是真失败兜底；
- 选关页锚点也认不出（比如还停在结算页）→ `VictoryContinue` 的 `next` 全部落空，仍走原来的
  `on_error → CampaignRecover`，行为不变。

故意**没有**把兜底挂到 `CampaignEnterStagePhantom/Normal.next`：入口是盲点，点空时若把选关页
再当候选会形成 `入口 → 兜底 → 入口` 的无界循环（没有计数器拦），恢复链反而收敛不了。

### 13.3 验证

- `python tools/check_pipeline.py`：通过（60 节点）；
- `python tools/compare_families.py`：结构对齐 OK（28 对；`NOTE` 仍是既有的 1080 时序差异）；
- `python -m unittest discover -s tests -v`：17 个用例全过。

真机验证：跑到结算页时观察日志里是否出现 `CampaignStageFallback` 命中后重新进关；若转场更慢，
只调 `CampaignStageFallback.post_delay`。

## 十四、2026-12-07 复查：重试链在「按钮消失」时并不会回退到锚点

> 本节更正第九节与 10.4 的结论。当时写的「重试节点认不到按钮 → 落到锚点」只在**重试节点被命中执行过**时成立；真实行为是：重试节点一旦认不到，整个任务立刻失败。

### 14.1 源码依据

MaaFramework v5.16.1 `source/MaaFramework/Task/PipelineTask.cpp`：

- `run_next()` 每轮对整份候选列表做 `recognize_list`；无命中就用 `pretask.reco_timeout` 判超时（日志 `Task timeout [pretask.name=...]`），超时后 `next` 置空并打印 `PipelineTask bad next`；
- `run()` 里：命中 → `error_handling = false`；节点 `completed` 走 `node.next`，动作失败走 `node.on_error`；
- 未命中且还没进错误处理 → `error_handling = true; next = node.on_error;`；
- 未命中且**已经在错误处理里** → `LogError << "error handling loop detected"; next.clear();`，任务失败。

即 `on_error` 是「错误处理阶段的候选列表」，只给**一轮**识别机会；这一轮里没有任何一项能认出来，就直接 `error handling loop detected`，不会继续往后轮询。

### 14.2 历史日志正好证明了这一点

第九节 10:55:25–10:55:28 那段（`VictoryChallengeRetry1 失败 score=0.191394` → `Task timeout [pretask.name=VictoryChallenge]` → `PipelineTask bad next` → `error handling loop detected`）与上面的状态机逐行吻合：`Retry2` 从未被触发过。

### 14.3 六条重试链的实际缺陷

修复前 `python tools/audit_retries.py` 报 14 项 FAIL。每个家族的 `on_error` 只指向下一级重试，于是：

| 步骤 | 实际情况（点击已生效、按钮消失） |
|---|---|
| P 的 `next` 轮询至超时 | 下一屏锚点还没出现（转场慢）→ P 判失败 |
| 进入错误处理，探 `Retry1` | 按钮已随点击消失，认不到 → 不再往后走 |
| 结果 | `error handling loop detected`，整个任务失败 |

也就是说，「两次重试」只有在**按钮还在**（点击真的没生效）时才能跑完；「点成功但转场慢」这种情况 Retry2 根本吃不到。

### 14.4 修法：把锚点放进每个 `on_error`

对每个家族（720 与 `_1080` 成对）：

| 节点 | `on_error`（修复后） |
|---|---|
| `P` | `[P的Retry1, ...P.next]` |
| `P的Retry1` | `[P的Retry2, ...P.next]` |
| `P的Retry2` | `[...P.next]` |

修复后的取值：

- `BattleRetry` → `[BattleRetryRetry1, OpenRecommended, CampaignStageFallback]`；`BattleRetryRetry1` → `[BattleRetryRetry2, …]`；`BattleRetryRetry2` → `[OpenRecommended, CampaignStageFallback]`（`_1080` 同构）；
- `OpenRecommended` → `[OpenRecommendedRetry1, RecommendedPanel]`；`OpenRecommendedRetry2` → `[RecommendedPanel]`（`_1080` 同构）；
- `UseFormation` → `[UseFormationRetry1, StartBattle]`；`UseFormationRetry2` → `[StartBattle]`（`_1080` 同构）。

### 14.5 现在的行为

| 现场 | 结果 |
|---|---|
| 点击成功、下一屏按时出现 | 第一轮轮询就命中锚点，不重试 |
| 点击成功、转场超过节点 `timeout` | P 超时 → 错误处理里锚点命中 → 继续，不判失败 |
| 点击没生效、按钮还在 | P 超时 → Retry1 命中补点 → … → Retry2 |
| 三次都点空 | `Retry2.on_error` 里的锚点也认不出 → 失败，交给任务外层 |

代价：每个家族多给锚点一个 `timeout`（现为 5 s）的等待窗口。`CampaignVictoryContinue` 这类 DirectHit 节点没有超时，仍由 `CampaignStageFallback` 兜底（第十三节）。

### 14.6 审计脚本

```bash
python tools/audit_retries.py
```

逐家族检查：重试识别与父节点一致、重试 `next` 与父节点一致、`Retry1 → Retry2` 接线、`Retry2.on_error` 非空、父节点与两级重试的 `on_error` 都包含 `next` 的全部锚点。输出每个家族的 OK/FAIL 以及非重试节点的 `on_error` 目标，退出码 1 表示存在「按钮一消失就判死」的重试链。

## 十五、2026-12-07 720 主界面起步：`挂机关卡` 的 ROI 是按旧窗口截图的坐标量的

现象：720 分辨率从主界面开始任务时，「玩法目录」能识别、也执行了点击，但紧接着的 `CampaignOpenAfkStage` 每秒扫一次、20 s 全是 `all_results_=[]`，随后 `Node.NextList.Failed [list=[CampaignOpenAfkStage]]` → `CampaignStop` → `[CampaignAbort] 全部重试失败`。

### 15.1 实测位置

用户提供了一张 721×1319 的窗口截图（客户区正好 720×1280，客户区原点 (1,36)），直接拿模板做归一化互相关：

| 模板 | 图内位置 | 客户区位置 | 分数 |
|---|---|---|---|
| `play_menu_720p.png` | (269,1252) | (268,1216) | — |
| `afk_stage_card_720p.png` | (59,464) | **[58,428,148,50]** | 0.9902 |

`play_menu` 算出来的 (268,1216) 与日志里的识别框 `[268,1216,98,58]` 完全一致，说明「图内坐标 − (1,36) = 客户区坐标」这个换算是对的。

而节点里写的是 `roi [30,630,220,100]`——比真实位置低了约 200 px，所以永远扫不到。`[13,-47]` 的点击偏移没有问题（点在按钮上沿，是有意为之），别再改。

### 15.2 为什么一直没暴露

那个 ROI 是按 12-06 的 `.tmp_screen/23_play_menu.png` 量的，但那张是 **600×1080 的窗口截图**：客户区不是 9:16，归一化到 720×1280 后 UI 布局和真·720 客户区并不一致（那张图里标题换算到客户区是 y≈660）。12-06 的日志里 720 的 `CampaignOpenPlayMenu` / `CampaignOpenAfkStage` 出现次数是 **0**，只有 `_1080` 命中过，所以这个偏差从没在现场暴露。

教训：模板和 ROI 必须量自**客户区本身就是 720×1280（或 1920×1080）** 的截图；含标题栏/边框、宽高比不同的窗口截图不能用同一个比例换算。

### 15.3 修法

```jsonc
"CampaignOpenAfkStage": {
    "recognition": {"type": "TemplateMatch", "param": {"roi": [20, 340, 240, 220], "template": ["afk_stage_card_720p.png"], "threshold": 0.8}},
    "action": {"type": "Click", "param": {"target_offset": [-7, -106, 0, 0]}},
    "post_delay": 1500,
    "next": ["CampaignStagePage"],
    "on_error": ["CampaignStop"]
}
```

- `roi` 改成覆盖整张卡片：标题实测在 `[58,428,148,50]`，新 ROI 的上下左右各留了 80 px 上下的余量；
- 点击偏移保持 `[-7,-106]`：命中框加上偏移后落在卡片画面（约 `(125,347)`），和 1080 的 `[0,-55]` 是同一思路。

### 15.4 验证

```bash
python tools/check_pipeline.py
python tools/compare_families.py
python tools/audit_retries.py
python -m unittest discover -s tests
```

真机：720、人在主界面，任务开始后应在 2~3 s 内打开玩法目录并点进挂机关卡。若还卡，看 `LocalBridge/logs/maafw.log` 里 `CampaignOpenAfkStage` 的 `all_results_`：

- 空 → ROI 或布局又变了，重新截一张客户区 720×1280 的图重量；
- 有低分候选（0.3~0.6）→ 卡片就在附近，按 `all_results_` 里的 `box` 微调 ROI。

## 十六、控制方式：发布包里预置 AnchoredTouch（2026-12-07）

这一节的结论是「不动 MFA，把整数注入固化进发布包」。

### 16.1 为什么 interface.json 改不动

- MFA 里 `interface.json` 的 `win32.mouse` 只是缺省值，真正影响 `MaaProcessor` 的是 `config/instances/default.json` 里的 `Win32ControlMouseType`；
- 启动时 `TaskQueueViewModel.HandleControllerSettings → HandleInputSettings` 确实会把 interface 的值写进实例，但它走的是 `Enum.TryParse<Win32InputMethod>`，**认不出 `AnchoredTouch` 就返回 null 并静默跳过**；
- 随包的 `libs/MaaFramework.Binding.dll` 是 5.10.0.0，`Win32InputMethod` 里还没有 `AnchoredTouch`（MaaFramework 5.16 才加，C# 绑定仓库 `MaaXYZ/MaaFramework.Binding.CSharp` 至今没有跟进）；
- 整数分支只认 1/2/4/8/16/32/64/128/256，也没有 1024。

所以现状是：用户更新后仍然沿用旧的 `SendMessageWithWindowPos`，不报错也不提示。

### 16.2 固化做法

`tools/install.py::install_default_instance()` 在打包时写一份 `install/config/instances/default.json`：

```json
{
    "CurrentController": 1,
    "CurrentControllerName": "桌面端-后台",
    "DesktopWindowClassName": "UnityWndClass",
    "DesktopWindowName": "剑与远征：启程",
    "Win32ControlMouseType": 1024,
    "Win32ControlKeyboardType": 4,
    "Win32ControlScreenCapType": "PrintWindow",
    "InstanceName": "配置 1"
}
```

- 控制器名、窗口类名/标题都从 `assets/interface.json` 现取，改名不会脱节；
- `1024` 是 `MaaWin32InputMethod.AnchoredTouch`，`4` 是 `PostMessage`；MFA 的 `UniversalEnumConverter` 对整数走 `Enum.ToObject`，不做成员校验，能原样传到原生层；
- 文件已存在时保留原文件（本地重复打包不会覆盖真实配置）。

### 16.3 覆盖范围（重要）

- **下载完整发布包**、解压覆盖到旧目录的用户：`config/instances/default.json` 会被替换，第一次启动就是 AnchoredTouch；
- **从 MFA 内部更新**（只替换 `resource/`）的用户：`config/` 不会被碰，仍是旧控制方式，需要手动跑一次 `python tools/set_win32_input.py <整合包目录>`（改完重启 MFA）。

两条路都不需要改 MFA 本身，也不需要升级 MaaFramework.Binding。

### 16.4 验证

- 启动后看 `config/instances/default.json`，`Win32ControlMouseType` 应为 `1024`；
- 或看框架日志里的 `鼠标输入：AnchoredTouch`；
- 若要确认随包 MFA 是否已经支持（将来升级后）：`grep -c AnchoredTouch <MFA目录>/libs/MaaFramework.Binding.dll`。

## 十七、2026-12-07 alpha.10 事故：MaaFramework 被 latest 拉到 6.0.0

**现象**：更新到 `v2.0.0-alpha.10` 后点启动，控制器初始化失败：

```
初始化控制器失败：message=连接窗口时发生错误！, reason=Value cannot be zero.（Parameter 'info.Handle')
```

同一份日志里 agent 侧还有：

```
Protocol version mismatch client: [req.version=v6.0.0] [req.protocol=9] server: ["v5.16.1"=v5.16.1] [kProtocolVersion=8]
```

**原因链**：`install.yml` 里 `MAAFW_VERSION: ""` 表示下载 latest，而 MaaFramework 在 12-06 发了 **6.0.0**（protocol 升到 9、Win32 控制器接口变化）。可是：

- MFAAvalonia 2.16.6 内置的 `MaaFramework.Binding` 是 **5.10.0**（只认 5.x 的 Win32 接口）；
- `agent/requirements.txt` 与 `MAAFW_PY_REQ` 把 maafw 锁在 **5.16.1**（protocol 8）。

于是 agent 永远起不来，控制器也因为 binding 与原生层不匹配而拿不到窗口句柄。

**修法**：把 `MAAFW_VERSION` 钉到 `v5.16.1`，与 binding 5.10、maafw 5.16.1 同代，重发 alpha.11。上游再发 6.x 也不能直接升——除非同时升级 MFA（或自己换 binding）与 agent 侧 maafw。

**同时发现的时序问题（与 FW 版本无关）**：MFA 启动后马上点「启动」时，`刷新设备` 还没跑完：

```
15:30:38.786 >>> 任务 刷新设备开始（异步）。
15:30:39.235 窗口名称：            ← 空
15:30:39.235 窗口句柄：0
15:30:39.410 当前连接目标变更：device=剑与远征：启程（0x2098A)
```

即「窗口枚举完成 → 选中设备 → 写入句柄」比点启动晚约 0.4 s，这时控制器配置里的句柄还是 0。用户侧等候窗口列表出现再点启动即可，从资源包这一侧无法规避。

本版同时删除了「桌面端-前台」控制器（已确认不再使用），`interface.json` 只保留「桌面端-后台」。
## 十八、2026-12-07 启动即失败：MFA 的窗口枚举还没出结果就点「开始」

用户反馈「打开 MFA 瞬间就报连接失败，手动点一下重新连接才行」。日志（`log_20261207_155400.zip`）里的时间线是：

```
15:53:28.900  启动 MFA
15:53:35.928  刷新设备开始（异步）            ← AutoDetectDevice 开始枚举窗口
15:53:36.152  正在连接至窗口......
15:53:36.166  启动任务开始
15:53:36.396  窗口名称：（空） / 窗口句柄：0
15:53:36.399  初始化控制器失败：Value cannot be zero.（Parameter 'info.Handle')
15:53:36.636  当前连接目标变更：device=剑与远征：启程（0x2098A）  ← 枚举这时才结束
```

根因是**竞态**，不是配置错：

- MFA 启动后要枚举一次桌面窗口（约 0.4–0.7 s），期间 `CurrentDevice` 还是空的；
- `StartTask` 里 `skipDeviceCheck` 包含 `AutoDetectOnConnectionFailed`（默认 **true**），所以「还没选设备」也能开始；
- `MaaWin32Controller` 需要窗口句柄，拿到 0 就抛 `ArgumentException: Value cannot be zero. (Parameter 'info.Handle')`。

「重新连接」按钮之所以有效，是因为它先跑 `RefreshConnectionTargetIfNeededAsync()`——发现当前窗口无效就重新枚举——再连。

修法：发布包预置 `"AutoDetectOnConnectionFailed": false`（`tools/install.py::install_default_instance()`）。这样枚举未完成时点开始会被明确拒绝（「未选择连接目标」），不会产生一次失败任务；枚举完成后 MFA 会按预置的 `DesktopWindowClassName` / `DesktopWindowName` 自动选中窗口（日志 15:53:36.636 的 `ChangeDevice`），此时再点开始即可。

上游建议（可提 PR）：`StartTask` 在 `Processor.Start()` 前也调用一次 `RefreshConnectionTargetIfNeededAsync()`，与 `Reconnect` 对齐，就能彻底消掉这个窗口期。

## 二十、后台保活：非前台时给游戏补 WM_ACTIVATE（2026-12-07）

### 20.1 问题

`AnchoredTouch` 只做合成触控注入（`CreateSyntheticPointerDevice` + `InjectSyntheticPointerInput`），按设计**不激活目标窗口**。实测 PC 客户端掉到后台后，部分点击会「发出去但没反应」：日志里 `touch_down` / `touch_up` 齐全、`hwnd_=true`，on_error 截图也显示按钮完全没被按过（例如 `OpenRecommended` 连点 4 次、20 s 后面板仍未打开）。而背景截图走 `PrintWindow`，窗口不在前台照样能截到画面，所以日志层面看不出异常。

### 20.2 方案

`agent/foreground_guard.py`：常驻 daemon 线程，每 200 ms 查一次 `GetForegroundWindow()`：

- 游戏已是前台 → 什么都不发（本来就能点）；
- 不是前台 → `PostMessageW(hwnd, WM_ACTIVATE, WA_ACTIVE, 0)` + `PostMessageW(hwnd, WM_ACTIVATEAPP, TRUE, tid)`，让 Unity 自己认为被激活；
- 不调用 `SetForegroundWindow`，不抢焦点、不移动窗口，符合「后台可用、窗口不乱飞」的目标。

其它细节：

- 补发有节流：同一轮里至少间隔 1 s，避免游戏不吃这条消息时每秒灌 5 条；
- 窗口最小化或不可见时跳过（此时补激活没有意义）；
- `hwnd` 失效（游戏重启）会自动重新枚举（类名 `UnityWndClass` + 标题含「剑与远征」）；
- 生命周期：`CampaignInit` 启动（顺手把任务开始的真实激活结果作为初始 hwnd），`CampaignAbort` 停止；
- 手动在 MFA 里停止任务不会经过 `CampaignAbort`，线程会留到 agent 进程结束；要立刻停可关掉 MFA 或设开关。

### 20.3 开关

- `AutoCampaign` 的 `attach` 里加 `keep_foreground: "false"`（pipeline_override 参数，不必改 UI）；
- 或环境变量 `MAFK2A_KEEP_FOREGROUND=0`；
- 默认开启。关闭后行为回到「只在 `CampaignInit` 里激活一次」。

### 20.4 验证方法

启动日志里应出现：

```
[ForegroundGuard] 已启动（间隔 200 ms）
[ForegroundGuard] 已绑定游戏窗口 hwnd=...
[ForegroundGuard] 已补发激活消息 N 次（前台句柄=...）
```

若补发之后点击恢复正常，说明 Unity 的输入门控确实看这两个消息；若补发无效，需退回真激活（`SetForegroundWindow`）或前台输入模式（`mouse: Seize`）。注意这条线程会让游戏在后台持续认为自己是激活状态、继续渲染，属预期代价。

## 二十一、战斗按钮连点：不要靠「重试链」补点

`StartBattle` 的下一步是 `WaitBattleEnd`（没有可识别目标），重试链在这里**永远不会触发**——点空一次就直接进入长达 300 s 的战斗等待。2026-12-07 起改为三次定时点击：

```
StartBattle(识别 battle_button) --click--> StartBattleTap2(DirectHit, pre 2000) --> StartBattleTap3(pre 2000) --> WaitBattleEnd
```

- 后两次用 `DirectHit`（不做识别）：点完第一次按钮就消失，再识别必然超时。
- 间隔 2 s：第一次点空时第二次几乎必然落在按钮上；若第一次已经进战斗，后续点击落在战斗画面上，游戏会忽略。
- 代价：极快结束的战斗（< 4 s）里，第三次点击可能落在结算页的「挑战」上。正常战斗 10 s 以上，接受该风险。
- 分辨率：`StartBattleTap2(_1080)` 的 `target` 分别为 `[609,1195]` / `[1280,992]`（按钮框中心）。
- 坑：`DirectHit` 命中框恒为 `[0,0,0,0]`，点击必须给 `action.param.target`；写在节点顶层的 `target` 会被忽略，日志表现为 `Actuator::click failed to get target rect [name=StartBattleTap2]` → `node not completed` → 直接掉进 `on_error`（2026-12-07 实战踩到）。

## 二十二、HandleDefeat 没有 on_error：一次点空就整任务失败

2026-12-07 实战：幻灵 10 套阵容全败后，`CampaignNextFormation` 判定 `SWITCH_MODE`，点一次 `BACK`（65,1211）并 `override_next(CampaignStagePage)`；这一下点空（日志显示 `DefeatIndicator` 命中后 224 ms 就点了，战败页动画还没结束），`CampaignStagePage` 20 s 认不到，接着走 `on_error`——而 `HandleDefeat` **根本没有 `on_error`**，框架记 `invalid node id, handle error` 后 `next` 为空，直接 `Tasker.Task.Failed`，恢复链路一次都没跑。

修法：

- `HandleDefeat` / `HandleDefeat_1080` 加 `pre_delay: 1200`（等战败页动画稳定再点 `BACK`）；
- 两者补 `on_error: ["CampaignRecover"]`（万一还点空，恢复链路会再点一次 `BACK` 并回到选关页）；
- `TryFormation` / `TryFormation_1080` 同类缺口一并补上。

排查口诀：`Tasker.Task.Failed` 紧跟在 `invalid node id, handle error` 后面 ⇒ 看该节点的 `on_error` 是不是空的（不是"恢复失败"，是"没有恢复"）。

## 二十三、遮挡采样：把「被谁压住了」写进日志

2026-12-07 实战：第三方机器上 `AnchoredTouch` 反复报
`the target window is still occluded after being raised [screen.x=1884] [screen.y=1158]`。
框架的 `is_occluded()` 只比较句柄（`WindowFromPoint` → `GetAncestor(GA_ROOT)` → 和目标比），
**不打印命中的是哪个窗口**，于是只能靠猜。把采样放进 agent 的 `ForegroundGuard`，让它随任务一起跑：

- 游戏非前台时，每 2 s 按客户区比例取 5 个点（正中、左下、中下、右下、编队区上方），
  `WindowFromPoint` 命中的不是游戏窗口就记一条（类名/标题/pid/exe/`TOPMOST`/`LAYERED`/`TRANSPARENT`/rect）；
- 同一 hwnd 的遮挡者 30 s 内只播报一次；遮挡出现与消失各打一条汇总，避免刷屏；
- 判定口径与框架一致：`hit == hwnd`、`GetAncestor(hit, GA_ROOT) == hwnd`、`IsChild(hwnd, hit)` 都算没被挡；
- 采样线程调 `SetThreadDpiAwarenessContext(PER_MONITOR_AWARE_V2)`，否则 `WindowFromPoint`
  的坐标会被 DPI 虚拟化缩放，和日志里的 `[screen.x]` 对不上；
- 开关：`attach.occlusion_sampling=false` 或环境变量 `MAFK2A_OCCLUSION_SAMPLING=0`。
  只写日志，不改窗口状态——**置顶是另一套设计，不在采样里做**。

日志形如：

```
[ForegroundGuard] 遮挡采样：开启
[ForegroundGuard] 检测到游戏窗口被遮挡（5/5 个采样点）：Endfield.exe(UnityWndClass)
[ForegroundGuard] 遮挡者：点(902,574) 命中 class=UnityWndClass title="Endfield" pid=17320 exe=Endfield.exe 样式=normal rect=(0,0)-(2048,1152)
[ForegroundGuard] 遮挡已消失
```

判读：

| 现场 | 结论 |
|---|---|
| 遮挡者带 `TOPMOST`、游戏不带 | 别的置顶窗口压住了，`AnchoredTouch` 的临时提升打不过它 |
| 遮挡者 pid 属于游戏进程 | 游戏自己的顶层弹窗，提升主窗口无效 |
| rect 覆盖采样点、但游戏客户区原点与日志推算不一致 | 窗口移动/缩放导致坐标换算漂移，不是"遮挡" |

局限：采样间隔 2 s，短于这个窗口的瞬时遮挡会漏；只在游戏非前台时采样；它只取证，不修任何东西。

## 二十四、2026-12-25 界面更新：通关阵容弹窗「一键采用」位置下移

- 现场：游戏更新后，通关阵容弹窗（幻灵先锋关卡）底部新增「站位 / 装备」双页签，绿色「一键采用」按钮整体下移并变宽。旧 `recommended_apply_720p.png`（280×102）包含旧按钮的右侧边缘，整体对比新界面仍能打到 0.954，但最佳落点在 (252,1047)–(532,1149)，而旧 ROI `[200,960,380,180]` 底边只到 y=1140——模板放不进 ROI，ROI 内最高分仅 0.536，识别超时，表现为「roi 偏了」。
- 修复（720）：
  - `recommended_apply_720p.png` 按新界面重裁：基准 720×1280 画布 (336,1084)–(520,1146)，184×62，含完整「一键采用」白字与字下菱形点，四周留绿色边距、避开圆角与「站位/装备」页签；新 ROI `[250,1040,370,160]`（x 250..620，y 1040..1200）。新模板在 ROI 内命中 1.0 @ (336,1084)，匹配框中心 (428,1115) 落在绿色按钮 x 211..642、y 1066..1162 内。
  - 同步更新 4 个 720 节点：`RecommendedPanel`、`UseFormation`、`UseFormationRetry1`、`UseFormationRetry2`。
- 修复（1080）：模板 `recommended_apply_1080p.png`（158×52，纯白字裁图）仍可复用——新旧 720 白字尺寸 145×32 vs 147×35，字号未变；但按钮按 0.844 比例换算下移约 41 px，旧 ROI `[820,830,420,120]`（底边 y=950）会切掉文字。`RecommendedPanel_1080`、`UseFormation_1080`、`UseFormation_1080Retry1`、`UseFormation_1080Retry2` 的 ROI 统一改为 `[780,840,520,240]`。**1080 新位置按 720 比例推算，未拿到新版横屏截图实测**。
- 校验：`tools/check_pipeline.py` 64 节点通过；`tools/compare_families.py` 结构对齐 OK；`unittest discover -s tests` 27 tests OK。新模板来自用户提供的 715×1275 截图缩放到 720×1280（当前客户端为 720×1280），对原始截图匹配分 0.9788。
