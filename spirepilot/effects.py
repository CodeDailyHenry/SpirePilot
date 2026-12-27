"""Resolve one play on a private copy. Freeze only observable, repeatable state."""

from dataclasses import replace

from .model import Card, State, intent_damage


def choices(card, hand):
    """Slots are from the original snapshot, even after previous plays."""
    kind = card.rule.get("choose")
    if (
        not kind
        or (card.id == "True Grit" and not card.level)
        or (kind == "upgrade" and card.level)
    ):
        return []
    options = []
    for c in hand:
        if c.slot == card.slot:
            continue
        if kind == "copy" and c.kind not in {"attack", "power"}:
            continue
        if kind == "upgrade" and (
            c.kind == "other" or (c.level and c.id != "Searing Blow")
        ):
            continue
        options.append(c.slot)
    return options


HIGH_VALUE_CARDS = {
    "Bash",
    "Uppercut",
    "Shockwave",
    "True Grit",
    "Armaments",
    "Pommel Strike",
    "Flame Barrier",
    "Fiend Fire",
    "Offering",
    "Immolate",
    "Impervious",
    "Feed",
    "Spot Weakness",
    "Disarm",
    "Limit Break",
    "Whirlwind",
    "Bludgeon",
    "Carnage",
    "Hemokinesis",
    "Burning Pact",
    "Battle Trance",
    "Second Wind",
    "Power Through",
    "Searing Blow",
}
DRAW_FOLLOWUPS = {
    "Pommel Strike",
    "Shrug It Off",
    "Battle Trance",
    "Offering",
    "Burning Pact",
    "Warcry",
    "Dropkick",
    "Havoc",
}


def _upgrade_value(card: Card) -> int:
    if card.rule.get("cheaper") and card.cost > 0:
        return 38
    if card.id == "Bash":
        return 32
    if card.kind == "power" or card.id in HIGH_VALUE_CARDS:
        return 30
    if card.id not in {"Strike_R", "Defend_R"}:
        return 22
    return 14


def _exhaust_value(card: Card) -> int:
    cid = card.id
    if cid == "Burn":
        return 42
    if cid == "Wound":
        return 35
    if cid == "Slimed":
        return 30
    if cid in {"Dazed", "AscendersBane"}:
        return 12
    if card.kind == "other":
        return 35
    if cid == "Sentinel":
        return 0
    if cid in {"Strike_R", "Defend_R"}:
        return 14 if not card.upgrades else 8
    if card.kind == "power":
        return -55
    if cid in HIGH_VALUE_CARDS or card.upgrades:
        return -38
    return -24


class Resolution:
    def __init__(self, state: State, *, suppress_info: bool = False):
        self.state = state
        self.suppress_info = suppress_info
        self.enemies = list(state.enemies)
        self.hand = list(state.hand)
        self.hp = state.hp
        self.maximum = state.max_hp
        self.energy = state.energy
        self.block = state.block
        self.strength = state.strength
        self.flex = state.flex
        self.vulnerable = state.vulnerable
        self.buffs = dict(state.buffs)
        self.strikes = state.strike_count
        self.draw_count = state.draw_count
        self.discard_count = state.discard_count
        self.exhume_count = state.exhume_count
        self.setup = state.setup
        self.max_hp_gain = state.max_hp_gain
        self.pending = list(state.pending)
        self.opaque = state.opaque
        self.info_draws = state.info_draws
        self.info_bonus = state.info_bonus
        self.trace = []
        self.damage = 0
        self.block_triggers = 0

    def freeze(self):
        return replace(
            self.state,
            hp=self.hp,
            max_hp=self.maximum,
            energy=self.energy,
            block=self.block,
            strength=self.strength,
            flex=self.flex,
            vulnerable=self.vulnerable,
            buffs=tuple(sorted(self.buffs.items())),
            hand=tuple(self.hand),
            enemies=tuple(self.enemies),
            strike_count=self.strikes,
            draw_count=self.draw_count,
            discard_count=self.discard_count,
            exhume_count=self.exhume_count,
            pending=tuple(self.pending),
            opaque=self.opaque,
            info_draws=self.info_draws,
            info_bonus=self.info_bonus,
            setup=self.setup,
            max_hp_gain=self.max_hp_gain,
        )

    def wait(self, why, *, opaque=False):
        if not opaque and self.suppress_info:
            return
        if opaque:
            self.opaque = True
        if why not in self.pending:
            self.pending.append(why)
            self.trace.append(why + "，结算后重算")

    def living(self):
        return [i for i, e in enumerate(self.enemies) if e.hp]

    def gain_strength(self, amount, *, temporary=False):
        old = self.strength
        self.strength = min(999, max(-999, old + amount))
        if temporary:
            self.flex += self.strength - old
        self.trace.append(f"力量 {old} → {self.strength}")

    def gain_energy(self, amount):
        self.energy = min(99, self.energy + amount)
        self.trace.append(f"能量 +{amount}")

    def pay_hp(self, amount):
        self.hp = max(0, self.hp - amount)
        self.trace.append(f"失去 {amount} 生命")
        if self.buffs.get("Rupture"):
            self.gain_strength(self.buffs["Rupture"])
        self.hand = [
            replace(c, cost=max(0, c.cost - 1)) if c.id == "Blood for Blood" else c
            for c in self.hand
        ]

    def draw(self, amount):
        if "No Draw" in self.buffs:
            self.trace.append("本回合不能再抽牌")
        elif len(self.hand) >= 10 or self.draw_count == self.discard_count == 0:
            self.trace.append("手牌已满或无牌可抽")
        else:
            amount = min(amount, 10 - len(self.hand))
            if self.draw_count is not None and self.discard_count is not None:
                amount = min(amount, self.draw_count + self.discard_count)
            if not self.suppress_info:
                self.wait(f"抽 {amount} 张")
                self.info_draws += amount

    def deal(self, i, amount, normal=False):
        """Damage after attack modifiers. Thorns and powers never trigger Curl Up."""
        e = self.enemies[i]
        lost = min(e.hp, max(0, amount - e.block))
        self.enemies[i] = replace(e, hp=e.hp - lost, block=max(0, e.block - amount))
        if normal:
            self.damage += amount
        return lost

    def curl(self, i):
        e = self.enemies[i]
        if e.hp and e.curl:
            self.enemies[i] = replace(e, block=min(999, e.block + e.curl), curl=0)
            self.trace.append(f"蜷身 +{e.curl} 格挡")

    def gain_block(self, amount):
        self.block = min(999, self.block + amount)
        self.trace.append(f"格挡 {self.block}")
        if amount > 0 and "Juggernaut" in self.buffs:
            self.block_triggers += 1

    def resolve_block_triggers(self):
        # Juggernaut queues its target selection after the card's own actions.
        for _ in range(self.block_triggers):
            living = self.living()
            if len(living) > 1:
                self.wait("势不可当随机目标", opaque=True)
                break
            if living:
                value = self.buffs["Juggernaut"]
                self.deal(living[0], value)
                self.trace.append(f"势不可当 {value} 伤害")
        self.block_triggers = 0

    def exhaust(self, card, ending=False, from_hand=False):
        if from_hand:
            self.setup += _exhaust_value(card)
        if self.strikes is not None and card.rule.get("strike"):
            self.strikes -= 1
        if self.exhume_count is not None and card.id != "Exhume":
            self.exhume_count += 1
        if "on_exhaust" in card.rule:
            self.gain_energy(card.rule["on_exhaust"][card.level])
        if "Feel No Pain" in self.buffs:
            self.gain_block(self.buffs["Feel No Pain"])
        if not ending and "Dark Embrace" in self.buffs:
            self.draw(self.buffs["Dark Embrace"])

    def refresh_intent(self, i):
        e = self.enemies[i]
        if not e.hits:
            return
        if e.ambiguous:
            self.wait("面板取整后无法唯一还原敌方伤害", opaque=True)
            return
        hit = intent_damage(e.attack, e.weak, self.vulnerable)
        self.enemies[i] = replace(e, incoming=hit * e.hits)

    def debuff(self, i, kind, amount):
        e = self.enemies[i]
        label = {"weak": "虚弱", "vulnerable": "易伤", "disarm": "力量降低"}[kind]
        if e.artifact:
            self.enemies[i] = replace(e, artifact=e.artifact - 1, stripped=e.stripped + 1)
            self.trace.append(f"{e.name} 的人工制品抵消{label}")
            return
        self.trace.append(f"{label} {amount}")
        if kind == "vulnerable":
            self.enemies[i] = replace(e, vulnerable=e.vulnerable + amount)
        elif kind == "weak":
            self.enemies[i] = replace(e, weak=e.weak + amount)
            if not e.weak:
                self.refresh_intent(i)
        else:
            self.enemies[i] = replace(
                e, attack=max(0, e.attack - amount), disarmed=e.disarmed + amount
            )
            self.refresh_intent(i)

    def add_card(self, card):
        if len(self.hand) < 10:
            # Reserve slots 1..10 for real cards in the source snapshot.
            slot = max((c.slot for c in self.hand if c.slot > 10), default=10) + 1
            self.hand.append(replace(card, slot=slot))
        elif self.discard_count is not None:
            self.discard_count += 1
        if self.strikes is not None and card.rule.get("strike"):
            self.strikes += 1

    def select(self, card, chosen):
        kind = card.rule["choose"]
        if kind == "upgrade":
            names = []
            for i, c in enumerate(self.hand):
                if c.kind == "other" or (c.level and c.id != "Searing Blow"):
                    continue
                if card.level or c == chosen:
                    cost = max(0, c.cost - 1) if c.rule.get("cheaper") else c.cost
                    self.hand[i] = replace(c, cost=cost, upgrades=c.upgrades + 1)
                    self.setup += _upgrade_value(c)
                    names.append(c.name)
            self.trace.append("升级" + "、".join(names) if names else "没有可升级手牌")
        elif kind == "copy":
            if not chosen:
                self.trace.append("没有可复制的攻击或能力")
            else:
                n = card.rule["copies"][card.level]
                for _ in range(n):
                    self.add_card(chosen)
                per_copy = (
                    38
                    if chosen.kind == "power"
                    else (28 if chosen.id != "Strike_R" else 18)
                )
                self.setup += n * per_copy
                self.trace.append(f"复制{chosen.name} × {n}")
        elif self.hand:
            if chosen or len(self.hand) == 1:
                target = chosen or self.hand[0]
                self.hand.remove(target)
                self.trace.append(f"消耗{target.name}")
                self.exhaust(target, from_hand=True)
            else:
                self.wait("随机消耗一张手牌", opaque=True)
        else:
            self.trace.append("没有其他手牌可消耗")

    def activate(self, card):
        cid = card.id
        amount = card.rule["buff"][card.level]
        self.buffs[cid] = self.buffs.get(cid, 0) + amount
        if cid == "Combust":
            self.buffs["combust_cost"] = self.buffs.get("combust_cost", 0) + 1
            self.trace.append(f"回合末失去 1 生命，群伤 {amount}")
        elif cid == "Berserk":
            self.vulnerable = True
            self.setup -= 15 if card.level else 30
            self.trace.append(f"自身易伤 {card.rule['self_vulnerable'][card.level]}")
            if not self.state.vulnerable:
                for i in self.living():
                    self.refresh_intent(i)
        elif cid == "Corruption":
            self.trace.append("技能零费，使用后消耗")
        elif cid == "Flame Barrier":
            self.trace.append(f"受攻击时反伤 {amount}")
        elif cid == "Metallicize":
            self.trace.append(f"回合末格挡 +{amount}")
        elif cid == "Rage":
            self.trace.append(f"每次攻击获得 {amount} 格挡")
        elif cid == "Double Tap":
            self.trace.append(f"接下来 {amount} 张攻击打两次")
        else:
            self.trace.append(f"{card.name} +{amount}")
        if "future" in card.rule:
            self.trace.append(card.rule["future"])

    def attack(self, card, targets, paid):
        rule = card.rule
        level = card.level
        base = self.block if rule.get("use_block") else card.base_damage
        hits = paid if rule.get("x_cost") else rule.get("hits", (1, 1))[level]
        if card.id == "Perfected Strike":
            if self.strikes is None:
                self.wait("缺少打击总数，需采集器 v0.2.2", opaque=True)
                return
            base += self.strikes * rule["per_strike"][level]
            self.trace.append(f"打击牌 {self.strikes} 张")
        if card.id == "Fiend Fire":
            hits = len(self.hand)
        # Base damage is locked in before self-damage and exhaust actions resolve.
        raw = max(0, base + self.strength * rule.get("scaling", (1, 1))[level])
        if card.id in {"Sever Soul", "Fiend Fire"}:
            self.exhaust_group(card.id == "Fiend Fire")
        if card.id == "Hemokinesis":
            self.pay_hp(rule["loss"])
            if self.hp <= 0:
                return
        if rule["target"] == "random":
            if len(targets) > 1:
                self.wait(f"随机攻击 {hits} 次，每段基础伤害 {raw}", opaque=True)
                return
        if not hits:
            self.trace.append("攻击次数为 0")
        drained = 0
        for i in targets:
            e = self.enemies[i]
            hit = intent_damage(raw, self.state.weak, e.vulnerable)
            lost = count = 0
            for _ in range(hits):
                if not self.enemies[i].hp:
                    break
                lost += self.deal(i, hit, normal=True)
                count += 1
            if count:
                self.trace.append(
                    f"{hit} 伤害"
                    if count == 1
                    else f"{hit} × {count} = {hit * count} 伤害"
                )
                if not self.enemies[i].hp:
                    self.trace.append(f"{e.name} 已击杀")
                    if "feed" in rule:
                        gain = rule["feed"][level]
                        self.maximum += gain
                        self.hp += gain
                        self.max_hp_gain += gain
                        self.trace.append(f"生命上限 +{gain}")
                elif lost:
                    self.curl(i)
            drained += lost
        if card.id == "Reaper":
            heal = min(self.maximum - self.hp, drained)
            self.hp += heal
            self.trace.append(f"回复 {heal} 生命")

    def exhaust_group(self, all_cards=False, block=None):
        cards = [c for c in self.hand if all_cards or c.kind != "attack"]
        self.trace.append(f"消耗 {len(cards)} 张手牌")
        for c in cards:
            self.hand.remove(c)
            if block is not None:
                self.gain_block(block)
            self.exhaust(c, from_hand=True)

    def _has_playable_draw(self):
        corruption = "Corruption" in self.buffs
        for c in self.hand:
            if c.id not in DRAW_FOLLOWUPS:
                continue
            fee = 0 if (c.kind == "skill" and corruption) else c.cost
            if fee <= self.energy:
                return True
        return False

    def resolve(self, card, target, chosen, paid):
        cid, rule, level = card.id, card.rule, card.level
        targets = [target] if target is not None else self.living()
        if "strength" in rule or rule.get("double"):
            self.gain_strength(
                self.strength if rule.get("double") else rule["strength"][level],
                temporary=(cid == "Flex"),
            )
        if "spot" in rule:
            if self.enemies[target].hits:
                self.gain_strength(rule["spot"][level])
            else:
                self.trace.append("目标没有攻击意图，无法获得力量")
        if "loss" in rule and cid != "Hemokinesis":
            self.pay_hp(rule["loss"])
            if self.hp <= 0:
                return
        if "energy" in rule:
            self.gain_energy(rule["energy"][level])
        if "buff" in rule:
            self.activate(card)
        if cid == "Power Through":
            for _ in range(2):
                self.add_card(Card(0, "Wound", -2, 0))
            if "Evolve" not in self.buffs and "Fire Breathing" not in self.buffs:
                self.setup -= 28
            self.trace.append("加入两张伤口")
        if cid == "Entrench":
            self.gain_block(self.block)
        if "block" in rule:
            value = max(0, rule["block"][level] + self.state.dexterity)
            if self.state.frail:
                value = value * 3 // 4
            if cid == "Second Wind":
                self.exhaust_group(block=value)
            else:
                self.gain_block(value)
        if "choose" in rule:
            self.select(card, chosen)
        if card.kind == "attack":
            self.attack(card, targets, paid)
            if not self.hp:
                return
        for effect in ("weak", "vulnerable", "disarm"):
            if effect in rule:
                for i in targets:
                    if self.enemies[i].hp:
                        self.debuff(i, effect, rule[effect][level])
        if cid == "Dropkick" and self.enemies[target].vulnerable:
            self.gain_energy(1)
            self.draw(1)
        if "draw" in rule:
            self.draw(rule["draw"][level])
        if cid == "Battle Trance":
            self.buffs["No Draw"] = 1
            self.trace.append("本回合不能再抽牌")
        if cid == "Warcry" and self.hand:
            if not self.suppress_info:
                self.wait("将一张手牌放回牌堆顶")
                if self.info_draws > 0:
                    self.info_draws -= 1
                self.info_bonus += 18 + 8 * min(self.energy, 4)
        if cid == "Headbutt" and self.discard_count != 0:
            if not self.suppress_info:
                self.wait("选择弃牌放回牌堆顶")
                self.info_bonus += 28 if self._has_playable_draw() else 12
        if cid == "Havoc":
            if self.draw_count == self.discard_count == 0:
                self.trace.append("没有牌堆顶牌")
            elif not self.suppress_info:
                self.wait("打出并消耗未知顶牌")
                self.info_bonus += 62 + 6 * min(self.energy, 4)
        if cid == "Infernal Blade":
            if not self.suppress_info:
                self.wait("生成本回合零费的随机攻击")
                self.info_bonus += 75 + 6 * min(self.energy, 4)
        if cid == "Exhume":
            if self.exhume_count == 0:
                self.trace.append("消耗堆没有可取回的牌")
            elif not self.suppress_info:
                self.wait("在消耗堆选择取回的牌")
                self.info_bonus += 45 + 12 * min(self.energy, 4)
        if cid == "Rampage":
            growth = rule["growth"][level]
            self.setup += 4 * growth
            self.trace.append(f"这张暴走下次伤害 +{growth}")
        if "shuffle" in rule:
            self.trace.append(f"将{rule['shuffle']}洗入抽牌堆")
            if "Evolve" not in self.buffs and "Fire Breathing" not in self.buffs:
                self.setup -= 22 if rule["shuffle"] == "伤口" else 14
            if self.draw_count is not None:
                self.draw_count += 1
        if cid in {"Anger", "Immolate"}:
            self.trace.append("弃牌堆加入" + ("愤怒副本" if cid == "Anger" else "灼伤"))
            if (
                cid == "Immolate"
                and "Evolve" not in self.buffs
                and "Fire Breathing" not in self.buffs
            ):
                self.setup -= 24
            if self.discard_count is not None:
                self.discard_count += 1
        if card.kind == "attack" and "Rage" in self.buffs:
            self.gain_block(self.buffs["Rage"])

    def play(self, card, target, choice, paid):
        self.energy -= paid
        self.hand.remove(card)
        chosen = next((c for c in self.hand if c.slot == choice), None)
        twice = card.kind == "attack" and self.buffs.get("Double Tap", 0) > 0
        if twice:
            self.buffs["Double Tap"] -= 1
        self.resolve(card, target, chosen, paid)
        self.resolve_block_triggers()
        if twice and self.hp > 0 and self.living():
            if self.pending or (target is not None and not self.enemies[target].hp):
                self.wait("双发的第二次结算", opaque=True)
            else:
                self.trace.append("双发")
                self.resolve(card, target, None, paid)
        if rule_exhausts(card, self.buffs):
            self.trace.append("消耗")
            self.exhaust(card)
        elif card.kind != "power" and self.discard_count is not None:
            self.discard_count += 1
        self.resolve_block_triggers()
        if not self.living() and self.hp > 0:
            # A deterministic kill ends combat before a subsequent draw matters.
            self.pending.clear()
            self.opaque = False
            self.info_draws = 0
            self.info_bonus = 0
        return self.freeze()

    def end_turn(self):
        if self.hp <= 0 or not self.living():
            return 0
        if "Metallicize" in self.buffs:
            self.gain_block(self.buffs["Metallicize"])
        if "Combust" in self.buffs and self.living():
            self.pay_hp(self.buffs["combust_cost"])
            if not self.hp:
                return 0
            for i in self.living():
                self.deal(i, self.buffs["Combust"])
        burn = 0
        for c in self.hand:
            if c.rule.get("ethereal"):
                self.exhaust(c, ending=True)
            if "burn" in c.rule:
                burn += c.rule["burn"][c.level]
        self.resolve_block_triggers()
        if not self.living():
            return 0
        incoming = burn
        retaliation = self.buffs.get("Flame Barrier", 0)
        for i in self.living():
            e = self.enemies[i]
            for _ in range(e.hits):
                incoming += e.incoming // e.hits
                if retaliation:
                    self.deal(i, retaliation)
                    if not self.enemies[i].hp:
                        break
        return incoming


def rule_exhausts(card, buffs):
    return (
        card.rule.get("exhaust")
        or (card.rule.get("exhaust_base") and not card.level)
        or (card.kind == "skill" and "Corruption" in buffs)
    )
