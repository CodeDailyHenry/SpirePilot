# SpirePilot 开发交接

用中文与用户沟通。SpirePilot 是 Windows 上的《杀戮尖塔》一代中文决策助手，默认以**只读高亮提示**运行，所有计算和回放留在本机。从桌面 v0.7.0 / Mod v0.3.2 起，经用户本机显式触发后支持受限的执行能力：`F9` 单步执行（先支持战斗出牌、选敌、明确结束回合，后续扩展药水与流程）、`F7` / `-Dspirepilot.dryRun=true` 演练模式（仅记录拟执行动作不触发游戏操作），示例与历史回放**永远没有执行权**。始终只读玩家可见信息，绝不读取隐藏随机结果、抽牌顺序或未揭晓房间内容，绝不把启发式评分解释为胜率。

## 接手与同步

1. 先看 `git status -sb`、[README](README.md)、[构筑需求与验收标准](docs/deckbuilding.md)和[实机记录](docs/playtest.md)。这是独立 Git 仓库，只操作本仓库，保留用户已有改动。
2. [GitHub 项目](https://github.com/CodeDailyHenry/SpirePilot)的 `origin` 为 `git@github.com:CodeDailyHenry/SpirePilot.git`，主分支为 `main`。同步时用 `git remote -v` 和 `git branch -vv` 核对目标，执行 `git fetch origin` 后再判断本地与远端差异。仅落后时可快进更新，分叉时先核对双方提交，避免覆盖他人工作。
3. 推送前检查 `git diff --cached`，只提交本次任务相关文件。游戏和 Mod 依赖 JAR、构建产物、私人回放数据库均留在本机。复现问题用脱敏的 [JSON 样例](examples/)。

## 进度（2026-12-27）

[桌面助手 v0.5.0](spirepilot/__init__.py) 搭配[采集器 v0.2.3](collector/ModTheSpire.json)，两个版本号有意不同。第二阶段（桌面 v0.2.0）用户已验收鲸鱼奖励、正式选路、基础战斗、战后候选采集和再选路。房间已完成且尚未点击节点时，带「返回」按钮的地图也可能允许选路。商店、篝火、事件等实机补测项见[联调清单](docs/playtest.md)，不阻塞构筑开发。

第三阶段已开发并完成离线及打包集成验证，尚待实机验收。详见[需求 003](docs/deckbuilding.md)。原版铁甲战士的 75 个卡牌 ID 均有独立选牌和战斗规则。卡牌覆盖按 ID 计，未穷举全部组合。不要把选牌分类直接加入战斗白名单。未知战斗机制仍暂停精确推荐。抽牌、随机目标和未完成的选择只推演至待结算点，不能标记已穷举。

2026-12-27 实机观察暴露的问题已按[需求 004 实施计划](docs/roadmap.md)顺序完成全部三阶段实施与离线/集成验证（阶段 A `v0.4.0` → 阶段 B `v0.4.1` → 阶段 C `v0.5.0` + 采集器 `v0.2.3`），当前待退出游戏更新 Mod 至 `v0.2.3` 后进行实机验收，详见[第四轮复核清单](docs/playtest.md)。

## 下一步 · 实机复核与回归

先用 Python 3.11 虚拟环境安装 `requirements-dev.txt`。`start.cmd` 会优先启动已有打包版，验证源码修改时直接运行以下命令。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples/uppercut_v64.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples/card_reward_v69.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples/build_mix.json --lock exhaust
```

1. [v69](examples/card_reward_v69.json) 默认优先火焰屏障，锁定力量后优先双重打击。混入未知牌时保留原顺序，只比较已知可选项。鲸鱼与事件的未知可选项仍暂停排序。
2. [混合牌组](examples/build_mix.json) 默认优先飞剑回旋镖，锁定烧牌应改选燃烧契约。实机验证策略切换、删牌和锻造建议、回放比对和换局重置，参见[第三轮清单](docs/playtest.md)。不要将自动测试通过标为用户已验收。
3. [v64](examples/uppercut_v64.json) 应先上勾拳再打击，邪教徒剩 29 生命。采集器 v0.2.1 可以复现此例。v0.2.2 的新增字段是可选扩展，复查完美打击的总数、叠加自燃的代价和多段攻击修正。不要采集抽牌顺序。
4. 保留旧版回放兼容性。实时、示例、回放策略独立，历史重算不得改写已记录的建议。修改策略时同步检查桌面与命令行。

## 按问题定位

| 要核对的内容 | 代码与约定 |
|---|---|
| 采集与通信 | [Collector](collector/src/spirepilot/Collector.java)、[Choices](collector/src/spirepilot/Choices.java)、[ActionCatalog](collector/src/spirepilot/ActionCatalog.java)、[HudRenderer](collector/src/spirepilot/HudRenderer.java) 与 [ActionExecutor](collector/src/spirepilot/ActionExecutor.java) 负责游戏内采集、动作绑定、HUD 绘制与受限执行。[Publisher](collector/src/spirepilot/Publisher.java) 保留 UDP 47321 只读兼容，[BridgeClient](collector/src/spirepilot/BridgeClient.java) 通过 TCP 47322 双向通信。字段与失效条件见[协议](docs/protocol.md) |
| 构筑 | [ironclad.py](spirepilot/ironclad.py) 定义选牌效果与权重，[builds.py](spirepilot/builds.py) 的 `Plan` 按牌组与遗物计算短板、方向和保留目标。规则范围见[覆盖说明](docs/coverage.md) |
| 非战斗建议 | [planning.py](spirepilot/planning.py) 处理可用性、并列、局部比较和历史建议展示。[routes.py](spirepilot/routes.py) 比较可达路线 |
| 战斗 | [model.py](spirepilot/model.py) 校验快照，[cards.json](spirepilot/cards.json) 定义卡牌规则，[effects.py](spirepilot/effects.py) 处理单次出牌和回合末效果，[combat.py](spirepilot/combat.py) 搜索单回合出牌顺序 |
| 实时界面与回放 | [window.py](spirepilot/window.py) 管理视图和计算失效，[views.py](spirepilot/views.py) 展示结果，[sync.py](spirepilot/sync.py) 接收快照并存入 SQLite。`session + version` 用于快照去重，`state.run` 标识本次加载的玩家实例，重新读档可能变化 |

## 修改后验证

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -rs
.\.venv\Scripts\ruff.exe check spirepilot tests desktop.py
```

实机联调期间不要关闭用户的游戏或助手。Java 探针与打包版测试使用临时回环端口和测试数据库，不得将测试数据发给实时端口。说明跳过的集成测试及原因，构建和自定义 Steam 路径见 [README](README.md)。规则变化更新覆盖文档，协议变化更新字段说明。分别记录离线验证、实机观察和用户验收，阶段变化时同步本文件与 README。
