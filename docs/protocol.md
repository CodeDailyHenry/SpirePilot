# 本机协议 v1

Java 在 BaseMod 的 PostUpdate 回调中读取可见战斗对象和选择界面。参考 [CommunicationMod 的局面监听实现](https://github.com/ForgottenArbiter/CommunicationMod/blob/master/src/main/java/communicationmod/GameStateListener.java)核对动作队列和选择界面。SpirePilot 自行采样，不依赖外部命令触发。

## 消息

游戏向 `127.0.0.1:47321` 单向发送 UTF-8 JSON，每个 UDP 数据报一个对象，最大 60,000 字节。发送线程只拿到序列化后的字节，待发队列只保留最新一条。助手不向游戏发包。集成测试使用独立的临时回环端口，助手可通过 `--port` 指定本机监听端口。生产采集器始终发送到 47321。无网络鉴权，假定同一台电脑上的进程可信。

```json
{"schema":1,"session":"demo","seq":2,"version":2,"sent_ms":1798335000000,"phase":"busy"}
```

- `session` 是采集器本次启动的随机 ID。`seq` 每次发送递增。`version` 在阶段或局面变化时递增。`sent_ms` 使用 Unix 毫秒。
- `phase` 可以是 `idle`、`busy`、`screen`、`hidden`、`mode`、`error`、`ready`。仅 `ready` 携带 `state` 对象，完整示例见 [strength.json](../examples/strength.json)。
- v0.2.0 采集器在信封中附带 `choices: true`。缺少此字段时，桌面端在空闲期提示升级，旧版战斗消息和历史记录仍可读取。
- `state.run` 标记本次加载的玩家实例。角色、章节、楼层、进阶和遗物随每次快照发送。`state.scene` 缺失或值为 `combat` 时按战斗处理，另有回合数。`player` 包含生命、最大生命、格挡、能量和状态层数。`relics` 包含 ID 和计数。
- `hand` 的数组顺序确定手牌位置。每项包括 ID、升级次数和当前费用。实机附带实例 UUID、显示名称、基础伤害和基础格挡。`enemies` 按存活敌人顺序列出 ID、名称、生命、格挡、状态、意图、单段伤害和次数。非攻击意图的伤害和次数都是 0。

### 采集器 v0.2.2 ～ v0.2.3 的可选战斗字段

沿用协议 v1，旧局面缺少以下字段仍可解析。新增牌堆数据只包含数量，不传递抽牌顺序、顶牌或随机结果。

| 字段 | 含义 |
|---|---|
| `state.draw_count`、`state.discard_count` | 玩家可查的抽牌堆和弃牌堆张数。两个数量都为 0 时没有牌可抽 |
| `state.exhume_count` | 消耗堆内排除发掘后可取回的牌数 |
| `state.strike_count` | 完美打击按游戏标签统计手牌、抽牌堆和弃牌堆中的打击牌。缺失时该牌提示更新采集器 |
| `state.cards_played` | 本回合已打出的牌数（`GameActionManager.cardsPlayedThisTurn.size()`），供凡庸（`Normality`）校验 3 张上限。缺失且手牌含凡庸时暂停提示更新采集器 |
| `state.potions` | 战斗药水栏（v0.2.3 新增，仅含非空药水槽位）。每项包含 `slot`（0 基槽位）、`id`、`name`、`potency`（由游戏 `getPotency()` 直接给出，含神圣树皮翻倍）、`usable` 与 `target_required`。缺失时按空列表处理 |
| `player.combust_cost` | 自燃说明中的总生命代价。旧版可按每次自燃造成 5 或 7 伤害反推，无法唯一确定时暂停 |
| `enemies[].attack_base` | 当前可见攻击意图的每段基础值加力量，未计入虚弱、玩家易伤和观者愤怒。仅在攻击意图下发送，先与面板值交叉校验，用于缴械和切换愤怒等改变伤害的效果 |

### 采集器 v0.4.2 ～ v0.5.0 的多角色可选战斗字段

所有字段均为玩家在游戏界面直接可见的计数或状态，向后兼容旧版铁甲战士快照：

| 字段 | 适用角色 | 含义 |
|---|---|---|
| `state.attacks_played` | 静默猎手 | 本回合已打出的攻击牌数量（供终结技计算段数） |
| `state.discarded_this_turn` | 静默猎手 | 本回合已弃置的手牌数量（`GameActionManager.totalDiscardedThisTurn`，供隐秘打击、悬浮风筝判定） |
| `state.orb_slots`、`state.orbs` | 故障机器人 | 当前充能球栏位上限（`player.maxOrbs`）及从右到左非空充能球数组（`[{id, evoke, passive}]`） |
| `state.frost_channeled`、`state.lightning_channeled` | 故障机器人 | 本场战斗已生成的冰霜球/闪电球总数（供暴雪、雷霆打击计算，与卡牌提示数值一致） |
| `state.stance`、`state.mantra_gained`、`state.last_card_type` | 观者 | 当前姿态（`Neutral`/`Calm`/`Wrath`/`Divinity`）、本场累计获得真言层数（供光辉计算）、上一张打出的卡牌类型（供追击/粉碎关节/腰带抽打/圣洁判定） |
| `hand[].base_magic` | 观者 | 灭除之刃（`Expunger`）当前 X 段数 |
| `player.panache_damage` | 全角色（v0.6.0） | 神气制胜（`PanachePower`）当前累计触发伤害值（缺省按 10 计） |
| `player.the_bombs` | 全角色（v0.6.0） | 炸弹（`TheBombPower`）倒计时列表 `[{turns, damage}]`；同时兼容原版动态后缀 ID `TheBomb0`、`TheBomb1` 等 |

手牌 `base_damage` 对暴走包含当前累计成长。腐化下技能费用的游戏标记 `-9` 视为 0 费。旋风斩的 `-1` 表示 X 费。

## 非战斗局面

此类快照中 `player` 包含 `hp`、`max_hp` 和 `gold`，`deck` 记录主牌组中每张牌的 ID、类型、名称、升级次数和能否升级。鲸鱼开局允许第 0 层。

- `neow`、`card_reward`、`shop`、`campfire`、`event`、`upgrade`、`remove`、`transform` 通过 `options` 传递有序候选，含 `kind`、`label` 和 `enabled`。鲸鱼奖励另有 `drawback`，商品含 `price`。见 [neow.json](../examples/neow.json)。
- `map` 中 `starts` 为下一行可达列号（持有剩余次数的羽翼之靴时另附可选 `flight_starts` 标记需消耗飞行次数的列号）。`nodes` 每项有 `x`、`y`、`kind`、`next`，最后一项只列出下一行的目标列，终点为空数组。坐标从零开始。见 [map.json](../examples/map.json)。
- 非战斗推荐保存为 `Advice`，包含场景、候选、说明和从零开始的推荐索引 `pick`。无可靠排序时索引为空。地图候选另含文字路线和列号。界面显示的编号从 1 开始。

## 失效与恢复

采集器每次更新先检查结算阶段、动作队列、拖牌和选择界面。满足条件后战斗间隔至少 45 毫秒采样，非战斗至少 90 毫秒，连续两次相同才发送稳定快照。变化时先发失效通知。无变化时约每 400 毫秒重发当前完整消息。UDP 允许丢包，失效报文丢失时，撤回可能延迟到下一次更新或超时。

助手拒收过期、乱序或版本倒退的消息。相同版本心跳只刷新有效期。超过 1,600 毫秒没有有效消息则清空窗口，下一份新鲜的完整快照即可重新同步。搜索任务绑定当前视图，切换局面会请求取消。即使旧任务晚到，其结果也不会覆盖新视图。

## 推荐与存储

[combat.py](../spirepilot/combat.py) 定义动作和推荐结构。`Action.slot` 和 `target` 从 1 开始，指向当前快照里的手牌和敌人；当 `Action.potion` 为真时，`slot` 指向 1 基药水槽位（`potion.slot + 1`）。无单体目标时 `target` 为空。`choice` 指可选的手牌目标，只有一个合法目标时自动确定。推演中新生成的手牌用大于 10 的内部编号区分，界面按名称显示。候选的 `steps` 记录打出的牌或药水、目标名称、费用、面板伤害、触发事件。空序列表示直接结束。所有敌人死亡则立即停止，否则在序列末尾评估回合末效果与敌人行动。

桌面 v0.5.0 在 `outcome.pending` 记录当前分支等待的效果，用 `outcome.opaque` 区分不透明效果与信息探索分支；`outcome.max_hp_gain` 记录狂宴/果汁最大生命增益；`outcome.potion_cost` 记录方案消耗的药水保留成本，`result.ignored_potions` 记录未参与评估的被动或未知药水名。`ended` 区分回合末击杀，`loss`、`healed` 表示预计净掉血或净回血。`self_lethal` 标明自身生命代价致死。`conditional` 汇总需要重新采集的分支，`truncated` 标明搜索受限，两者任一成立时 `complete` 为假。

SQLite 的 `frames` 表按 `session + version` 去重。每行保存发送时间、局面 JSON、引擎版本和可空推荐 JSON。战斗推荐包括 `candidates`、直接结束回合的 `baseline`、访问节点数 `nodes`、完成标志 `complete` 和搜索耗时 `elapsed_ms`。耗时不包含采集和渲染。

### 桌面 v0.3.0 构筑与回放

采集器 v0.2.1 继续使用协议 v1，无需额外采集。桌面以 `session` 和 `state.run` 识别当前玩家实例。切换标签或短暂断线不清除该实例的设置。新实例或重启助手后从智能构筑开始，示例与回放使用各自独立的设置。

非战斗建议仍保存在 `frames.advice` 的 JSON 中，不改表结构。同一稳定快照在实时页切换策略时保存最后一次计算的建议。回放只读，按当时记录显示原策略、首选与理由，另用当前设置重算。缺少策略的旧建议标记为「旧版未记录策略」，缺少整个建议时显示「未保存实时建议」。

| 新字段 | 含义 |
|---|---|
| `strategy.mode` | `auto`、`prefer`、`lock` |
| `strategy.focus` | 智能模式为 `null`，另两种模式支持对应角色的流派键：铁甲 `strength`/`exhaust`/`block`，猎手 `poison`/`shiv`/`discard`，机器人 `frost`/`lightning`/`claw`，观者 `stance`/`mantra`/`retain`。转向建议不修改玩家偏好 |
| `build` | 当时根据可见牌组、遗物和设置给出的方向、组件和短板说明 |
| `partial` | 有可用选项未评估。若仍有首选，结论仅适用于已知项 |
| `tied` | 并列首选的零基索引列表。无并列时为空。并列时 `pick` 指向其中一项，供界面展示 |

## 本机协议 v2（TCP 双向桥接）

从桌面 v0.6.1 / 采集器 v0.3.0 起，在保留 UDP v1（`127.0.0.1:47321`）只读兼容的同时，新增回环 TCP v2 通道（默认 `127.0.0.1:47322`），用于低延迟双向传递局面、决策结果、策略切换与操作记录。

- **帧格式**：4 字节无符号大端整数（`>I`，有效范围 `1..512000`）+ UTF-8 JSON 对象。
- **单数据源约束**：桌面端 `--source auto`（默认）在 TCP v2 有活跃连接时仅使用 v2 作为实时数据源并丢弃同时到达的 UDP v1 包；v2 断开后自动回退至 v1。也可通过 `--source v1` 或 `--source v2` 显式指定。
- **无界面后台与按需拉起**：可通过 `SpirePilot --serve [--serve-port 47322]` 启动无界面决策服务。Java `BridgeClient` 永不阻塞游戏主线程；若配置了 `-Dspirepilot.serverExe`、`SPIREPILOT_SERVER` 或 `%LOCALAPPDATA%\SpirePilot\server.path`，断连时异步尝试启动本机打包进程，并在退出时**只回收自己启动的进程**。

| 方向与消息 `type` | 关键字段 | 语义 |
|---|---|---|
| Mod → 服务 `hello` | `protocol: 2`, `session`, `client` | 建立会话并协商协议版本 |
| 服务 → Mod `hello_ack` | `protocol: 2`, `session`, `engine`, `engine_version`, `capabilities` | 确认版本与能力声明 |
| Mod → 服务 `decision_request` | `session`, `run`, `version`, `decision_id`, `strategy_rev`, `state`, `legal_actions` | 仅在稳定局面变化或重连时发送，重复心跳不创建新决策 |
| 服务 → Mod `decision_response` | `decision_id`, `strategy_rev`, `scene`, `status`, `ranked`, `reason`, `coverage`, `engine` | 返回排序候选；每个候选自带 `action_id`、`kind`、`executable`、`preview` 与待结算说明 |
| 服务 → Mod `decision_stale` | `decision_id`, `strategy_rev` | 请求携带过期策略版本时通知失效，不覆盖新建议 |
| Mod → 服务 `invalidate` | `session`, `version`, `phase` | 进入结算、切屏、拖牌或空闲时立即取消服务端计算 |
| 双向 `set_strategy` / `strategy_ack` | `mode`, `focus`, `strategy_rev` | 切换流派策略并递增 `strategy_rev`，立即撤销旧建议 |
| Mod → 服务 `action_event` / `action_ack` | `decision_id`, `strategy_rev`, `action_id`, `actor`, `status`, `next_version`, `reason` | 记录操作事件到 SQLite `actions` 表，保留原有 `frames` 表兼容 |
