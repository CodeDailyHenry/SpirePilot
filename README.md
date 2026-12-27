# SpirePilot

Windows 上的《杀戮尖塔》一代中文只读战斗助手。v0.1.2 覆盖铁甲战士第一章的部分普通战，比较当前手牌的出牌顺序、目标和直接结束回合的结果。全部计算和回放都留在本机。

## 先看示例

在本地项目中双击 [start.cmd](start.cmd)，打开「示例局面」。已打包的版本也可以直接运行 `dist\v0.1.2\SpirePilot\SpirePilot.exe`，请保留旁边的 `_internal` 目录。全新克隆只带源码，启动脚本会用 Python 3.11 创建虚拟环境并安装 Qt。

从 v0.1.0 或 v0.1.1 更新时，只需关闭旧助手，再双击启动脚本。游戏和采集 Mod 可以保持运行。出牌期间灰色面板显示上次同步的数据，旧建议立即撤下，结算超过 450 毫秒时顶部才会显示「结算中」。新版已支持连续拳及其升级版。详见[实机联调记录](docs/playtest.md)。

- **力量翻倍**。先出活动肌肉，再出突破极限+ 和重刃+，面板伤害 84，敌人剩余生命 80。交换前两张牌后伤害降到 74。示例为手工构造的数值测试。
- **双目标防守**。打击击杀 2 号绿虱子，再防御挡住 1 号的 5 点攻击。直接结束回合将受到 12 点伤害。

点击「置顶」可让助手留在游戏上方，右下角滑杆调节透明度。鼠标停在角色名上可查看遗物 ID 和计数。手牌编号对应当前快照中的顺序，出一张后请以更新后的窗口为准。

![单回合推荐窗口预览](docs/preview.png)

## 连接 Steam 游戏

1. 退出游戏。需要已订阅的 ModTheSpire 和 BaseMod。脚本默认使用 `D:\steam\steamapps`。
2. 双击 [install-mod.cmd](install-mod.cmd)。脚本只将本项目的 `build\SpirePilot.jar` 复制到 `common\SlayTheSpire\mods`。缺少构建产物时会先尝试编译。已有不同版本时会停止，请先自行备份原文件。
3. 从 Steam 选择带 Mod 启动，勾选 BaseMod 和 SpirePilot。首次验证建议只开这两个 Mod。无需 CommunicationMod。
4. 启动助手，切换到「实时辅助」，使用铁甲战士进入第一章普通战。助手没有向游戏发送操作的接口。可随时关闭助手，重新打开后等待下一次完整快照。
5. 卸载时在 ModTheSpire 取消勾选 SpirePilot，或关闭游戏后移走游戏目录中的 `mods\SpirePilot.jar`。不需要修改游戏 JAR、存档或其他 Mod。

如果一直显示等待连接，检查是否使用带 Mod 的启动方式、是否有多个助手占用了本机 UDP 47321 端口。若一直显示结算中，记录当时场景、回合和游戏版本，检查 ModTheSpire 控制台中的 `[SpirePilot]` 提示。

## 结果如何解读

优先比较本回合能否结束战斗和能否存活，再按预计掉血更少、击杀更多、敌方总剩余生命更低、剩余能量更多、出牌更少排序。每种首步只保留一个最佳后续，最多展示三个方案。分支包含随时结束回合。击杀所有敌人后停止出牌。

预计掉血使用存活敌人的可见攻击总量减去格挡，最低为 0。致命时显示未被格挡的伤害总量，战后回血不计入。每次搜索最多 20,000 个节点或约 300 毫秒，先达到的限制生效。「已穷举」只适用于当前规则范围。受限时显示「当前最佳」。本版本不计算胜率。

未知卡牌、遗物、状态、敌人、隐藏意图或必要字段缺失时，助手暂停推荐并说明原因。详见[规则覆盖与验证](docs/coverage.md)及[通信协议](docs/protocol.md)。

## 回放和命令行

稳定局面自动写入 `%LOCALAPPDATA%\SpirePilot\history.sqlite3`，示例不会写入。历史回放下拉框列出最近 200 条记录，以当前规则重新计算。数据库保留收到的稳定快照及已完成的实时建议，不推断玩家究竟点了哪张牌。处于示例或回放页时，仍会记录真实采集器发来的稳定快照。可用 `--db` 指定其他数据库。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --demo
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

测试使用 Qt 离屏窗口和临时 SQLite。Java 发送测试使用固定局面，只验证传输链路。实际游戏中的基础出牌和换回合已完成首轮验证，其他机制见[规则覆盖与验证](docs/coverage.md)。
