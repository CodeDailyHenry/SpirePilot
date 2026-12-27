# 本机协议 v1

Java 在 BaseMod 的 PostUpdate 回调中读取可见战斗对象。参考 [CommunicationMod 的局面监听实现](https://github.com/ForgottenArbiter/CommunicationMod/blob/master/src/main/java/communicationmod/GameStateListener.java)核对动作队列和选择界面。SpirePilot 自行采样，不依赖外部命令触发。

## 消息

游戏向 `127.0.0.1:47321` 单向发送 UTF-8 JSON，每个 UDP 数据报一个对象，最大 60,000 字节。发送线程只拿到序列化后的字节，待发队列只保留最新一条。助手不向游戏发包。无网络鉴权，假定同一台电脑上的进程可信。

```json
{"schema":1,"session":"demo","seq":2,"version":2,"sent_ms":1798335000000,"phase":"busy"}
```

- `session` 是采集器本次启动的随机 ID。`seq` 每次发送递增。`version` 在阶段或局面变化时递增。`sent_ms` 使用 Unix 毫秒。
- `phase` 可以是 `idle`、`busy`、`screen`、`hidden`、`mode`、`error`、`ready`。仅 `ready` 携带 `state` 对象，完整示例见 [strength.json](../examples/strength.json)。
- `state.run` 标记本次加载的玩家实例。角色、章节、楼层、进阶和回合随每次快照发送。`player` 包含生命、最大生命、格挡、能量和状态层数。`relics` 包含 ID 和计数。
- `hand` 的数组顺序确定手牌位置。每项包括 ID、升级次数和当前费用。实机附带实例 UUID、显示名称、基础伤害和基础格挡。`enemies` 按存活敌人顺序列出 ID、名称、生命、格挡、状态、意图、单段伤害和次数。非攻击意图的伤害和次数都是 0。

## 失效与恢复

采集器每次更新先检查结算阶段、动作队列、拖牌和选择界面。满足条件后间隔至少 45 毫秒采样，连续两次相同才发送稳定快照。变化时先发失效通知。无变化时约每 400 毫秒重发当前完整消息。UDP 允许丢包，失效报文丢失时，撤回可能延迟到下一次更新或超时。

助手拒收过期、乱序或版本倒退的消息。相同版本心跳只刷新有效期。超过 1,600 毫秒没有有效消息则清空窗口，下一份新鲜的完整快照即可重新同步。搜索任务绑定当前视图，切换局面会请求取消。即使旧任务晚到，其结果也不会覆盖新视图。

## 推荐与存储

[combat.py](../spirepilot/combat.py) 定义动作和推荐结构。`Action.slot` 和 `target` 从 1 开始，指向当前快照里的手牌和敌人。无单体目标时 `target` 为空。候选的 `steps` 记录打出的牌、目标名称、费用、面板伤害、触发事件。空序列表示直接结束。所有敌人死亡则立即停止，否则在序列末尾评估敌人行动。

SQLite 的 `frames` 表按 `session + version` 去重。每行保存发送时间、局面 JSON、引擎版本和可空推荐 JSON。推荐包括 `candidates`、直接结束回合的 `baseline`、访问节点数 `nodes`、完成标志 `complete` 和搜索耗时 `elapsed_ms`。耗时不包含采集和渲染。
