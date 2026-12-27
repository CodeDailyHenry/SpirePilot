# SpirePilot 开发交接

与用户用中文沟通。先查看 `git status -sb`、[README](README.md)、[构筑需求与验收标准](docs/deckbuilding.md)和[实机记录](docs/playtest.md)。本仓库是独立 Git 项目，只操作本仓库，保留用户现有改动。

## 当前进度（2026-12-27）

用户已验收第二阶段。桌面助手 v0.2.0 搭配采集器 v0.2.1，两个版本号有意不同。鲸鱼、可选路线、基础战斗、战后候选与再选路已实测。房间完成后允许选路，地图出现「返回」仍可能是正式选路。商店、篝火及事件还有实机补测项，不阻塞构筑开发。

## 下一步 v0.3.0

1. 先复现 [v69 战后选牌](examples/card_reward_v69.json)。运行 `python -X utf8 -m spirepilot --analyze examples/card_reward_v69.json`。当前自燃未分类，导致整组暂停。先加回归测试，补齐铁甲战士专属牌选牌规则，并单独统计战斗支持范围。
2. 以 [需求 003](docs/deckbuilding.md) 为准。先验证力量、烧牌、盾战和混合协同。让选牌、跳过、留牌、删牌和升级使用同一套本局策略。遇到未知牌时，明确提示未评估项，仍比较已知候选，避免把局部比较说成全局最优。
3. 保持游戏只读、本地计算、用户手动操作。未知战斗机制仍暂停精确出牌推荐。不要把选牌分类直接加入战斗白名单。评分不代表胜率。保持旧回放兼容，不读取隐藏随机结果。

## 代码和验证

- 选牌与路线见 `spirepilot/planning.py`、`routes.py`，战斗见 `model.py`、`cards.json`、`combat.py`。界面见 `window.py`、`views.py`，回放见 `sync.py`。协议与覆盖范围见 [protocol](docs/protocol.md) 和 [coverage](docs/coverage.md)。
- 新电脑使用 Python 3.11 虚拟环境安装 `requirements-dev.txt`。可先用固定样例开发和测试。游戏 JAR、Mod 依赖、桌面打包产物和私人回放数据库不随 Git 分发。实机编译环境和自定义 Steam 路径见 README。
- 修改后运行 `python -m pytest -q -rs` 和 `ruff check spirepilot tests desktop.py`，说明跳过的集成测试。实机联调期间不要关闭用户的游戏或助手。更新相关文档，区分离线验证与实机验证。
