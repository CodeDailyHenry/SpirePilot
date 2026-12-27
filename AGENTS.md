# SpirePilot 开发交接

用中文与用户沟通。SpirePilot 是 Windows 上的《杀戮尖塔》一代只读决策助手，当前范围为铁甲战士第一章。只读玩家可见信息，所有计算和回放留在本机，操作由玩家完成。不发送游戏指令，不读取隐藏随机结果，不把启发式评分解释为胜率。

## 接手与同步

1. 先看 `git status -sb`、[README](README.md)、[构筑需求与验收标准](docs/deckbuilding.md)和[实机记录](docs/playtest.md)。这是独立 Git 仓库，只操作本仓库，保留用户已有改动。
2. [GitHub 项目](https://github.com/CodeDailyHenry/SpirePilot)的 `origin` 为 `git@github.com:CodeDailyHenry/SpirePilot.git`，主分支为 `main`。同步时用 `git remote -v` 和 `git branch -vv` 核对目标，执行 `git fetch origin` 后再判断本地与远端差异。仅落后时可快进更新，分叉时先核对双方提交，避免覆盖他人工作。
3. 推送前检查 `git diff --cached`，只提交本次任务相关文件。游戏和 Mod 依赖 JAR、构建产物、私人回放数据库均留在本机。复现问题用脱敏的 [JSON 样例](examples/)。

## 已验收的主流程（2026-12-27）

[桌面助手 v0.2.0](spirepilot/__init__.py) 搭配[采集器 v0.2.1](collector/ModTheSpire.json)，两个版本号有意不同。用户已验收鲸鱼奖励、正式选路、基础战斗、战后候选采集和再选路。房间已完成且尚未点击节点时，带「返回」按钮的地图也可能允许选路。商店、篝火、事件等实机补测项见[联调清单](docs/playtest.md)，不阻塞构筑开发。

## 下一步 v0.3.0 · 需求 003

先用 Python 3.11 虚拟环境安装 `requirements-dev.txt`。在仓库根目录用源码复现[问题 005 的 v69 选牌局面](examples/card_reward_v69.json)。`start.cmd` 会优先启动已有打包版，验证源码修改时直接运行以下命令。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m spirepilot --analyze examples/card_reward_v69.json
```

当前四项均已采集。自燃（`Combust`）缺少选牌分类，导致整组暂停排序。按[验收标准](docs/deckbuilding.md)依次推进。

1. 在 [test_planning.py](tests/test_planning.py) 先加 v69 回归，要求解释自燃、火焰屏障、双重打击与跳过的取舍。另测混入未知牌时保留原顺序、标出未评估项，仅比较可用的已知候选。同步调整 `test_card_duplicates_skip_and_unknown`，保留未知事件和未知鲸鱼选项的保护。
2. 按游戏 ID 核对铁甲战士专属牌的普通及升级效果，目标为选牌规则覆盖 100%。[战斗覆盖](docs/coverage.md)单独统计，不能把选牌分类直接加入战斗白名单。未知战斗机制仍暂停精确出牌推荐。
3. 实现智能构筑（默认）、偏好流派、锁定流派。先用力量、烧牌、盾战及混合牌组验证协同与短板。选牌、跳过、留牌、删牌和升级共用本局策略。切换策略立即重算，换局清除锁定，回放区分当时策略与当前重算，兼容旧记录。

## 按问题定位

| 要核对的内容 | 代码与约定 |
|---|---|
| 采集与通信 | [Collector](collector/src/spirepilot/Collector.java) 和 [Choices](collector/src/spirepilot/Choices.java) 读取战斗与选择界面。[Publisher](collector/src/spirepilot/Publisher.java) 通过本机 UDP 47321 单向发送。字段与失效条件见[协议](docs/protocol.md) |
| 非战斗建议 | [planning.py](spirepilot/planning.py) 的 `_card` 比较卡牌，`_target` 选择升级或移除目标，`_decide` 处理排序和未覆盖项。[routes.py](spirepilot/routes.py) 比较可达路线 |
| 战斗 | [model.py](spirepilot/model.py) 校验快照，[cards.json](spirepilot/cards.json) 定义卡牌规则，[combat.py](spirepilot/combat.py) 搜索单回合出牌顺序 |
| 实时界面与回放 | [window.py](spirepilot/window.py) 管理视图和计算失效，[views.py](spirepilot/views.py) 展示结果，[sync.py](spirepilot/sync.py) 接收快照并存入 SQLite。`session + version` 用于快照去重，`state.run` 标识本次加载的玩家实例，重新读档可能变化 |

## 修改后验证

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -rs
.\.venv\Scripts\ruff.exe check spirepilot tests desktop.py
```

实机联调期间不要关闭用户的游戏或助手。说明跳过的集成测试及原因，构建和自定义 Steam 路径见 [README](README.md)。规则变化更新覆盖文档，协议变化更新字段说明。分别记录离线验证、实机观察和用户验收，阶段变化时同步本文件与 README。
