# SpirePilot

Windows 上的《杀戮尖塔》一代中文决策助手，覆盖**全部四位原版角色**（铁甲战士、静默猎手、故障机器人、观者）的**第 1 ～ 4 章（含终幕矛与盾及腐化之心）**完整流程（鲸鱼奖励、地图选路、单回合战斗、战后奖励、选牌、首领遗物、宝箱、篝火、商店与三章事件）。默认以**只读高亮提示**运行，所有计算和回放留在本机；并支持本机显式触发的游戏内流派切换（`F6`）、演练（`F7`）、游戏内 HUD 显隐（`F8`）、单步执行（`F9`）、单场战斗自动运行（`F10`）与整章自动流程（`F11`）。示例与历史回放**永远没有执行权**，始终只读玩家可见信息。

**桌面助手 v1.2.0 搭配 Mod v0.7.0。** 全四角色 **300/300 原版职业牌**（红 75 + 绿 75 + 蓝 75 + 紫 75）+ **9/9 临时衍生牌** + **39/39 全量原版无色牌**均有选牌和单回合战斗规则，已通过本机 `desktop-1.0.jar` 常量核对覆盖第 1～4 章全部 **65/65 种实战敌人**（含高塔之盾、高塔之矛、腐化之心）、**180/180 全部原版遗物**（除按只读红线暂停的符文圆顶，含 **127/127 全量商店遗物** 与 **30/30 全量首领遗物**）、**42/42 全量原版药水**（41 种主动战斗药水 + 瓶中精灵被动）、**5 种状态 / 12 种诅咒**及 **48 个原版事件**，支持涅奥的悲恸狙击精英与羽翼之靴飞行选路、游戏内 `F6` 实时切换流派（与桌面端三端双向同步）、TCP v2 双向决策服务（`--serve`）与 Mod 本地诊断日志（`%LOCALAPPDATA%\SpirePilot\mod.log`）。所有阶段均已完成离线、JAR 常量与 Windows 打包端到端验证，待游戏内整体实机验收。见[实机记录](docs/playtest.md)、[规则覆盖](docs/coverage.md)、[通信协议](docs/protocol.md)和[开发交接](AGENTS.md)。

## 试用战斗建议

双击 [start.cmd](start.cmd)，在「示例局面」选择「上勾拳 · 第 2 层 v64」。[这个局面](examples/uppercut_v64.json)有 3 点能量，邪教徒本回合强化。先用第 5 张上勾拳打 13 点并施加虚弱和易伤，再用打击打 9 点，敌人从 51 血降至 29 血。[查看窗口截图](docs/uppercut.png)

已经用 v0.2.1 采集器开局时，可以保留游戏，关闭旧助手再运行 [start.cmd](start.cmd)。上勾拳等牌能直接计算。等退出游戏和 ModTheSpire 后，再运行 [install-mod.cmd](install-mod.cmd) 更新采集器，补充完美打击计数、自燃代价和攻击修正等信息。旧回放仍可读取。

## 试用本局构筑

双击 [start.cmd](start.cmd)，打开「示例局面」，选择「构筑对比 · 力量与烧牌」。同一份[牌组和候选](examples/build_mix.json)可以试出不同取舍。

| 智能构筑 | 锁定流派 · 烧牌 |
|---|---|
| 燃烧和观察弱点已经提供力量，飞剑回旋镖每段都受益。火焰屏障与坚毅可以防守，还缺少稳定叠甲的配合。 | 选燃烧契约补过牌和主动消耗。助手仍会解释飞剑回旋镖的收益，以及它为何偏离目标。 |
| ![智能构筑推荐飞剑回旋镖](docs/build-auto.png) | ![锁定烧牌推荐燃烧契约](docs/build-lock.png) |

实时辅助在收到本局首份稳定快照后启用「本局策略」，鲸鱼开局时就能选，并根据当前角色动态显示 3 个构筑方向：
- **铁甲战士**：`strength` 力量、`exhaust` 烧牌、`block` 盾战
- **静默猎手**：`poison` 中毒、`shiv` 小刀、`discard` 弃牌
- **故障机器人**：`frost` 冰霜集中、`lightning` 雷电能力、`claw` 零费爪击
- **观者**：`stance` 姿态切换、`mantra` 神格真言、`retain` 保留预见

- **智能构筑**根据牌组及部分遗物判断方向，证据不足时优先补短板。
- **偏好流派**优先考虑指定方向。已有配合明显更好时解释转向理由，保留原偏好。
- **锁定流派**保持指定方向，仍可补必要的防守和过牌。候选不合适时可建议跳过。

切换策略会立即重算。示例和回放各有独立设置，不影响实时辅助。新局恢复智能构筑。策略保存在助手内存中，重启助手或游戏重新加载玩家实例后需重新指定。当前构筑规则应用于选牌、跳过、保留、移除、变化目标及升级，也用于商店卡牌与篝火锻造。鲸鱼奖励本身、路线和战斗仍按各自的规则比较。详见[需求 003](docs/deckbuilding.md)。

## 其他示例

在本地项目中双击 [start.cmd](start.cmd)，打开「示例局面」。已打包的版本也可以直接运行 `dist\v1.2.0\SpirePilot\SpirePilot.exe`（或 `SpirePilot.exe --serve` 无界面后台模式），请保留旁边的 `_internal` 目录。全新克隆只带源码，启动脚本会用 Python 3.11 创建虚拟环境并安装 Qt。

使用采集器 v0.2.0 或更早版本时，请先退出游戏和 ModTheSpire，再运行 [install-mod.cmd](install-mod.cmd)。v0.2.0 会漏掉带「返回」按钮的正式选路地图，v0.1.x 只能发送战斗数据。

- [鲸鱼开局](examples/neow.json) 复现进阶 7、72/80 生命和 99 金币的四选一。稳健策略首选第 2 项「最大生命值 +8」，也会说明删牌、变化和换遗物的代价。
- [地图选路](examples/map.json) 在生命偏低时推荐先去第 2 列篝火。绿色路线从下往上读，列号从左到右。图中展示接下来最多五层，文字列出完整的推荐路径。
- [v69 奖励](examples/card_reward_v69.json)在默认策略下推荐火焰屏障，锁定力量后推荐双重打击。自燃的解释包含持续掉血的代价。
- [卡牌奖励](examples/card_reward.json)、[篝火](examples/campfire.json)、[商店](examples/shop.json)和[大鱼事件](examples/event.json)会根据当前牌组、生命、金币或可选条件给出比较。
- **力量翻倍**。敌人起始生命 80。先出活动肌肉，再出突破极限+ 和重刃+，面板伤害 84。交换前两张牌后伤害降到 74。示例为手工构造的数值测试。
- **双目标防守**。打击击杀 2 号绿虱子，再防御挡住 1 号的 5 点攻击。直接结束回合将受到 12 点伤害。

点击「置顶」可让助手留在游戏上方，右下角滑杆调节透明度。鼠标停在角色名上可查看遗物 ID 和计数。手牌编号对应当前快照中的顺序，出一张后请以更新后的窗口为准。

| 鲸鱼选择 | 地图选路 |
|---|---|
| ![鲸鱼示例](docs/neow.png) | ![地图示例](docs/map.png) |

[查看单回合推荐窗口](docs/preview.png)

## 连接 Steam 游戏

1. 退出游戏。需要已订阅的 ModTheSpire 和 BaseMod。脚本默认使用 `D:\steam\steamapps`。
2. 双击 [install-mod.cmd](install-mod.cmd)。脚本会检查本地构建版本和源码时间，必要时使用 JDK 8 编译，然后安装到 `common\SlayTheSpire\mods\SpirePilot.jar`。升级时检查旧文件的 Mod 标识和类名，替换时把旧版保存在游戏目录的 `SpirePilot-backups` 下。相同文件无需重复安装。无法识别、版本更高或路径为链接时停止更新。
3. 从 Steam 选择带 Mod 启动，勾选 BaseMod 和 SpirePilot。首次验证建议只开这两个 Mod。无需 CommunicationMod。
4. 启动助手，切换到「实时辅助」。使用铁甲战士开局，推进鲸鱼对话至奖励选项出现。继续已有存档时，助手从下一个可识别的决策点接入。助手没有向游戏发送操作的接口。
5. 卸载时在 ModTheSpire 取消勾选 SpirePilot，或关闭游戏后移走游戏目录中的 `mods\SpirePilot.jar`。不需要修改游戏 JAR、存档或其他 Mod。

如果一直显示等待连接，检查是否使用带 Mod 的启动方式、是否有多个助手占用了本机 UDP 47321 端口。若一直显示结算中，记录当时场景、回合和游戏版本，检查 ModTheSpire 控制台中的 `[SpirePilot]` 提示。

## 结果如何解读

非战斗场景使用启发式规则。建议随可见候选、资源和场景变化，随机结果揭晓后重新评估。选牌与战斗分别维护规则。战后奖励、商店及升级、移除、变化弹窗遇到未知项时，保持原顺序并注明仅比较已知选项。没有可比较项时不指定首选。鲸鱼或事件存在未知可选项时暂停排序。

战斗中，出牌时立即撤下旧建议，灰显上次局面。结算超过 450 毫秒才在顶部显示「结算中」。

优先比较本回合能否结束战斗和能否存活，再结合燃烧之血/黑血回血缓冲与当前血线权衡掉血、击杀、伤害、回复、最大生命上限、能力准备及过牌探索价值。每种首步最多保留一个后续，最多展示三个方案。可随时结束回合，敌人全灭后停止出牌。

净掉血计入自损、回血、格挡、持续伤害和可见敌方攻击，不含战后回血。致命伤害可超过当前生命。抽牌、随机目标、发掘等需要新信息时，窗口标记「结算后重算」，不会猜测新牌或后续战损。单回合搜索最多 20,000 个节点或约 300 毫秒，先达到的限制生效。「已穷举」只适用于当前规则内且无待结算分支的局面。受限时显示「当前最佳」或「按已知效果比较」。本版本不计算胜率。

战斗中出现未知手牌、遗物、状态、敌人、隐藏意图或必要字段缺失时，助手暂停推荐并说明原因。详见[规则覆盖与验证](docs/coverage.md)及[通信协议](docs/protocol.md)。

## 回放和命令行

稳定局面自动写入 `%LOCALAPPDATA%\SpirePilot\history.sqlite3`，示例不会写入。历史回放下拉框列出最近 200 条记录。非战斗场景同时显示当时保存的策略与首选，以及用当前策略重新计算的建议。旧记录缺少策略时如实标注。数据库保留收到的稳定快照及已完成的实时建议，不推断玩家究竟点了哪张牌。处于示例或回放页时，仍会记录真实采集器发来的稳定快照。可用 `--db` 指定其他数据库。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --serve
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --demo
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\neow.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\strength.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\uppercut_v64.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\act2_byrd.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\act3_time_eater.json --goal heart
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\silent_poison.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\defect_orbs.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\watcher_stance.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\act4_heart.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\build_mix.json --lock exhaust
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\card_reward_v69.json --prefer strength
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --list
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --replay 1
```

`--analyze` 和 `--replay` 默认使用智能构筑，也可用 `--prefer` 或 `--lock` 指定四角色对应的 12 种流派之一。命令行重算不会修改当时的建议。

## 从源码构建

推荐 Windows、Python 3.11 和 JDK 8。设置 `JAVA_HOME` 指向 JDK。游戏、BaseMod 和 ModTheSpire JAR 只用作本机编译依赖，不随仓库分发。以下命令在项目根目录执行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements-dev.txt -r requirements-build.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\collector\build.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\package.ps1
.\.venv\Scripts\ruff.exe check spirepilot tests desktop.py
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --cov=spirepilot --cov-report=term-missing
```

其他 Steam 库路径可在运行 `collector\build.ps1` 和 `collector\install.ps1` 时传入 `-SteamApps 'E:\SteamLibrary\steamapps'`。集成测试读取环境变量 `STEAMAPPS`。Java 探针与打包版集成测试通过临时本机端口通信，默认游戏端口仍为 47321。安装脚本测试在临时目录运行，若系统检测到游戏窗口，安装保护可能阻止测试。缺少本机 JAR、JDK 或打包目录时，对应的集成测试会跳过。

测试使用 Qt 离屏窗口和临时 SQLite。Java 测试核对本机游戏字段和鲸鱼奖励枚举，另用固定局面验证传输、推荐和回放链路。各场景的实机证据和待复查项见[联调记录](docs/playtest.md)。
