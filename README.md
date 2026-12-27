# SpirePilot

Windows 上的《杀戮尖塔》一代中文只读决策助手。v0.2.0 面向铁甲战士第一章，从鲸鱼奖励开始，提供地图、战斗、选牌、篝火、商店及部分事件的建议。全部计算和回放都留在本机。新场景已提供离线示例，实机进度见[联调记录](docs/playtest.md)。

**第二阶段主流程已验收。** 鲸鱼奖励、正式选路、基础战斗、战后候选采集和再次选路已在游戏中验证。商店、篝火及事件仍有实机补测项。

当前选牌按卡牌分类和数量比较。[v69 战后奖励样例](examples/card_reward_v69.json)可复现一个已知问题，助手收到了全部候选，但因缺少「自燃」规则暂停整组排序。下一阶段 v0.3.0 将从这个样例开始，按[构筑需求与验收标准](docs/deckbuilding.md)开发智能构筑、偏好流派和锁定流派。接手开发请看 [AGENTS.md](AGENTS.md)。

## 先看示例

在本地项目中双击 [start.cmd](start.cmd)，打开「示例局面」。已打包的版本也可以直接运行 `dist\v0.2.0\SpirePilot\SpirePilot.exe`，请保留旁边的 `_internal` 目录。全新克隆只带源码，启动脚本会用 Python 3.11 创建虚拟环境并安装 Qt。

**当前搭配为桌面助手 v0.2.0 和采集 Mod v0.2.1。** 采集器 v0.2.0 会漏掉带「返回」按钮的正式选路地图。已有桌面助手 v0.2.0 时，只需退出游戏和 ModTheSpire，运行 [install-mod.cmd](install-mod.cmd)，再从 Steam 带 Mod 启动。桌面版号保持 v0.2.0。

从 v0.1.x 升级时还需关闭旧助手并运行 [start.cmd](start.cmd)。旧采集器仍能发送战斗数据，无法发送鲸鱼和地图等选择。

- [鲸鱼开局](examples/neow.json) 复现进阶 7、72/80 生命和 99 金币的四选一。稳健策略首选第 2 项「最大生命值 +8」，也会说明删牌、变化和换遗物的代价。
- [地图选路](examples/map.json) 在生命偏低时推荐先去第 2 列篝火。绿色路线从下往上读，列号从左到右。图中展示接下来最多五层，文字列出完整的推荐路径。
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

非战斗场景使用启发式规则。建议随可见候选、资源和场景变化，随机结果揭晓后重新评估。选牌与战斗规则覆盖范围不同，未纳入战斗模拟的候选牌有单独提示。未知选项会暂停排序。商店例外，部分商品未知时会注明仅比较已知商品与离开。

战斗中，出牌时立即撤下旧建议，灰显上次局面。结算超过 450 毫秒才在顶部显示「结算中」。

优先比较本回合能否结束战斗和能否存活，再按预计掉血更少、击杀更多、敌方总剩余生命更低、剩余能量更多、出牌更少排序。每种首步只保留一个最佳后续，最多展示三个方案。分支包含随时结束回合。击杀所有敌人后停止出牌。

预计掉血使用存活敌人的可见攻击总量减去格挡，最低为 0。致命时显示未被格挡的伤害总量，战后回血不计入。每次搜索最多 20,000 个节点或约 300 毫秒，先达到的限制生效。「已穷举」只适用于当前规则范围。受限时显示「当前最佳」。本版本不计算胜率。

战斗中出现未知手牌、遗物、状态、敌人、隐藏意图或必要字段缺失时，助手暂停推荐并说明原因。详见[规则覆盖与验证](docs/coverage.md)及[通信协议](docs/protocol.md)。

## 回放和命令行

稳定局面自动写入 `%LOCALAPPDATA%\SpirePilot\history.sqlite3`，示例不会写入。历史回放下拉框列出最近 200 条记录，以当前规则重新计算。数据库保留收到的稳定快照及已完成的实时建议，不推断玩家究竟点了哪张牌。处于示例或回放页时，仍会记录真实采集器发来的稳定快照。可用 `--db` 指定其他数据库。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --demo
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\neow.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples\strength.json
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --list
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --replay 1
```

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

其他 Steam 库路径可在运行 `collector\build.ps1` 和 `collector\install.ps1` 时传入 `-SteamApps 'E:\SteamLibrary\steamapps'`。集成测试读取环境变量 `STEAMAPPS`。测试前请关闭助手和游戏，避免互相干扰。缺少本机 JAR、JDK 或打包目录时，对应的集成测试会跳过。

测试使用 Qt 离屏窗口和临时 SQLite。Java 测试核对本机游戏字段和鲸鱼奖励枚举，另用固定局面验证传输、推荐和回放链路。各场景的实机证据和待复查项见[联调记录](docs/playtest.md)。
