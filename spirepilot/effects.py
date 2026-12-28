"""Resolve one play on a private copy. Freeze only observable, repeatable state."""

from dataclasses import replace

from .model import Card, Orb, Potion, State, attack_damage, intent_damage
from .potions import POTIONS, retention_cost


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
            c.kind in {"other", "status"} or (c.level and c.id != "Searing Blow")
        ):
            continue
        options.append(c.slot)
    return options


HIGH_VALUE_CARDS = {
    # Ironclad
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
    # Silent
    "Neutralize",
    "Footwork",
    "After Image",
    "Wraith Form v2",
    "Catalyst",
    "Corpse Explosion",
    "Adrenaline",
    "Blade Dance",
    "Accuracy",
    "Noxious Fumes",
    "Leg Sweep",
    "Malaise",
    "Burst",
    "Night Terror",
    "Well Laid Plans",
    "Acrobatics",
    "Backflip",
    "Calculated Gamble",
    "PiercingWail",
    "Terror",
    "Glass Knife",
    "Dash",
    "Predator",
    "Skewer",
    "Bouncing Flask",
    "Crippling Poison",
    "Deadly Poison",
    # Defect
    "Defragment",
    "Biased Cognition",
    "Electrodynamics",
    "Echo Form",
    "Glacier",
    "Coolheaded",
    "Seek",
    "Fission",
    "Capacitor",
    "Loop",
    "Core Surge",
    "Self Repair",
    "Buffer",
    "All For One",
    "Undo",
    "Ball Lightning",
    "Cold Snap",
    "Sunder",
    "Hyperbeam",
    "Hologram",
    "Genetic Algorithm",
    # Watcher
    "Eruption",
    "Vigilance",
    "Tantrum",
    "Adaptation",
    "MentalFortress",
    "TalkToTheHand",
    "Wallop",
    "FearNoEvil",
    "InnerPeace",
    "EmptyMind",
    "EmptyFist",
    "Halt",
    "CutThroughFate",
    "Vault",
    "Scrawl",
    "LessonLearned",
    "Blasphemy",
    "Omniscience",
    "Meditate",
    "ThirdEye",
    "WheelKick",
    "Ragnarok",
    # Colorless
    "Apotheosis",
    "Ghostly",
    "Dark Shackles",
    "HandOfGreed",
    "Master of Strategy",
    "Panacea",
    "PanicButton",
    "RitualDagger",
    "Secret Technique",
    "Secret Weapon",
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
    "Acrobatics",
    "Adrenaline",
    "Backflip",
    "Calculated Gamble",
    "Dagger Throw",
    "Escape Plan",
    "Expertise",
    "Prepared",
    "Quick Slash",
    "Coolheaded",
    "Compile Driver",
    "FTL",
    "Skim",
    "Steam Power",
    "Sweeping Beam",
    "Seek",
    "Reboot",
    "Fission",
    "Scrape",
    "CutThroughFate",
    "EmptyMind",
    "InnerPeace",
    "Sanctity",
    "Scrawl",
    "WheelKick",
    "Insight",
    "Deep Breath",
    "Finesse",
    "Flash of Steel",
    "Impatience",
    "Master of Strategy",
    "Secret Technique",
    "Secret Weapon",
    "Thinking Ahead",
    "Violence",
}


def _upgrade_value(card: Card) -> int:
    if card.rule.get("cheaper") and card.cost > 0:
        return 38
    if card.id in {"Bash", "Eruption"}:
        return 34
    if card.kind == "power" or card.id in HIGH_VALUE_CARDS:
        return 30
    if card.id not in {
        "Strike_R",
        "Defend_R",
        "Strike_G",
        "Defend_G",
        "Strike_B",
        "Defend_B",
        "Strike_P",
        "Defend_P",
    }:
        return 22
    return 14


def _exhaust_value(card: Card) -> int:
    cid = card.id
    if cid in {"Burn", "Decay", "Pain", "Regret", "Normality"}:
        return 42
    if cid in {"Wound", "Doubt", "Shame"}:
        return 35
    if cid == "Slimed":
        return 30
    if cid in {"Dazed", "AscendersBane", "Clumsy"}:
        return 12
    if card.kind in {"other", "status"}:
        return 35
    if cid == "Sentinel":
        return 0
    if cid in {
        "Strike_R",
        "Defend_R",
        "Strike_G",
        "Defend_G",
        "Strike_B",
        "Defend_B",
        "Strike_P",
        "Defend_P",
    }:
        return 14 if not card.upgrades else 8
    if card.kind == "power":
        return -55
    if cid in HIGH_VALUE_CARDS or card.upgrades:
        return -38
    return -24


def _discard_value(card: Card) -> int:
    cid = card.id
    if cid in {"Tactician", "Reflex"}:
        return 48
    if cid in {"Burn", "Decay", "Pain", "Regret", "Normality", "Wound", "Doubt", "Shame"}:
        return 34
    if cid in {"Dazed", "AscendersBane", "Clumsy", "Slimed"}:
        return 20
    if cid in {
        "Strike_R",
        "Defend_R",
        "Strike_G",
        "Defend_G",
        "Strike_B",
        "Defend_B",
        "Strike_P",
        "Defend_P",
    }:
        return 10
    if card.kind == "power" or cid in HIGH_VALUE_CARDS:
        return -18
    return -4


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
        self.dexterity = state.dexterity
        self.flex = state.flex
        self.vulnerable = state.vulnerable
        self.buffs = dict(state.buffs)
        self.relics = list(state.relics)
        self.strikes = state.strike_count
        self.draw_count = state.draw_count
        self.discard_count = state.discard_count
        self.exhume_count = state.exhume_count
        self.cards_played = state.cards_played
        self.red_skull_active = state.red_skull_active
        self.clay_triggers = state.clay_triggers
        self.potions = list(state.potions)
        self.potion_cost = state.potion_cost
        self.setup = state.setup
        self.max_hp_gain = state.max_hp_gain
        self.time_warp_ended = state.time_warp_ended
        self.attacks_played = state.attacks_played
        self.discarded_this_turn = state.discarded_this_turn
        self.kite_used = state.kite_used
        self.orbs = list(state.orbs)
        self.orb_slots = state.orb_slots
        self.focus = state.focus
        self.frost_channeled = state.frost_channeled
        self.lightning_channeled = state.lightning_channeled
        self.echo_used = state.echo_used
        self.stance = state.stance
        self.mantra_gained = state.mantra_gained
        self.last_card_type = state.last_card_type
        self.vaulted = state.vaulted
        self.turn_ended = state.turn_ended
        self.escaped = state.escaped
        self.panache_damage = state.panache_damage
        self.the_bombs = list(state.the_bombs)
        self.pending = list(state.pending)
        self.opaque = state.opaque
        self.info_draws = state.info_draws
        self.info_bonus = state.info_bonus
        self.trace = []
        self.damage = 0
        self.block_triggers = 0
        self.mode_shifts = set()

    def has_relic(self, rid: str) -> bool:
        return any(name == rid for name, _ in self.relics)

    def _bump_relic(self, rid: str, target: int) -> bool:
        for i, (name, count) in enumerate(self.relics):
            if name == rid:
                nxt = (0 if count < 0 else count) + 1
                if nxt >= target:
                    self.relics[i] = (name, 0)
                    return True
                self.relics[i] = (name, nxt)
                return False
        return False

    def _set_relic_counter(self, rid: str, value: int):
        for i, (name, _) in enumerate(self.relics):
            if name == rid:
                self.relics[i] = (name, value)
                return

    def freeze(self):
        return replace(
            self.state,
            hp=self.hp,
            max_hp=self.maximum,
            energy=self.energy,
            block=self.block,
            strength=self.strength,
            dexterity=self.dexterity,
            flex=self.flex,
            vulnerable=self.vulnerable,
            buffs=tuple(sorted(self.buffs.items())),
            hand=tuple(self.hand),
            enemies=tuple(self.enemies),
            relics=tuple(self.relics),
            strike_count=self.strikes,
            draw_count=self.draw_count,
            discard_count=self.discard_count,
            exhume_count=self.exhume_count,
            cards_played=self.cards_played,
            red_skull_active=self.red_skull_active,
            clay_triggers=self.clay_triggers,
            potions=tuple(self.potions),
            potion_cost=self.potion_cost,
            pending=tuple(self.pending),
            opaque=self.opaque,
            info_draws=self.info_draws,
            info_bonus=self.info_bonus,
            setup=self.setup,
            max_hp_gain=self.max_hp_gain,
            time_warp_ended=self.time_warp_ended,
            attacks_played=self.attacks_played,
            discarded_this_turn=self.discarded_this_turn,
            kite_used=self.kite_used,
            orbs=tuple(self.orbs),
            orb_slots=self.orb_slots,
            focus=self.focus,
            frost_channeled=self.frost_channeled,
            lightning_channeled=self.lightning_channeled,
            echo_used=self.echo_used,
            stance=self.stance,
            mantra_gained=self.mantra_gained,
            last_card_type=self.last_card_type,
            vaulted=self.vaulted,
            turn_ended=self.turn_ended,
            escaped=self.escaped,
            panache_damage=self.panache_damage,
            the_bombs=tuple(self.the_bombs),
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
        if temporary and self.strength > old:
            if self.buffs.get("Artifact", 0) > 0:
                self._consume_player_artifact("回合末失去力量")
            else:
                self.flex += self.strength - old
        self.trace.append(f"力量 {old} → {self.strength}")

    def gain_dexterity(self, amount, *, temporary=False):
        old = self.dexterity
        self.dexterity = min(999, max(-999, old + amount))
        if temporary and self.dexterity > old:
            if self.buffs.get("Artifact", 0) > 0:
                self._consume_player_artifact("回合末失去敏捷")
            else:
                self.buffs["DexLoss"] = self.buffs.get("DexLoss", 0) + (
                    self.dexterity - old
                )
        self.trace.append(f"敏捷 {old} → {self.dexterity}")

    def _consume_player_artifact(self, label):
        left = self.buffs.get("Artifact", 0) - 1
        if left > 0:
            self.buffs["Artifact"] = left
        else:
            self.buffs.pop("Artifact", None)
        self.trace.append(f"人工制品抵消{label}")

    def gain_energy(self, amount):
        self.energy = min(99, self.energy + amount)
        self.trace.append(f"能量 +{amount}")

    def change_stance(self, new_stance: str):
        if new_stance == self.stance:
            return
        if "CannotChangeStancePower" in self.buffs:
            self.trace.append("当前无法切换姿态")
            return
        old = self.stance
        self.stance = new_stance
        label = {"Neutral": "无姿态", "Calm": "平静", "Wrath": "愤怒", "Divinity": "神格"}[new_stance]
        self.trace.append(f"切换姿态 → {label}")
        if old == "Calm":
            gain = 3 if self.has_relic("VioletLotus") else 2
            self.gain_energy(gain)
        if new_stance == "Divinity":
            self.gain_energy(3)
        if self.buffs.get("Controlled", 0) > 0:
            self.gain_block(self.buffs["Controlled"])
        if new_stance == "Wrath" and self.buffs.get("Adaptation", 0) > 0:
            self.draw(self.buffs["Adaptation"])
        if old == "Wrath" or new_stance == "Wrath":
            for i in self.living():
                self.refresh_intent(i)

    def gain_mantra(self, amount: int):
        if amount <= 0:
            return
        self.mantra_gained += amount
        total = self.buffs.get("Mantra", 0) + amount
        self.trace.append(f"真言 +{amount}")
        if total >= 10:
            rem = total % 10
            if rem > 0:
                self.buffs["Mantra"] = rem
            else:
                self.buffs.pop("Mantra", None)
            self.change_stance("Divinity")
        else:
            self.buffs["Mantra"] = total

    def scry(self, amount: int):
        if amount <= 0:
            return
        if self.has_relic("GoldenEye"):
            amount += 2
        if self.buffs.get("Nirvana", 0) > 0:
            self.gain_block(self.buffs["Nirvana"])
        if self.draw_count == 0:
            self.trace.append("抽牌堆为空，预见无牌可看")
            return
        if not self.suppress_info:
            self.wait(f"预见 {amount} 张")
            self.info_bonus += 24 + 8 * min(amount, 4)

    def _make_orb(self, kind: str, *, dark_evoke: int | None = None) -> Orb:
        if kind == "Lightning":
            return Orb("Lightning", max(0, 8 + self.focus), max(0, 3 + self.focus))
        if kind == "Frost":
            return Orb("Frost", max(0, 5 + self.focus), max(0, 2 + self.focus))
        if kind == "Dark":
            evoke = 6 if dark_evoke is None else dark_evoke
            return Orb("Dark", evoke, max(0, 6 + self.focus))
        return Orb("Plasma", 2, 1)

    def _refresh_orbs(self):
        updated = []
        for orb in self.orbs:
            if orb.kind == "Dark":
                updated.append(self._make_orb("Dark", dark_evoke=orb.evoke))
            else:
                updated.append(self._make_orb(orb.kind))
        self.orbs = updated

    def gain_focus(self, amount: int):
        if amount == 0:
            return
        if amount < 0 and self.buffs.get("Artifact", 0) > 0:
            self._consume_player_artifact("失去集中")
            return
        old = self.focus
        self.focus = min(999, max(-999, old + amount))
        self._refresh_orbs()
        self.trace.append(f"集中 {old} → {self.focus}")

    def gain_orb_slots(self, delta: int):
        if delta == 0:
            return
        old = self.orb_slots
        self.orb_slots = min(10, max(0, old + delta))
        if len(self.orbs) > self.orb_slots:
            self.orbs = self.orbs[: self.orb_slots]
        self.trace.append(f"充能球栏位 {old} → {self.orb_slots}")

    def _orb_damage(self, i: int, base: int) -> int:
        if base <= 0:
            return 0
        return base * 3 // 2 if self.enemies[i].lockon > 0 else base

    def _fire_lightning(self, amount: int, *, end_of_turn: bool = False):
        living = self.living()
        if not living or amount <= 0:
            return
        if "Electro" in self.buffs:
            for i in living:
                self.deal(i, self._orb_damage(i, amount), normal=False)
            self.trace.append(f"闪电全体 {amount} 伤害")
            return
        if len(living) == 1:
            dmg = self._orb_damage(living[0], amount)
            self.deal(living[0], dmg, normal=False)
            self.trace.append(f"闪电 {dmg} 伤害")
            return
        locked = [i for i in living if self.enemies[i].lockon > 0]
        if len(locked) == 1:
            dmg = self._orb_damage(locked[0], amount)
            self.deal(locked[0], dmg, normal=False)
            self.trace.append(f"闪电锁定 {dmg} 伤害")
            return
        if end_of_turn:
            self.setup += amount * 8
        elif self.suppress_info:
            self.setup += amount * 8
        else:
            self.info_bonus += amount * 14
            self.wait(f"闪电充能球随机目标 {amount} 伤害", opaque=False)

    def _trigger_orb_passive(self, idx: int, *, end_of_turn: bool = False):
        if idx >= len(self.orbs):
            return
        orb = self.orbs[idx]
        if orb.kind == "Lightning":
            self._fire_lightning(orb.passive, end_of_turn=end_of_turn)
        elif orb.kind == "Frost":
            if "NoBlockPower" not in self.buffs and orb.passive > 0:
                self.gain_block(orb.passive)
        elif orb.kind == "Dark":
            self.orbs[idx] = replace(orb, evoke=orb.evoke + orb.passive)

    def evoke_orb(self, times: int = 1, *, remove: bool = True):
        if not self.orbs or times <= 0:
            self.trace.append("没有充能球可激发")
            return None
        orb = self.orbs[0]
        for _ in range(times):
            if orb.kind == "Lightning":
                self._fire_lightning(orb.evoke, end_of_turn=False)
            elif orb.kind == "Frost":
                if "NoBlockPower" in self.buffs:
                    self.trace.append("无法获得格挡")
                else:
                    self.gain_block(orb.evoke)
            elif orb.kind == "Dark":
                living = self.living()
                if living:
                    min_hp = min(self.enemies[i].hp for i in living)
                    lowest = [i for i in living if self.enemies[i].hp == min_hp]
                    if len(lowest) == 1:
                        dmg = self._orb_damage(lowest[0], orb.evoke)
                        self.deal(lowest[0], dmg, normal=False)
                        self.trace.append(f"黑暗激发对最低血敌人造成 {dmg} 伤害")
                    else:
                        self.wait(
                            f"黑暗充能球在并列最低血敌人中随机造成 {orb.evoke} 伤害",
                            opaque=True,
                        )
            elif orb.kind == "Plasma":
                self.gain_energy(orb.evoke)
        if remove and self.orbs:
            self.orbs.pop(0)
        return orb

    def channel_orb(self, kind: str, *, dark_evoke: int | None = None):
        if self.orb_slots <= 0:
            self.trace.append("没有充能球栏位，无法生成")
            return
        if len(self.orbs) >= self.orb_slots:
            self.evoke_orb(1, remove=True)
        self.orbs.append(self._make_orb(kind, dark_evoke=dark_evoke))
        if kind == "Frost":
            self.frost_channeled += 1
        elif kind == "Lightning":
            self.lightning_channeled += 1
        label = {"Lightning": "闪电", "Frost": "冰霜", "Dark": "黑暗", "Plasma": "等离子"}[kind]
        self.trace.append(f"生成 1 个{label}球")

    def _sync_red_skull(self):
        if not self.has_relic("Red Skull") or self.hp <= 0:
            return
        bloodied = self.hp <= self.maximum // 2
        if bloodied and not self.red_skull_active:
            self.red_skull_active = True
            self.trace.append("红头骨触发")
            self.gain_strength(3)
        elif not bloodied and self.red_skull_active:
            self.red_skull_active = False
            self.trace.append("红头骨失效")
            self.gain_strength(-3)

    def _on_hp_lost(self, amount, *, from_card):
        if amount <= 0:
            return
        if from_card and self.buffs.get("Rupture"):
            self.gain_strength(self.buffs["Rupture"])
        if self.has_relic("Self Forming Clay"):
            self.clay_triggers += 1
        self.hand = [
            replace(c, cost=max(0, c.cost - 1))
            if c.id == "Blood for Blood"
            else (
                replace(c, cost=c.cost + 1)
                if c.id == "Masterful Stab"
                else c
            )
            for c in self.hand
        ]
        self._sync_red_skull()

    def pay_hp(self, amount):
        if amount <= 0:
            return
        if self.has_relic("TungstenRod"):
            amount = max(0, amount - 1)
        if amount <= 0:
            self.trace.append("钨合金棍抵消 1 点掉血")
            return
        if self.buffs.get("Buffer", 0) > 0:
            left = self.buffs["Buffer"] - 1
            if left > 0:
                self.buffs["Buffer"] = left
            else:
                self.buffs.pop("Buffer", None)
            self.trace.append("缓冲抵消本次掉血")
            return
        self.hp = max(0, self.hp - amount)
        self.trace.append(f"失去 {amount} 生命")
        self._on_hp_lost(amount, from_card=True)

    def take_damage(self, amount, label="", *, thorns=True):
        """Blockable damage during the turn (e.g. Beat of Death, Sharp Hide, Thorns)."""
        if amount <= 0:
            return
        absorbed = min(self.block, amount)
        self.block -= absorbed
        unblocked = amount - absorbed
        if unblocked > 0:
            if self.buffs.get("IntangiblePlayer", 0) > 0:
                unblocked = min(unblocked, 1)
            if not thorns and self.has_relic("Torii") and 2 <= unblocked <= 5:
                unblocked = 1
            if self.has_relic("TungstenRod"):
                unblocked = max(0, unblocked - 1)
            if unblocked == 0:
                self.trace.append("钨合金棍免除伤害")
                return
            if self.buffs.get("Buffer", 0) > 0:
                left = self.buffs["Buffer"] - 1
                if left > 0:
                    self.buffs["Buffer"] = left
                else:
                    self.buffs.pop("Buffer", None)
                self.trace.append("缓冲免除伤害")
                return
            self.hp = max(0, self.hp - unblocked)
            prefix = f"{label} " if label else ""
            self.trace.append(f"{prefix}受到 {unblocked} 伤害")
            self._on_hp_lost(unblocked, from_card=False)
        elif label:
            self.trace.append(f"格挡吸收 {label} {absorbed} 伤害")

    def heal_hp(self, amount):
        if self.has_relic("Mark of the Bloom"):
            return 0
        heal = min(self.maximum - self.hp, max(0, amount))
        if heal > 0:
            self.hp += heal
            self.trace.append(f"回复 {heal} 生命")
            self._sync_red_skull()
        return heal

    def apply_player_vulnerable(self, amount):
        if self.buffs.get("Artifact", 0) > 0:
            self._consume_player_artifact("自身易伤")
            return
        already = self.vulnerable
        self.vulnerable = True
        self.trace.append(f"自身易伤 {amount}")
        if not already:
            for i in self.living():
                self.refresh_intent(i)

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

    def _trigger_mode_shift(self, i):
        e = self.enemies[i]
        if not e.hp or i not in self.mode_shifts:
            return
        self.mode_shifts.discard(i)
        self.enemies[i] = replace(
            e,
            mode_shift=0,
            block=min(999, e.block + 20),
            incoming=0,
            hits=0,
            attack=0,
            ambiguous=False,
            intent="BUFF",
        )
        self.trace.append(f"{e.name} 触发模式转换，取消攻击并获得 20 格挡")

    def _face_target_if_surrounded(self, target):
        """Targeting a BackAttack enemy while Surrounded turns the player to face it."""
        if (
            target is None
            or "Surrounded" not in self.buffs
            or not self.enemies[target].hp
            or not self.enemies[target].back_attack
        ):
            return
        living = self.living()
        if len(living) < 2:
            return
        self.enemies[target] = replace(self.enemies[target], back_attack=False)
        for j in living:
            if j != target:
                self.enemies[j] = replace(self.enemies[j], back_attack=True)
        for j in living:
            self.refresh_intent(j)
        self.trace.append(f"转身面向 {self.enemies[target].name}，解除其后方攻击加成")

    def _on_enemy_killed(self, i, e):
        if e.unawakened:
            # Awakened One phase 1 transitions to phase 2 instead of ending combat.
            self.setup += 300
            self.trace.append(f"{e.name} 一阶段击败，即将觉醒进入二阶段")
            return
        # Spire Shield / Spire Spear death clears Surrounded and BackAttack on the survivor.
        if "Surrounded" in self.buffs and len(self.living()) <= 1:
            self.buffs.pop("Surrounded", None)
            for j in self.living():
                if self.enemies[j].back_attack:
                    self.enemies[j] = replace(self.enemies[j], back_attack=False)
                    self.refresh_intent(j)
            self.trace.append("夹击与后方攻击已解除")
        if self.has_relic("Gremlin Horn") and self.living():
            self.trace.append("地精之角触发")
            self.gain_energy(1)
            self.draw(1)
        # Fungi Beast Spore Cloud applies Vulnerable on death if battle continues.
        if e.spore_cloud and self.living():
            self.trace.append(f"{e.name} 孢子云触发")
            self.apply_player_vulnerable(e.spore_cloud)
        # Corpse Explosion deals max_hp * stacks AoE damage to remaining enemies.
        if e.corpse_explosion > 0 and e.max_hp > 0:
            boom = e.max_hp * e.corpse_explosion
            others = [j for j in self.living() if j != i]
            if others:
                self.trace.append(f"{e.name} 尸爆造成全体 {boom} 伤害")
                for j in others:
                    self.deal(j, boom, normal=False)

    def lose_enemy_hp(self, i, amount, label=""):
        """Direct HP loss bypassing Block (Poison tick, Choked, Mark)."""
        e = self.enemies[i]
        if not e.hp or amount <= 0:
            return 0
        if e.intangible > 0 and amount > 1:
            amount = 1
        if e.invincible is not None:
            amount = min(amount, e.invincible)
        lost = min(e.hp, amount)
        new_hp = e.hp - lost
        new_inv = (
            max(0, e.invincible - lost) if e.invincible is not None else None
        )
        self.enemies[i] = replace(e, hp=new_hp, invincible=new_inv)
        if label:
            self.trace.append(f"{e.name} {label}失去 {lost} 生命")
        if new_hp == 0:
            self._on_enemy_killed(i, e)
        return lost

    def apply_poison(self, i, amount):
        e = self.enemies[i]
        if not e.hp or amount <= 0:
            return
        if self.has_relic("Snake Skull"):
            amount += 1
        if e.artifact:
            self.enemies[i] = replace(e, artifact=e.artifact - 1, stripped=e.stripped + 1)
            self.trace.append(f"{e.name} 的人工制品抵消中毒")
            return
        self.enemies[i] = replace(e, poison=e.poison + amount)
        self.trace.append(f"{e.name} 中毒 +{amount}")
        if self.buffs.get("Sadistic", 0) > 0:
            sad = self.buffs["Sadistic"]
            self.deal(i, sad, normal=False)
            self.trace.append(f"残虐天性 {sad} 伤害")

    def discard_card(self, card, *, from_hand=True):
        if from_hand and card in self.hand:
            self.hand.remove(card)
            self.setup += _discard_value(card)
        if self.discard_count is not None:
            self.discard_count += 1
        self.discarded_this_turn += 1
        self.hand = [
            replace(c, cost=max(0, c.cost - 1)) if c.id == "Eviscerate" else c
            for c in self.hand
        ]
        if self.has_relic("HoveringKite") and not self.kite_used:
            self.kite_used = True
            self.trace.append("悬浮风筝触发")
            self.gain_energy(1)
        if self.has_relic("Tough Bandages"):
            self.trace.append("结实绷带 +3 格挡")
            self.gain_block(3)
        if self.has_relic("Tingsha"):
            living = self.living()
            if len(living) == 1:
                self.deal(living[0], 3, normal=False)
                self.trace.append("铜钹 3 伤害")
            elif len(living) > 1:
                self.wait("铜钹随机目标 3 伤害", opaque=True)
        if "on_discard_draw" in card.rule:
            self.trace.append(f"弃置{card.name}触发抽牌")
            self.draw(card.rule["on_discard_draw"][card.level])
        if "on_discard_energy" in card.rule:
            self.trace.append(f"弃置{card.name}触发能量")
            self.gain_energy(card.rule["on_discard_energy"][card.level])

    def deal(self, i, amount, normal=False, *, defer_shift=False):
        """Damage after attack modifiers. Thorns and powers never trigger Curl Up/Angry."""
        e = self.enemies[i]
        if not e.hp:
            return 0
        if normal and e.flight > 0:
            amount = amount // 2
        if e.intangible > 0 and amount > 1:
            amount = 1
        unblocked = max(0, amount - e.block)
        if normal and 1 <= unblocked <= 4 and self.has_relic("Boot"):
            unblocked = 5
        if e.invincible is not None:
            unblocked = min(unblocked, e.invincible)
        lost = min(e.hp, unblocked)
        new_hp = e.hp - lost
        new_block = max(0, e.block - amount)
        new_inv = (
            max(0, e.invincible - lost) if e.invincible is not None else None
        )
        updated = replace(e, hp=new_hp, block=new_block, invincible=new_inv)
        self.enemies[i] = updated
        if normal:
            self.damage += amount
        # Flight counts down on every normal attack hit (even if blocked), grounding Byrd at 0.
        if normal and new_hp > 0 and updated.flight > 0:
            rem_flight = updated.flight - 1
            if rem_flight <= 0:
                updated = replace(
                    updated,
                    flight=0,
                    incoming=0,
                    hits=0,
                    attack=0,
                    ambiguous=False,
                    intent="STUN",
                )
                self.enemies[i] = updated
                self.trace.append(f"{updated.name} 失飞坠地，本回合眩晕")
            else:
                updated = replace(updated, flight=rem_flight)
                self.enemies[i] = updated
        # Enemy Thorns (Spiker) triggers on every normal attack hit.
        if normal and e.thorns > 0 and self.hp > 0:
            self.take_damage(e.thorns, f"{e.name} 荆棘")
        # Talk to the Hand (BlockReturnPower) grants block on every normal attack hit.
        if normal and e.block_return > 0 and self.hp > 0:
            if "NoBlockPower" not in self.buffs:
                self.gain_block(e.block_return)
        if lost <= 0:
            return 0
        if new_hp == 0:
            self._on_enemy_killed(i, e)
            return lost
        # Envenom applies Poison on unblocked attack damage.
        if normal and self.buffs.get("Envenom", 0) > 0:
            self.apply_poison(i, self.buffs["Envenom"])
            updated = self.enemies[i]
        # Surviving enemy hit reactions:
        # 1. Lagavulin wakes from SLEEP on HP loss and is stunned this turn.
        if updated.intent == "SLEEP":
            updated = replace(updated, intent="STUN", metallicize=0)
            self.enemies[i] = updated
            self.trace.append(f"{updated.name} 受伤害苏醒，本回合眩晕")
        # 2. Gremlin Warrior Angry gains Strength on unblocked attack damage.
        if normal and updated.angry:
            updated = replace(updated, attack=updated.attack + updated.angry)
            self.enemies[i] = updated
            self.trace.append(f"{updated.name} 狂怒，力量 +{updated.angry}")
            self.refresh_intent(i)
            updated = self.enemies[i]
        # 3. Malleable (Snake Plant, Writhing Mass) gains escalating block on unblocked attack damage.
        if normal and updated.malleable > 0:
            gained = updated.malleable
            updated = replace(
                updated,
                block=min(999, updated.block + gained),
                malleable=gained + 1,
            )
            self.enemies[i] = updated
            self.trace.append(f"{updated.name} 柔韧 +{gained} 格挡")
        # 4. Plated Armor (Shelled Parasite, Deca) loses 1 stack per unblocked attack damage hit.
        if normal and updated.plated_armor > 0:
            updated = replace(updated, plated_armor=updated.plated_armor - 1)
            self.enemies[i] = updated
        # 5. Shifting (Transient) loses Strength equal to HP lost this turn.
        if updated.shifting:
            updated = replace(updated, attack=max(0, updated.attack - lost))
            self.enemies[i] = updated
            self.refresh_intent(i)
            updated = self.enemies[i]
            self.trace.append(f"{updated.name} 衰减，攻击力 -{lost}")
        # 6. Compulsive / Reactive (Writhing Mass) randomly changes intent on attack hit.
        if normal and updated.compulsive:
            self.wait("扭曲团块受击后随机改变意图", opaque=True)
        # 7. Large Slime / Slime Boss splits when HP drops to <= 50% max HP.
        if (
            updated.split
            and updated.max_hp > 0
            and new_hp * 2 <= updated.max_hp
            and (updated.incoming > 0 or updated.intent != "UNKNOWN")
        ):
            updated = replace(
                updated,
                incoming=0,
                hits=0,
                attack=0,
                ambiguous=False,
                intent="UNKNOWN",
            )
            self.enemies[i] = updated
            self.trace.append(f"{updated.name} 生命降至半血以下，将触发分裂")
        # 8. The Guardian Mode Shift counts down on HP loss.
        if updated.mode_shift > 0:
            rem = updated.mode_shift - lost
            updated = replace(updated, mode_shift=max(0, rem))
            self.enemies[i] = updated
            if rem <= 0:
                self.mode_shifts.add(i)
                if not defer_shift:
                    self._trigger_mode_shift(i)
        return lost

    def curl(self, i):
        e = self.enemies[i]
        if e.hp and e.curl:
            self.enemies[i] = replace(e, block=min(999, e.block + e.curl), curl=0)
            self.trace.append(f"蜷身 +{e.curl} 格挡")

    def gain_block(self, amount):
        self.block = min(999, self.block + amount)
        self.trace.append(f"格挡 {self.block}")
        if amount > 0:
            if "Juggernaut" in self.buffs:
                self.block_triggers += 1
            if self.buffs.get("WaveOfTheHandPower", 0) > 0:
                weak_amt = self.buffs["WaveOfTheHandPower"]
                for i in self.living():
                    self.debuff(i, "weak", weak_amt)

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
        if self.has_relic("Charon's Ashes"):
            living = self.living()
            if living:
                for i in living:
                    self.deal(i, 3)
                self.trace.append("卡戎之灰全体 3 伤害")
        if not ending and "Dark Embrace" in self.buffs:
            self.draw(self.buffs["Dark Embrace"])
        if not ending and self.has_relic("Dead Branch") and self.living():
            if not self.suppress_info:
                self.wait("枯木树枝生成随机牌")
                self.info_bonus += 35 + 8 * min(self.energy, 3)

    def refresh_intent(self, i):
        e = self.enemies[i]
        if not e.hits:
            return
        if e.ambiguous:
            self.wait("面板取整后无法唯一还原敌方伤害", opaque=True)
            return
        hit = intent_damage(
            e.attack,
            e.weak,
            self.vulnerable,
            self.has_relic("Odd Mushroom"),
            self.has_relic("Paper Crane"),
            self.stance == "Wrath",
            e.back_attack,
        )
        self.enemies[i] = replace(e, incoming=hit * e.hits)

    def debuff(self, i, kind, amount):
        e = self.enemies[i]
        if not e.hp:
            return
        label = {
            "weak": "虚弱",
            "vulnerable": "易伤",
            "disarm": "力量降低",
            "temp_disarm": "本回合力量降低",
            "choke": "勒脖",
            "corpse_explosion": "尸爆",
            "lockon": "跟踪锁定",
            "block_return": "以手拒之",
            "mark": "印记",
        }[kind]
        if e.artifact:
            self.enemies[i] = replace(e, artifact=e.artifact - 1, stripped=e.stripped + 1)
            self.trace.append(f"{e.name} 的人工制品抵消{label}")
            return
        self.trace.append(f"{label} {amount}")
        if kind == "vulnerable":
            self.enemies[i] = replace(e, vulnerable=e.vulnerable + amount)
            if self.has_relic("Champion Belt"):
                self.trace.append("冠军腰带附加虚弱")
                self.debuff(i, "weak", 1)
        elif kind == "weak":
            self.enemies[i] = replace(e, weak=e.weak + amount)
            if not e.weak:
                self.refresh_intent(i)
        elif kind == "disarm":
            self.enemies[i] = replace(
                e, attack=max(0, e.attack - amount), disarmed=e.disarmed + amount
            )
            self.refresh_intent(i)
        elif kind == "temp_disarm":
            self.enemies[i] = replace(e, attack=max(0, e.attack - amount))
            self.refresh_intent(i)
        elif kind == "choke":
            self.enemies[i] = replace(e, choked=e.choked + amount)
        elif kind == "corpse_explosion":
            self.enemies[i] = replace(e, corpse_explosion=e.corpse_explosion + amount)
        elif kind == "lockon":
            self.enemies[i] = replace(e, lockon=e.lockon + amount)
        elif kind == "block_return":
            self.enemies[i] = replace(e, block_return=e.block_return + amount)
        elif kind == "mark":
            self.enemies[i] = replace(e, mark=e.mark + amount)
        if self.buffs.get("Sadistic", 0) > 0 and self.enemies[i].hp > 0:
            sad = self.buffs["Sadistic"]
            self.deal(i, sad, normal=False)
            self.trace.append(f"残虐天性 {sad} 伤害")

    def add_card(self, card):
        if "MasterRealityPower" in self.buffs and card.upgrades == 0:
            card = replace(card, upgrades=1)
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
                if c.kind in {"other", "status"} or (c.level and c.id != "Searing Blow"):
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
                    else (28 if chosen.id not in {"Strike_R", "Strike_G"} else 18)
                )
                self.setup += n * per_copy
                self.trace.append(f"复制{chosen.name} × {n}")
        elif kind == "discard":
            if self.hand:
                target = chosen or self.hand[0]
                self.trace.append(f"弃置{target.name}")
                self.discard_card(target, from_hand=True)
            else:
                self.trace.append("没有其他手牌可弃置")
        elif kind == "setup":
            if self.hand:
                target = chosen or self.hand[0]
                self.hand.remove(target)
                if self.draw_count is not None:
                    self.draw_count += 1
                self.setup += 16 + 16 * max(0, target.cost)
                self.trace.append(f"将{target.name}置顶并变为零费")
            else:
                self.trace.append("没有其他手牌可部署")
        elif kind == "forethought":
            if self.hand:
                target = chosen or self.hand[0]
                self.hand.remove(target)
                if self.draw_count is not None:
                    self.draw_count += 1
                self.setup += 12 + 18 * max(0, target.cost)
                self.trace.append(f"将{target.name}置于抽牌堆底并变为零费")
            else:
                self.trace.append("没有其他手牌可预谋")
        elif kind == "nightmare":
            if self.hand:
                target = chosen or self.hand[0]
                self.buffs["Night Terror"] = self.buffs.get("Night Terror", 0) + 1
                val = (
                    42
                    if target.kind == "power" or target.id in HIGH_VALUE_CARDS
                    else (10 if target.id in {"Strike_G", "Defend_G", "Strike_R", "Defend_R"} else 24)
                )
                self.setup += 3 * val
                self.trace.append(f"下回合手牌加入 3 张{target.name}")
            else:
                self.trace.append("没有其他手牌可夜魇")
        elif kind == "recycle":
            if self.hand:
                target = chosen or self.hand[0]
                self.hand.remove(target)
                gained = (
                    self.energy
                    if target.rule.get("x_cost")
                    else max(0, target.cost)
                )
                self.trace.append(f"回收消耗{target.name}")
                self.exhaust(target, from_hand=True)
                if gained > 0:
                    self.gain_energy(gained)
            else:
                self.trace.append("没有其他手牌可回收")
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
        key = card.rule.get("buff_id", cid)
        amount = card.rule["buff"][card.level]
        if cid == "Wraith Form v2":
            intangible = card.rule["intangible"][card.level]
            self.buffs["IntangiblePlayer"] = (
                self.buffs.get("IntangiblePlayer", 0) + intangible
            )
            self.trace.append(f"无实体 +{intangible}")
            if self.buffs.get("Artifact", 0) > 0:
                self._consume_player_artifact("幽魂形态每回合降敏")
            else:
                self.buffs["Wraith Form v2"] = self.buffs.get("Wraith Form v2", 0) - 1
                self.trace.append("每回合末失去 1 敏捷")
            return
        if cid == "Biased Cognition":
            if self.buffs.get("Artifact", 0) > 0:
                self._consume_player_artifact("偏差认知每回合降集中")
            else:
                self.buffs["Bias"] = self.buffs.get("Bias", 0) + 1
                self.trace.append("每回合开始失去 1 点集中")
            return
        if cid == "Echo Form":
            self.buffs["Echo Form"] = self.buffs.get("Echo Form", 0) + amount
            self.echo_used = self.buffs["Echo Form"]
            self.trace.append("下回合起每回合首张牌打出两次")
            return
        self.buffs[key] = self.buffs.get(key, 0) + amount
        if cid == "Combust":
            self.buffs["combust_cost"] = self.buffs.get("combust_cost", 0) + 1
            self.trace.append(f"回合末失去 1 生命，群伤 {amount}")
        elif cid == "Berserk":
            self.setup -= 15 if card.level else 30
            self.apply_player_vulnerable(card.rule["self_vulnerable"][card.level])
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
        elif cid == "Burst":
            self.trace.append(f"接下来 {amount} 张技能打两次")
        elif cid == "Blur":
            self.trace.append("下回合保留格挡")
        elif cid == "Phantasmal Killer":
            self.trace.append("下回合攻击伤害翻倍")
        else:
            self.trace.append(f"{card.name} +{amount}")
        if "future" in card.rule:
            self.trace.append(card.rule["future"])

    def attack(self, card, targets, paid):
        rule = card.rule
        level = card.level
        base = self.block if rule.get("use_block") else card.base_damage
        if card.id == "Shiv":
            base += self.buffs.get("Accuracy", 0)
        if rule.get("strike") and self.has_relic("StrikeDummy"):
            base += 3
        if paid == 0 and self.has_relic("WristBlade"):
            base += 4
        hits = (
            paid + (2 if self.has_relic("Chemical X") else 0)
            if rule.get("x_cost")
            else rule.get("hits", (1, 1))[level]
        )
        if card.id == "Perfected Strike":
            if self.strikes is None:
                self.wait("缺少打击总数，需采集器 v0.2.2", opaque=True)
                return
            base += self.strikes * rule["per_strike"][level]
            self.trace.append(f"打击牌 {self.strikes} 张")
        elif card.id == "Fiend Fire":
            hits = len(self.hand)
        elif card.id == "Finisher":
            hits = self.attacks_played
        elif card.id == "Flechettes":
            hits = sum(1 for c in self.hand if c.kind == "skill")
        elif card.id == "Bane" and targets and self.enemies[targets[0]].poison > 0:
            hits = 2
        elif card.id == "Barrage":
            hits = len(self.orbs)
        elif card.id == "Thunder Strike":
            hits = self.lightning_channeled
        elif card.id == "Blizzard":
            if self.frost_channeled > 0:
                base = self.frost_channeled * rule["per_frost"][level]
            else:
                base = card.base_damage
        elif rule.get("bowling"):
            hits = len(self.living())
        elif rule.get("brilliance"):
            base += self.mantra_gained
        elif rule.get("expunger"):
            hits = max(1, card.magic)
        elif rule.get("mind_blast"):
            if self.draw_count is not None:
                base = self.draw_count
            else:
                base = card.base_damage
        if rule.get("strip_block") and targets:
            for i in targets:
                if self.enemies[i].block > 0:
                    self.enemies[i] = replace(self.enemies[i], block=0)
                    self.trace.append(f"熔化移除 {self.enemies[i].name} 全部格挡")
        vigor = self.buffs.pop("Vigor", 0)
        if vigor:
            self.trace.append(f"活力 +{vigor}")
        # Base damage is locked in before self-damage and exhaust actions resolve.
        raw = max(0, base + vigor + self.strength * rule.get("scaling", (1, 1))[level])
        pen_nib = self.buffs.get("Pen Nib", 0) > 0
        double_damage = self.buffs.get("Double Damage", 0) > 0
        paper_frog = self.has_relic("Paper Frog")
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
            hit = attack_damage(
                raw,
                self.state.weak,
                e.vulnerable,
                paper_frog,
                pen_nib,
                double_damage,
                self.stance,
            )
            if e.slow > 0:
                hit = hit * (10 + e.slow) // 10
            lost = count = 0
            for _ in range(hits):
                if not self.enemies[i].hp:
                    break
                lost += self.deal(i, hit, normal=True, defer_shift=True)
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
                        self._sync_red_skull()
                elif lost:
                    self.curl(i)
                    self._trigger_mode_shift(i)
            drained += lost
        if card.id == "Reaper":
            heal = self.heal_hp(drained)
            if not heal:
                self.trace.append("回复 0 生命")
        if rule.get("wallop") and drained > 0:
            if "NoBlockPower" not in self.buffs:
                self.gain_block(drained)
        if rule.get("lesson") and targets:
            for i in targets:
                if not self.enemies[i].hp:
                    self.setup += 160
                    self.trace.append("勤学精进斩杀，永久升级牌组 1 张牌")
        if "ritual_dagger" in rule and targets:
            for i in targets:
                if not self.enemies[i].hp:
                    grow = rule["ritual_dagger"][level]
                    self.setup += 45 + grow * 20
                    self.trace.append(f"仪式匕首斩杀，本局永久伤害 +{grow}")
        if "hand_of_greed" in rule and targets:
            for i in targets:
                if not self.enemies[i].hp:
                    gold_gain = rule["hand_of_greed"][level]
                    self.setup += 50 + gold_gain * 2
                    self.trace.append(f"贪婪之手斩杀，获得 {gold_gain} 金币")
        if card.id == "Unload":
            non_attacks = [c for c in self.hand if c.kind != "attack"]
            if non_attacks:
                self.trace.append(f"弃置 {len(non_attacks)} 张非攻击牌")
                for c in non_attacks:
                    self.discard_card(c, from_hand=True)
        if card.id == "Glass Knife":
            self.trace.append("玻璃刀刃本场战斗基础伤害 -2")
        if "claw_growth" in rule:
            grow = rule["claw_growth"]
            self.hand = [
                replace(c, rampage=c.rampage + grow) if c.id == "Gash" else c
                for c in self.hand
            ]
            self.setup += 18
            self.trace.append(f"本战所有爪击伤害 +{grow}")
        if rule.get("streamline"):
            self.setup += 16
            self.trace.append("精简改良本战耗能 -1")
        if "kill_energy" in rule and targets:
            for i in targets:
                if not self.enemies[i].hp:
                    self.gain_energy(rule["kill_energy"])
        self.attacks_played += 1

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

    def _on_card_triggers(self, card, sharp_hide_total, choked_before=None):
        # After Image grants 1 block per stack whenever any card is played.
        if self.buffs.get("After Image", 0) > 0:
            self.gain_block(self.buffs["After Image"])
        # A Thousand Cuts deals AoE damage whenever any card is played.
        if self.buffs.get("Thousand Cuts", 0) > 0:
            cuts = self.buffs["Thousand Cuts"]
            for i in self.living():
                self.deal(i, cuts, normal=False)
            self.trace.append(f"凌迟全体 {cuts} 伤害")
        # Choked causes affected enemies to lose HP whenever another card is played.
        if choked_before:
            for i, amt in choked_before:
                if amt > 0 and self.enemies[i].hp > 0:
                    self.lose_enemy_hp(i, amt, "勒脖")
        # Gremlin Nob Anger triggers on Skill cards (not Status cards like Slimed).
        if card.kind == "skill":
            for i in self.living():
                e = self.enemies[i]
                if e.anger:
                    self.enemies[i] = replace(e, attack=e.attack + e.anger)
                    self.trace.append(f"{e.name} 激怒，力量 +{e.anger}")
                    self.refresh_intent(i)
        # Awakened One Curiosity triggers on Power cards.
        if card.kind == "power":
            for i in self.living():
                e = self.enemies[i]
                if e.curiosity:
                    self.enemies[i] = replace(e, attack=e.attack + e.curiosity)
                    self.trace.append(f"{e.name} 好奇，力量 +{e.curiosity}")
                    self.refresh_intent(i)
            # Defect Power synergies: Heatsink, Storm, Force Field cost reduction.
            if self.buffs.get("Heatsink", 0) > 0 and card.id != "Heatsinks":
                self.draw(self.buffs["Heatsink"])
            if self.buffs.get("Storm", 0) > 0 and card.id != "Storm":
                for _ in range(self.buffs["Storm"]):
                    self.channel_orb("Lightning")
            self.hand = [
                replace(c, cost=max(0, c.cost - 1)) if c.id == "Force Field" else c
                for c in self.hand
            ]
        # Hex (Chosen) shuffles a Dazed into draw pile on non-Attack cards.
        if card.kind != "attack" and self.buffs.get("Hex", 0) > 0:
            self.setup -= 14 * self.buffs["Hex"]
            if self.draw_count is not None:
                self.draw_count += self.buffs["Hex"]
            self.trace.append(f"邪咒洗入 {self.buffs['Hex']} 张晕眩")
        # Giant Head Slow & Time Eater Time Warp increment on every card played.
        for i in self.living():
            e = self.enemies[i]
            if e.id == "GiantHead":
                self.enemies[i] = replace(e, slow=e.slow + 1)
                e = self.enemies[i]
            if e.id == "TimeEater":
                nxt = e.time_warp + 1
                if nxt >= 12:
                    self.enemies[i] = replace(e, time_warp=0, attack=e.attack + 2)
                    self.refresh_intent(i)
                    self.time_warp_ended = True
                    self.trace.append("时间扭曲达 12 张，立即强制结束回合且时间吞噬者力量 +2")
                else:
                    self.enemies[i] = replace(e, time_warp=nxt)
        # Panache triggers AoE damage every 5 cards played in a turn (excluding playing Panache itself).
        if (
            self.buffs.get("Panache", 0) > 0
            and self.panache_damage > 0
            and card.id != "Panache"
            and self.living()
        ):
            rem_panache = self.buffs["Panache"] - 1
            if rem_panache <= 0:
                self.buffs["Panache"] = 5
                dmg = self.panache_damage
                for i in list(self.living()):
                    self.deal(i, dmg, normal=False)
                self.trace.append(f"神气制胜触发全体 {dmg} 伤害")
            else:
                self.buffs["Panache"] = rem_panache
        # Guardian Sharp Hide deals blockable Thorns damage on Attack cards.
        if card.kind == "attack" and sharp_hide_total > 0 and self.hp > 0:
            self.take_damage(sharp_hide_total, "尖刺外壳", thorns=True)
            if self.hp <= 0:
                return
        # Corrupt Heart Beat of Death deals blockable Thorns damage after every card played.
        for i in list(self.living()):
            e = self.enemies[i]
            if e.beat_of_death > 0 and self.hp > 0:
                self.take_damage(e.beat_of_death, f"{e.name} 死亡律动", thorns=True)
                if self.hp <= 0:
                    return
        # Counter-triggered relics on card play.
        if card.kind == "attack":
            if self.buffs.get("Pen Nib", 0) > 0:
                self.buffs.pop("Pen Nib", None)
                self._set_relic_counter("Pen Nib", 0)
            elif self.has_relic("Pen Nib"):
                if self._bump_relic("Pen Nib", 9):
                    self._set_relic_counter("Pen Nib", 9)
                    self.buffs["Pen Nib"] = 1
                    self.trace.append("钢笔尖就绪，下次攻击双倍")
            if self.has_relic("Shuriken") and self._bump_relic("Shuriken", 3):
                self.trace.append("手里剑触发")
                self.gain_strength(1)
            if self.has_relic("Kunai") and self._bump_relic("Kunai", 3):
                self.trace.append("苦无触发")
                self.gain_dexterity(1)
            if self.has_relic("Ornamental Fan") and self._bump_relic(
                "Ornamental Fan", 3
            ):
                self.trace.append("折扇 +4 格挡")
                self.gain_block(4)
            if self.has_relic("Nunchaku") and self._bump_relic("Nunchaku", 10):
                self.trace.append("双截棍触发")
                self.gain_energy(1)
            if self.has_relic("Yang"):
                self.trace.append("二元性触发")
                self.gain_dexterity(1, temporary=True)
        if self.has_relic("InkBottle") and self._bump_relic("InkBottle", 10):
            self.trace.append("墨水瓶触发")
            self.draw(1)

    def resolve(self, card, target, chosen, paid):
        cid, rule, level = card.id, card.rule, card.level
        targets = [target] if target is not None else self.living()
        if "strength" in rule or rule.get("double"):
            self.gain_strength(
                self.strength if rule.get("double") else rule["strength"][level],
                temporary=(cid == "Flex"),
            )
        if "dexterity" in rule:
            self.gain_dexterity(rule["dexterity"][level])
        if "focus" in rule:
            self.gain_focus(rule["focus"][level])
        if "orb_slots" in rule:
            self.gain_orb_slots(rule["orb_slots"][level])
        if "artifact" in rule:
            art = rule["artifact"][level]
            self.buffs["Artifact"] = self.buffs.get("Artifact", 0) + art
            self.trace.append(f"人工制品 +{art}")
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
        if rule.get("double_energy"):
            self.gain_energy(self.energy)
        if "aggregate" in rule:
            gained = (self.draw_count or 0) // rule["aggregate"][level]
            if gained > 0:
                self.gain_energy(gained)
            else:
                self.trace.append("抽牌堆张数不足，汇集获得 0 能量")
        if "buff" in rule:
            self.activate(card)
        if "intangible_only" in rule:
            amt = rule["intangible_only"][level]
            self.buffs["IntangiblePlayer"] = self.buffs.get("IntangiblePlayer", 0) + amt
            self.trace.append(f"无实体 +{amt}")
        if "heal" in rule:
            self.heal_hp(rule["heal"][level])
        if rule.get("madness"):
            costly = [i for i, c in enumerate(self.hand) if c.cost > 0]
            if len(costly) == 1:
                idx = costly[0]
                self.hand[idx] = replace(self.hand[idx], cost=0)
                self.trace.append(f"疯狂将{self.hand[idx].name}本战费用变为 0")
            elif len(costly) > 1 and not self.suppress_info:
                self.wait("疯狂随机将一张手牌费用变为 0")
                self.info_bonus += 52
            else:
                self.trace.append("没有高费手牌可被疯狂减费")
        if rule.get("apotheosis"):
            names = []
            for i, c in enumerate(self.hand):
                if c.kind in {"other", "status"} or (
                    c.level and c.id != "Searing Blow"
                ):
                    continue
                new_cost = max(0, c.cost - 1) if c.rule.get("cheaper") else c.cost
                self.hand[i] = replace(c, cost=new_cost, upgrades=c.upgrades + 1)
                self.setup += _upgrade_value(c)
                names.append(c.name)
            self.setup += 140
            self.trace.append(
                "神化升级全牌组"
                + ("（含手牌：" + "、".join(names) + "）" if names else "")
            )
        if rule.get("enlightenment"):
            changed = 0
            for i, c in enumerate(self.hand):
                if c.cost > 1:
                    self.hand[i] = replace(c, cost=1)
                    changed += 1
            if level:
                self.setup += 45 + changed * 18
                self.trace.append(f"开悟+将 {changed} 张手牌本战费用降至 1")
            else:
                self.trace.append(f"开悟将 {changed} 张手牌本回合费用降至 1")
        if "deep_breath" in rule:
            if self.discard_count:
                if self.draw_count is not None:
                    self.draw_count += self.discard_count
                self.discard_count = 0
                self.trace.append("弃牌堆洗入抽牌堆")
            self.draw(rule["deep_breath"][level])
        if rule.get("discover_any") and not self.suppress_info:
            self.wait("发现三选一本回合零费牌")
            self.info_bonus += 88 + 6 * min(self.energy, 4)
        if "impatience" in rule:
            if not any(c.kind == "attack" for c in self.hand):
                self.draw(rule["impatience"][level])
            else:
                self.trace.append("手牌中有攻击牌，急躁未抽牌")
        if "jack_of_all_trades" in rule and not self.suppress_info:
            n = rule["jack_of_all_trades"][level]
            self.wait(f"手牌加入 {n} 张随机无色牌")
            self.info_bonus += 42 * n
        if "shuffle_zero_cards" in rule:
            kind_lbl = "技能" if rule["shuffle_zero_cards"][0] == "skill" else "攻击"
            n = rule["shuffle_zero_cards"][1 + level]
            if self.draw_count is not None:
                self.draw_count += n
            self.setup += n * 24
            self.trace.append(f"抽牌堆加入 {n} 张零费随机{kind_lbl}牌")
        if "panache" in rule:
            amt = rule["panache"][level]
            if "Panache" not in self.buffs:
                self.buffs["Panache"] = 5
            self.panache_damage += amt
            self.trace.append(f"神气制胜每 5 牌全体 {self.panache_damage} 伤害")
        if "the_bomb" in rule:
            dmg = rule["the_bomb"][level]
            self.the_bombs.append((3, dmg))
            self.setup += dmg * 3
            self.trace.append(f"3 回合后全体造成 {dmg} 伤害")
        if "purity" in rule:
            max_n = rule["purity"][level]
            if not self.hand:
                self.trace.append("没有其他手牌可净化")
            elif len(self.hand) == 1:
                only = self.hand[0]
                if _exhaust_value(only) > 0:
                    self.hand.remove(only)
                    self.trace.append(f"净化消耗{only.name}")
                    self.exhaust(only, from_hand=True)
                else:
                    self.trace.append("净化保留当前手牌")
            elif not self.suppress_info:
                trash = sum(1 for c in self.hand if _exhaust_value(c) > 0)
                self.wait(f"选择最多 {max_n} 张手牌消耗")
                self.info_bonus += 22 + min(trash, max_n) * 28
        if "secret_fetch" in rule:
            label = "技能" if rule["secret_fetch"] == "skill" else "攻击"
            if self.draw_count == 0:
                self.trace.append(f"抽牌堆为空，无法检索{label}牌")
            elif not self.suppress_info:
                self.wait(f"从抽牌堆检索 1 张{label}牌")
                self.info_bonus += 92 + 12 * min(self.energy, 4)
        if rule.get("transmutation"):
            eff = paid + (2 if self.has_relic("Chemical X") else 0)
            if eff > 0 and not self.suppress_info:
                self.wait(f"手牌加入 {eff} 张零费随机无色牌")
                self.info_bonus += eff * (54 if level else 42)
            elif eff <= 0:
                self.trace.append("转化次数为 0")
        if "violence" in rule:
            n = rule["violence"][level]
            if self.draw_count == 0:
                self.trace.append("抽牌堆为空，暴力无攻击牌可抽")
            elif not self.suppress_info:
                self.wait(f"从抽牌堆随机抽 {n} 张攻击牌")
                self.info_bonus += n * 34 + 10 * min(self.energy, 4)
        if "setup" in rule:
            self.setup += rule["setup"][level]
            self.trace.append(f"{card.name}获得长线收益")
        if cid == "Power Through":
            for _ in range(2):
                self.add_card(Card(0, "Wound", -2, 0))
            if "Evolve" not in self.buffs and "Fire Breathing" not in self.buffs:
                self.setup -= 28
            self.trace.append("加入两张伤口")
        if cid == "Entrench":
            self.gain_block(self.block)
        if "auto_block" in rule:
            if self.block == 0 and "NoBlockPower" not in self.buffs:
                value = max(0, rule["auto_block"][level] + self.dexterity)
                if self.state.frail:
                    value = value * 3 // 4
                self.gain_block(value)
            else:
                self.trace.append("已有格挡或无法格挡，自动护盾未触发")
        if "x_block" in rule:
            times = paid + (2 if self.has_relic("Chemical X") else 0)
            if "NoBlockPower" in self.buffs:
                self.trace.append("无法获得格挡")
            elif times > 0:
                per = max(0, rule["x_block"][level] + self.dexterity)
                if self.state.frail:
                    per = per * 3 // 4
                for _ in range(times):
                    self.gain_block(per)
            else:
                self.trace.append("硬化机体次数为 0")
        if "block" in rule:
            if "NoBlockPower" in self.buffs:
                value = 0
                self.trace.append("无法获得格挡")
            else:
                base_b = (
                    (self.discard_count or 0) + (3 if level else 0)
                    if rule.get("stack_block")
                    else card.base_block
                )
                value = max(0, base_b + self.dexterity)
                if self.state.frail:
                    value = value * 3 // 4
            if cid == "Second Wind":
                self.exhaust_group(block=value)
            else:
                self.gain_block(value)
        if "panic_button" in rule:
            turns = rule["panic_button"]
            if self.buffs.get("Artifact", 0) > 0:
                self._consume_player_artifact("无法获得格挡")
            else:
                self.buffs["NoBlockPower"] = (
                    self.buffs.get("NoBlockPower", 0) + turns
                )
                self.setup -= 38
                self.trace.append(f"接下来 {turns} 回合无法从卡牌获得格挡")
        if "next_energy_blue" in rule:
            ne = rule["next_energy_blue"]
            self.buffs["EnergizedBlue"] = self.buffs.get("EnergizedBlue", 0) + ne
            self.trace.append(f"下回合能量 +{ne}")
        if "next_block" in rule:
            nb = max(0, rule["next_block"][level] + self.dexterity)
            if self.state.frail:
                nb = nb * 3 // 4
            self.buffs["Next Turn Block"] = self.buffs.get("Next Turn Block", 0) + nb
            self.trace.append(f"下回合格挡 +{nb}")
        if "next_energy" in rule:
            ne = rule["next_energy"]
            self.buffs["Energized"] = self.buffs.get("Energized", 0) + ne
            self.trace.append(f"下回合能量 +{ne}")
        if "next_energy_pair" in rule:
            ne = rule["next_energy_pair"][level]
            self.buffs["Energized"] = self.buffs.get("Energized", 0) + ne
            self.trace.append(f"下回合能量 +{ne}")
        if "next_draw" in rule:
            nd = rule["next_draw"]
            self.buffs["Draw Card"] = self.buffs.get("Draw Card", 0) + nd
            self.trace.append(f"下回合额外抽 {nd} 张")
        if "next_draw_pair" in rule:
            nd = rule["next_draw_pair"][level]
            self.buffs["Draw Card"] = self.buffs.get("Draw Card", 0) + nd
            self.trace.append(f"下回合额外抽 {nd} 张")
        if "wrath_block" in rule and self.stance == "Wrath":
            if "NoBlockPower" not in self.buffs:
                wb = max(0, rule["wrath_block"][level] + self.dexterity)
                if self.state.frail:
                    wb = wb * 3 // 4
                self.gain_block(wb)
        if "spirit_shield" in rule:
            if "NoBlockPower" in self.buffs:
                self.trace.append("无法获得格挡")
            else:
                per = rule["spirit_shield"][level]
                sb = max(0, len(self.hand) * per + self.dexterity)
                if self.state.frail:
                    sb = sb * 3 // 4
                self.gain_block(sb)
        if "mantra" in rule:
            self.gain_mantra(rule["mantra"][level])
        if "add_card" in rule:
            gen_id = rule["add_card"]
            gen_cost = 1 if gen_id in {"Smite", "Safety"} else 0
            self.add_card(Card(0, gen_id, gen_cost, 0))
            self.trace.append(f"手牌加入 1 张{gen_id}")
        if "shuffle_special" in rule:
            sp_name, sp_val = rule["shuffle_special"]
            if self.draw_count is not None:
                self.draw_count += 1
            self.setup += sp_val
            self.trace.append(f"抽牌堆洗入 {sp_name}")
        if "add_shivs" in rule:
            n = rule["add_shivs"][level]
            for _ in range(n):
                self.add_card(Card(0, "Shiv", 0, 0))
            self.trace.append(f"手牌加入 {n} 张小刀")
        if "choose" in rule:
            self.select(card, chosen)
        if card.kind == "attack":
            self.attack(card, targets, paid)
            if not self.hp:
                return
        for effect in (
            "weak",
            "vulnerable",
            "disarm",
            "temp_disarm",
            "choke",
            "lockon",
            "block_return",
        ):
            if effect in rule:
                for i in targets:
                    if self.enemies[i].hp:
                        self.debuff(i, effect, rule[effect][level])
        if "if_prev_skill_vuln" in rule and target is not None and self.enemies[target].hp:
            if self.last_card_type == "skill":
                self.debuff(target, "vulnerable", rule["if_prev_skill_vuln"][level])
        if "if_prev_attack_weak" in rule and target is not None and self.enemies[target].hp:
            if self.last_card_type == "attack":
                self.debuff(target, "weak", rule["if_prev_attack_weak"][level])
        if "if_prev_attack_energy" in rule:
            if self.last_card_type == "attack":
                self.gain_energy(rule["if_prev_attack_energy"])
        if "if_prev_skill_draw" in rule:
            if self.last_card_type == "skill":
                self.draw(rule["if_prev_skill_draw"])
        if "mark" in rule and target is not None:
            if self.enemies[target].hp:
                self.debuff(target, "mark", rule["mark"][level])
            for i in list(self.living()):
                if self.enemies[i].mark > 0:
                    self.lose_enemy_hp(i, self.enemies[i].mark, "点穴印记")
        if "judgement" in rule and target is not None:
            thresh = rule["judgement"][level]
            e = self.enemies[target]
            if e.hp and e.hp <= thresh:
                # Judgement directly sets HP to 0 bypassing Block and Intangible.
                self.enemies[target] = replace(e, hp=0)
                self.trace.append(f"审判直接斩杀 {e.name}")
                self._on_enemy_killed(target, e)
            else:
                self.trace.append(f"目标生命高于 {thresh}，审判无效")
        if "stance" in rule:
            self.change_stance(rule["stance"])
        if rule.get("fear_calm") and target is not None and self.enemies[target].hits:
            self.change_stance("Calm")
        if "indignation" in rule:
            if self.stance == "Wrath":
                for i in self.living():
                    self.debuff(i, "vulnerable", rule["indignation"][level])
            else:
                self.change_stance("Wrath")
        if "inner_peace" in rule:
            if self.stance == "Calm":
                self.draw(rule["inner_peace"][level])
            else:
                self.change_stance("Calm")
        if rule.get("end_turn_death"):
            self.buffs["EndTurnDeath"] = 1
            self.trace.append("下回合开始时死亡")
        if "scry" in rule:
            self.scry(rule["scry"][level])
        if rule.get("collect"):
            eff = paid + (2 if self.has_relic("Chemical X") else 0) + level
            if eff > 0:
                self.buffs["Collect"] = self.buffs.get("Collect", 0) + eff
                self.trace.append(f"下 {eff} 回合各获得 1 张奇迹+")
            else:
                self.trace.append("收集强度为 0")
        if rule.get("conjure_blade"):
            eff = paid + (2 if self.has_relic("Chemical X") else 0) + level
            if self.draw_count is not None:
                self.draw_count += 1
            self.setup += 16 + eff * 18
            self.trace.append(f"抽牌堆加入 {eff} 段灭除之刃")
        if "meditate" in rule:
            n = rule["meditate"][level]
            if self.discard_count != 0 and not self.suppress_info:
                self.wait(f"从弃牌堆取回 {n} 张牌保留")
                self.info_bonus += 32 * n
        if rule.get("omniscience"):
            if self.draw_count == 0:
                self.trace.append("抽牌堆为空，无法通晓万物")
            elif not self.suppress_info:
                self.wait("从抽牌堆选择一张牌打出两次并消耗")
                self.info_bonus += 160
        if rule.get("foreign_influence") and not self.suppress_info:
            self.wait("三选一任意职业攻击牌")
            self.info_bonus += 95 if level else 68
        if "wish" in rule and not self.suppress_info:
            self.wait("许愿选择多层护甲、力量或金币")
            self.info_bonus += 135 + 15 * level
        if rule.get("vault"):
            self.vaulted = True
            self.turn_ended = True
            self.trace.append("跳过敌方回合，立即获得额外回合")
        if rule.get("end_turn_now"):
            self.turn_ended = True
            self.trace.append("立即结束本回合")
        if "eye_weak" in rule and target is not None and self.enemies[target].hp:
            if self.enemies[target].hits:
                self.debuff(target, "weak", rule["eye_weak"][level])
            else:
                self.trace.append("目标没有攻击意图，眼部攻击未附加虚弱")
        if "channel" in rule:
            orb_kind, orb_n = rule["channel"]
            for _ in range(orb_n):
                self.channel_orb(orb_kind)
            if cid == "Darkness" and level:
                for idx, orb in enumerate(self.orbs):
                    if orb.kind == "Dark":
                        self._trigger_orb_passive(idx, end_of_turn=False)
                self.trace.append("漆黑+触发所有黑暗球蓄力")
        if "channel_pair" in rule:
            orb_kind = rule["channel_pair"][0]
            orb_n = rule["channel_pair"][1 + level]
            for _ in range(orb_n):
                self.channel_orb(orb_kind)
        if rule.get("chill"):
            for _ in range(len(self.living())):
                self.channel_orb("Frost")
        if rule.get("rainbow"):
            for orb_kind in ("Lightning", "Frost", "Dark"):
                self.channel_orb(orb_kind)
        if rule.get("tempest"):
            n = paid + (2 if self.has_relic("Chemical X") else 0) + level
            if n > 0:
                for _ in range(n):
                    self.channel_orb("Lightning")
            else:
                self.trace.append("暴风雨生成 0 个闪电球")
        if "random_orbs" in rule:
            n = rule["random_orbs"][level]
            if self.orb_slots > 0 and not self.suppress_info:
                self.wait(f"生成 {n} 个随机充能球")
                self.info_bonus += 42 * n
            elif self.orb_slots <= 0:
                self.trace.append("没有充能球栏位")
        if "evoke" in rule:
            self.evoke_orb(rule["evoke"][level], remove=True)
        if rule.get("multicast"):
            times = paid + (2 if self.has_relic("Chemical X") else 0) + level
            self.evoke_orb(times, remove=True)
        if rule.get("recursion"):
            if self.orbs:
                first_orb = self.orbs[0]
                self.evoke_orb(1, remove=True)
                self.channel_orb(
                    first_orb.kind,
                    dark_evoke=first_orb.evoke if first_orb.kind == "Dark" else None,
                )
            else:
                self.trace.append("没有充能球可递归")
        if rule.get("fission"):
            n = len(self.orbs)
            if n > 0:
                if level:
                    for _ in range(n):
                        self.evoke_orb(1, remove=True)
                else:
                    self.orbs.clear()
                    self.trace.append(f"移除 {n} 个充能球")
                self.gain_energy(n)
                self.draw(n)
            else:
                self.trace.append("没有充能球可裂变")
        if rule.get("compile_draw"):
            distinct = len({o.kind for o in self.orbs})
            if distinct > 0:
                self.draw(distinct)
        if "ftl" in rule:
            if (self.cards_played or 0) <= rule["ftl"][level]:
                self.draw(1)
        if cid == "All For One" and self.discard_count != 0 and not self.suppress_info:
            self.wait("从弃牌堆取回所有 0 费牌")
            self.info_bonus += 55 + 8 * min(self.energy, 3)
        if rule.get("hologram") and self.discard_count != 0 and not self.suppress_info:
            self.wait("从弃牌堆选择 1 张牌入手")
            self.info_bonus += 48 + 10 * min(self.energy, 3)
        if "seek" in rule:
            n = rule["seek"][level]
            if self.draw_count == 0:
                self.trace.append("抽牌堆为空，无法搜寻")
            elif not self.suppress_info:
                self.wait(f"从抽牌堆检索 {n} 张牌")
                self.info_bonus += 95 * n + 14 * min(self.energy, 4)
        if rule.get("white_noise") and not self.suppress_info:
            self.wait("生成本回合零费的随机能力牌")
            self.info_bonus += 78 + 6 * min(self.energy, 4)
        if "reboot" in rule:
            n = rule["reboot"][level]
            moved = len(self.hand) + (self.discard_count or 0)
            self.hand.clear()
            if self.draw_count is not None:
                self.draw_count += moved
            if self.discard_count is not None:
                self.discard_count = 0
            self.trace.append(f"重洗牌堆并抽 {n} 张")
            self.draw(n)
        if rule.get("discard_burn"):
            self.trace.append("弃牌堆加入 1 张灼伤")
            self.setup -= 16
            if self.discard_count is not None:
                self.discard_count += 1
        if rule.get("discard_void"):
            self.trace.append("弃牌堆加入 1 张虚空")
            self.setup -= 18
            if self.discard_count is not None:
                self.discard_count += 1
        if "poison" in rule:
            for i in targets:
                if self.enemies[i].hp:
                    self.apply_poison(i, rule["poison"][level])
        if rule.get("corpse_explosion"):
            for i in targets:
                if self.enemies[i].hp:
                    self.debuff(i, "corpse_explosion", 1)
        if cid == "Catalyst" and target is not None:
            e = self.enemies[target]
            if e.hp and e.poison > 0:
                mult = 2 if level else 1
                self.apply_poison(target, e.poison * mult)
            else:
                self.trace.append("目标未中毒，催化剂无效果")
        if "bouncing_poison" in rule:
            bounces = rule["bouncing_poison"][level]
            living = self.living()
            if len(living) == 1:
                for _ in range(bounces):
                    self.apply_poison(living[0], 3)
            elif len(living) > 1:
                self.wait(f"随机弹跳 {bounces} 次各施加 3 层中毒", opaque=True)
        if cid == "Malaise" and target is not None:
            eff = paid + (2 if self.has_relic("Chemical X") else 0) + level
            if eff > 0 and self.enemies[target].hp:
                self.debuff(target, "disarm", eff)
                self.debuff(target, "weak", eff)
            else:
                self.trace.append("萎靡强度为 0")
        if cid == "Doppelganger":
            eff = paid + (2 if self.has_relic("Chemical X") else 0) + level
            if eff > 0:
                self.buffs["Energized"] = self.buffs.get("Energized", 0) + eff
                self.buffs["Draw Card"] = self.buffs.get("Draw Card", 0) + eff
                self.trace.append(f"下回合能量 +{eff}，额外抽 {eff} 张")
            else:
                self.trace.append("双重存在强度为 0")
        if cid == "Bullet Time":
            self.hand = [
                replace(c, cost=0) if c.cost > 0 else c for c in self.hand
            ]
            self.buffs["No Draw"] = 1
            self.trace.append("手牌本回合费用归零，且不能再抽牌")
        if cid == "Underhanded Strike":
            if self.discarded_this_turn > 0:
                self.gain_energy(2)
            else:
                self.trace.append("本回合尚未弃牌，未触发回能")
        if cid == "Heel Hook" and target is not None and self.enemies[target].weak:
            self.gain_energy(1)
            self.draw(1)
        if cid == "Dropkick" and self.enemies[target].vulnerable:
            self.gain_energy(1)
            self.draw(1)
        if cid == "Calculated Gamble":
            n = len(self.hand)
            if n:
                self.trace.append(f"弃置全部 {n} 张手牌并重抽")
                for c in list(self.hand):
                    self.discard_card(c, from_hand=True)
                self.draw(n)
            else:
                self.trace.append("没有手牌可下注")
        if cid == "Storm of Steel":
            n = len(self.hand)
            if n:
                self.trace.append(f"弃置 {n} 张手牌生成 {n} 张小刀")
                for c in list(self.hand):
                    self.discard_card(c, from_hand=True)
                for _ in range(n):
                    self.add_card(Card(0, "Shiv", 0, level))
            else:
                self.trace.append("没有手牌可转化为小刀")
        if "discard_count" in rule:
            need = rule["discard_count"][level]
            if len(self.hand) <= need:
                if self.hand:
                    self.trace.append(f"弃置全部 {len(self.hand)} 张手牌")
                    for c in list(self.hand):
                        self.discard_card(c, from_hand=True)
            else:
                self.wait(f"选择弃置 {need} 张手牌", opaque=True)
        if "discard_random" in rule:
            if len(self.hand) == 1:
                target_c = self.hand[0]
                self.trace.append(f"弃置{target_c.name}")
                self.discard_card(target_c, from_hand=True)
            elif len(self.hand) > 1:
                self.wait("随机弃置一张手牌", opaque=True)
        if "draw" in rule:
            self.draw(rule["draw"][level])
            if cid == "Escape Plan" and not self.suppress_info and self.pending:
                self.info_bonus += 10
        if "draw_to" in rule:
            need = max(0, rule["draw_to"][level] - len(self.hand))
            if need > 0:
                self.draw(need)
            else:
                self.trace.append("手牌数量已达上限")
        if "discard_after" in rule or "discard_after_pair" in rule:
            need = (
                rule["discard_after_pair"][level]
                if "discard_after_pair" in rule
                else rule["discard_after"]
            )
            if self.pending:
                self.trace.append(f"抽牌后选择弃置 {need} 张")
            elif len(self.hand) <= need:
                for c in list(self.hand):
                    self.discard_card(c, from_hand=True)
            else:
                self.wait(f"选择弃置 {need} 张手牌", opaque=True)
        if cid == "Distraction":
            if not self.suppress_info:
                self.wait("生成本回合零费的随机技能")
                self.info_bonus += 65 + 6 * min(self.energy, 4)
        if cid == "Battle Trance":
            self.buffs["No Draw"] = 1
            self.trace.append("本回合不能再抽牌")
        if (cid == "Warcry" or rule.get("thinking_ahead")) and self.hand:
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
        if cid == "Slimed":
            self.setup += 30
            self.trace.append("清理黏液")
        elif rule.get("unplayable") and rule.get("status") and self.has_relic("Medical Kit"):
            self.setup += _exhaust_value(card)
            self.trace.append("医疗箱打出并消耗状态牌")
        elif rule.get("unplayable") and rule.get("curse") and self.has_relic("Blue Candle"):
            self.pay_hp(1)
            self.setup += _exhaust_value(card)
            self.trace.append("蓝蜡烛耗血消耗诅咒牌")
            if self.hp <= 0:
                return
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
        if self.cards_played is not None:
            self.cards_played += 1
        self._face_target_if_surrounded(target)
        # Pain triggers for each copy currently in hand when another card is played.
        pains = sum(1 for c in self.hand if c.id == "Pain")
        for _ in range(pains):
            self.trace.append("疼痛触发")
            self.pay_hp(1)
            if self.hp <= 0:
                return self.freeze()
        sharp_hide = sum(
            self.enemies[i].sharp_hide for i in self.living() if self.enemies[i].sharp_hide
        )
        choked_before = [
            (i, self.enemies[i].choked)
            for i in self.living()
            if self.enemies[i].choked > 0
        ]
        chosen = next((c for c in self.hand if c.slot == choice), None)
        twice_label = None
        if self.echo_used < self.buffs.get("Echo Form", 0):
            self.echo_used += 1
            twice_label = "回响形态"
        elif card.kind == "attack" and self.buffs.get("Double Tap", 0) > 0:
            self.buffs["Double Tap"] -= 1
            twice_label = "双发"
        elif card.kind == "skill" and self.buffs.get("Burst", 0) > 0:
            self.buffs["Burst"] -= 1
            twice_label = "爆发"
        elif card.kind == "power" and self.buffs.get("Amplify", 0) > 0:
            self.buffs["Amplify"] -= 1
            twice_label = "增幅"
        elif self.buffs.get("DuplicationPower", 0) > 0:
            self.buffs["DuplicationPower"] -= 1
            twice_label = "复制药水"
        self.resolve(card, target, chosen, paid)
        self.resolve_block_triggers()
        if self.hp > 0:
            self._on_card_triggers(card, sharp_hide, choked_before)
            self.resolve_block_triggers()
        if twice_label and self.hp > 0 and self.living():
            if self.pending or (target is not None and not self.enemies[target].hp):
                self.wait(f"{twice_label}的第二次结算", opaque=True)
            else:
                self.trace.append(twice_label)
                sharp_hide2 = sum(
                    self.enemies[i].sharp_hide
                    for i in self.living()
                    if self.enemies[i].sharp_hide
                )
                choked_before2 = [
                    (i, self.enemies[i].choked)
                    for i in self.living()
                    if self.enemies[i].choked > 0
                ]
                self.resolve(card, target, None, paid)
                self.resolve_block_triggers()
                if self.hp > 0:
                    self._on_card_triggers(card, sharp_hide2, choked_before2)
                    self.resolve_block_triggers()
        if card.kind == "attack" and self.buffs.get("FreeAttackPower", 0) > 0:
            rem_free = self.buffs["FreeAttackPower"] - 1
            if rem_free > 0:
                self.buffs["FreeAttackPower"] = rem_free
            else:
                self.buffs.pop("FreeAttackPower", None)
        if self.hp > 0:
            if rule_exhausts(card, self.buffs, self.relics):
                self.trace.append("消耗")
                self.exhaust(card)
            elif card.rule.get("to_draw"):
                if self.draw_count is not None:
                    self.draw_count += 1
            elif card.kind != "power":
                if self.buffs.get("Rebound", 0) > 0 and card.id != "Rebound":
                    self.buffs["Rebound"] -= 1
                    if self.buffs["Rebound"] <= 0:
                        self.buffs.pop("Rebound", None)
                    if self.draw_count is not None:
                        self.draw_count += 1
                    self.setup += 14
                    self.trace.append(f"弹回将{card.name}置顶抽牌堆")
                elif self.discard_count is not None:
                    self.discard_count += 1
            self.last_card_type = card.kind
            self.resolve_block_triggers()
        if not self.living() and self.hp > 0:
            # A deterministic kill ends combat before a subsequent draw matters.
            self.pending.clear()
            self.opaque = False
            self.info_draws = 0
            self.info_bonus = 0
        return self.freeze()

    def use_potion(self, potion: Potion, target):
        rule = POTIONS[potion.id]
        self.potions.remove(potion)
        self.potion_cost += retention_cost(potion.id, self.state.enemies)
        self._face_target_if_surrounded(target)
        potency = max(0, potion.potency)
        kind = rule.kind
        targets = [target] if target is not None else self.living()
        if kind == "damage":
            for i in targets:
                e = self.enemies[i]
                lost = self.deal(i, potency, normal=False)
                self.trace.append(f"{potency} 伤害")
                if not self.enemies[i].hp:
                    self.trace.append(f"{e.name} 已击杀")
                elif lost:
                    self._trigger_mode_shift(i)
        elif kind == "block":
            self.gain_block(potency)
        elif kind == "plated":
            self.buffs["Plated Armor"] = self.buffs.get("Plated Armor", 0) + potency
            self.trace.append(f"多层护甲 +{potency}")
        elif kind == "metallicize":
            self.buffs["Metallicize"] = self.buffs.get("Metallicize", 0) + potency
            self.trace.append(f"金属化 +{potency}")
        elif kind == "thorns":
            self.buffs["Thorns"] = self.buffs.get("Thorns", 0) + potency
            self.trace.append(f"荆棘 +{potency}")
        elif kind == "strength":
            self.gain_strength(potency)
        elif kind == "dexterity":
            self.gain_dexterity(potency)
        elif kind == "temp_strength":
            self.gain_strength(potency, temporary=True)
        elif kind == "temp_dexterity":
            self.gain_dexterity(potency, temporary=True)
        elif kind == "weak":
            for i in targets:
                self.debuff(i, "weak", potency)
        elif kind == "vulnerable":
            for i in targets:
                self.debuff(i, "vulnerable", potency)
        elif kind == "artifact":
            self.buffs["Artifact"] = self.buffs.get("Artifact", 0) + potency
            self.trace.append(f"人工制品 +{potency}")
        elif kind == "energy":
            self.gain_energy(potency)
        elif kind == "blood":
            amount = self.maximum * potency // 100
            healed = self.heal_hp(amount)
            if not healed:
                self.trace.append("回复 0 生命")
        elif kind == "regen":
            self.buffs["Regeneration"] = self.buffs.get("Regeneration", 0) + potency
            self.trace.append(f"再生 +{potency}")
        elif kind == "fruit":
            self.maximum += potency
            self.hp += potency
            self.max_hp_gain += potency
            self.trace.append(f"生命上限 +{potency}")
            self._sync_red_skull()
        elif kind == "draw":
            self.draw(potency)
        elif kind.startswith("discover_"):
            label = {
                "discover_attack": "三选一零费攻击牌",
                "discover_skill": "三选一零费技能牌",
                "discover_power": "三选一零费能力牌",
                "discover_colorless": "三选一零费无色牌",
            }[kind]
            if not self.suppress_info:
                self.wait(label)
                bonus = 110 if kind == "discover_power" else 90
                self.info_bonus += bonus + 6 * min(self.energy, 4)
        elif kind == "gamble":
            if self.hand and not self.suppress_info:
                self.wait("丢弃手牌并重新抽牌")
                self.info_bonus += 60 + 12 * min(self.energy, 4)
        elif kind == "snecko":
            self.draw(potency)
            if not self.suppress_info:
                self.wait("异蛇之油随机手牌费用")
        elif kind == "upgrade_hand":
            names = []
            for i, c in enumerate(self.hand):
                if c.kind in {"other", "status"} or (c.level and c.id != "Searing Blow"):
                    continue
                cost = max(0, c.cost - 1) if c.rule.get("cheaper") else c.cost
                self.hand[i] = replace(c, cost=cost, upgrades=c.upgrades + 1)
                self.setup += _upgrade_value(c)
                names.append(c.name)
            self.trace.append("升级" + "、".join(names) if names else "没有可升级手牌")
        elif kind == "poison":
            for i in targets:
                self.apply_poison(i, potency)
        elif kind == "cunning":
            for _ in range(potency):
                self.add_card(Card(0, "Shiv", 0, 1))
            self.trace.append(f"手牌加入 {potency} 张升级小刀")
        elif kind == "intangible":
            self.buffs["IntangiblePlayer"] = (
                self.buffs.get("IntangiblePlayer", 0) + potency
            )
            self.trace.append(f"无实体 +{potency}")
        elif kind == "focus":
            self.gain_focus(potency)
        elif kind == "orb_slots":
            self.gain_orb_slots(potency)
        elif kind == "dark_orbs":
            if self.orb_slots > 0:
                for _ in range(self.orb_slots * max(1, potency)):
                    self.channel_orb("Dark")
            else:
                self.trace.append("没有充能球栏位")
        elif kind == "miracle":
            for _ in range(potency):
                self.add_card(Card(0, "Miracle", 0, 0))
            self.trace.append(f"手牌加入 {potency} 张奇迹")
        elif kind == "divinity":
            self.change_stance("Divinity")
        elif kind == "stance_choose":
            if not self.suppress_info:
                self.wait("选择进入平静或愤怒姿态")
                self.info_bonus += 105
        elif kind == "ritual":
            self.buffs["Ritual"] = self.buffs.get("Ritual", 0) + potency
            self.trace.append(f"仪式 +{potency}（每回合末力量 +{potency}）")
        elif kind == "duplication":
            self.buffs["DuplicationPower"] = (
                self.buffs.get("DuplicationPower", 0) + potency
            )
            self.trace.append(f"接下来 {potency} 张牌打出两次")
        elif kind == "distilled_chaos":
            if self.draw_count == self.discard_count == 0:
                self.trace.append("抽牌堆与弃牌堆均为空，无牌可打出")
            elif not self.suppress_info:
                self.wait(f"自动打出抽牌堆顶 {potency} 张牌")
                self.info_bonus += 65 * min(potency, 4)
        elif kind == "elixir":
            if not self.hand:
                self.trace.append("手牌为空，无需消耗")
            elif not self.suppress_info:
                trash = sum(1 for c in self.hand if _exhaust_value(c) > 0)
                self.wait("选择任意张手牌消耗")
                self.info_bonus += 24 + trash * 28
        elif kind == "entropic":
            if not self.suppress_info:
                self.wait("填满所有空药水栏位为随机药水")
                self.info_bonus += 160
        elif kind == "liquid_memories":
            if self.discard_count == 0:
                self.trace.append("弃牌堆为空，无法取回")
            elif not self.suppress_info:
                self.wait(f"从弃牌堆取回 {potency} 张零费牌")
                self.info_bonus += 110 * min(potency, 2)
        elif kind == "smoke_bomb":
            self.escaped = True
            self.turn_ended = True
            self.trace.append("使用烟雾弹脱离本场战斗")
        self.resolve_block_triggers()
        if not self.living() and self.hp > 0:
            self.pending.clear()
            self.opaque = False
            self.info_draws = 0
            self.info_bonus = 0
        return self.freeze()

    def end_turn(self):
        if self.hp <= 0 or not self.living() or self.escaped:
            return 0
        # Orichalcum fires before Metallicize, Plated Armor, and Frost Orbs if current block is 0.
        if self.block == 0 and self.has_relic("Orichalcum"):
            self.gain_block(6)
        if "Metallicize" in self.buffs:
            self.gain_block(self.buffs["Metallicize"])
        if "Plated Armor" in self.buffs:
            self.gain_block(self.buffs["Plated Armor"])
        if self.stance == "Calm" and self.buffs.get("LikeWaterPower", 0) > 0:
            self.gain_block(self.buffs["LikeWaterPower"])
        if self.has_relic("CloakClasp") and self.hand:
            self.gain_block(len(self.hand))
        if self.buffs.get("OmegaPower", 0) > 0:
            omega = self.buffs["OmegaPower"]
            for i in list(self.living()):
                self.deal(i, omega, normal=False)
        if self.the_bombs:
            remaining_bombs = []
            for turns, dmg in self.the_bombs:
                if turns <= 1:
                    for i in list(self.living()):
                        self.deal(i, dmg, normal=False)
                    self.trace.append(f"炸弹爆炸造成全体 {dmg} 伤害")
                else:
                    remaining_bombs.append((turns - 1, dmg))
            self.the_bombs = remaining_bombs
        # Defect End-of-Turn Orb Passives (Gold-Plated Cables triggers rightmost orb twice).
        if self.orbs:
            if self.has_relic("Cables"):
                self._trigger_orb_passive(0, end_of_turn=True)
            for idx in range(len(self.orbs)):
                self._trigger_orb_passive(idx, end_of_turn=True)
        if self.has_relic("FrozenCore") and len(self.orbs) < self.orb_slots:
            self.channel_orb("Frost")
        if "Regeneration" in self.buffs:
            self.heal_hp(self.buffs["Regeneration"])
        if "Combust" in self.buffs and self.living():
            self.pay_hp(self.buffs["combust_cost"])
            if not self.hp:
                return 0
            for i in self.living():
                self.deal(i, self.buffs["Combust"])
        # Regret counts all cards in hand at end of turn before ethereal exhaust.
        hand_size = len(self.hand)
        for c in self.hand:
            if c.id == "Regret":
                self.pay_hp(hand_size)
                if not self.hp:
                    return 0
        burn = 0
        for c in self.hand:
            if c.rule.get("ethereal") or (
                c.rule.get("ethereal_base") and not c.level
            ):
                self.exhaust(c, ending=True)
            if "burn" in c.rule:
                burn += c.rule["burn"][c.level]
        if "Constricted" in self.buffs:
            burn += self.buffs["Constricted"]
        self.resolve_block_triggers()
        if not self.living():
            return 0
        # Vault skips the enemy turn completely (no enemy attacks or poison ticks).
        if self.vaulted:
            return 0
        # Poison ticks at the start of the enemy's turn, BEFORE enemies execute their intents.
        for i in list(self.living()):
            e = self.enemies[i]
            if e.hp > 0 and e.poison > 0:
                tick = e.poison
                self.lose_enemy_hp(i, tick, "中毒")
                if self.enemies[i].hp > 0:
                    self.enemies[i] = replace(
                        self.enemies[i], poison=max(0, self.enemies[i].poison - 1)
                    )
        self.resolve_block_triggers()
        if not self.living():
            return 0
        # At the start of the enemy turn (priority 99, after Poison ticks), Invincible resets.
        for i in list(self.living()):
            if self.enemies[i].invincible is not None:
                self.enemies[i] = replace(self.enemies[i], invincible=None)
        incoming = burn
        retaliation = self.buffs.get("Flame Barrier", 0) + self.buffs.get("Thorns", 0)
        rem_block = self.block
        has_torii = self.has_relic("Torii")
        has_tungsten = self.has_relic("TungstenRod")
        player_intangible = self.buffs.get("IntangiblePlayer", 0) > 0
        buf_charges = self.buffs.get("Buffer", 0)
        effective_unblocked = 0
        if burn > 0:
            b_hit = min(burn, 1) if player_intangible else burn
            b_unblocked = max(0, b_hit - rem_block)
            rem_block = max(0, rem_block - b_hit)
            if b_unblocked > 0:
                if has_tungsten:
                    b_unblocked = max(0, b_unblocked - 1)
                if b_unblocked > 0 and buf_charges > 0:
                    buf_charges -= 1
                    b_unblocked = 0
                effective_unblocked += b_unblocked
        for i in self.living():
            e = self.enemies[i]
            # Exploder detonates for 30 damage when Explosive reaches 1 at end of turn.
            if e.explosive == 1:
                exp_hit = 1 if player_intangible else 30
                incoming += exp_hit
                exp_unblocked = max(0, exp_hit - rem_block)
                rem_block = max(0, rem_block - exp_hit)
                if exp_unblocked > 0:
                    if has_tungsten:
                        exp_unblocked = max(0, exp_unblocked - 1)
                    if exp_unblocked > 0 and buf_charges > 0:
                        buf_charges -= 1
                        exp_unblocked = 0
                    effective_unblocked += exp_unblocked
            for _ in range(e.hits):
                hit_dmg = e.incoming // e.hits
                if player_intangible and hit_dmg > 1:
                    hit_dmg = 1
                incoming += hit_dmg
                hit_unblocked = max(0, hit_dmg - rem_block)
                rem_block = max(0, rem_block - hit_dmg)
                if hit_unblocked > 0:
                    if has_torii and 2 <= hit_unblocked <= 5:
                        hit_unblocked = 1
                    if has_tungsten:
                        hit_unblocked = max(0, hit_unblocked - 1)
                    if hit_unblocked > 0 and buf_charges > 0:
                        buf_charges -= 1
                        hit_unblocked = 0
                    effective_unblocked += hit_unblocked
                if retaliation:
                    self.deal(i, retaliation)
                    if not self.enemies[i].hp:
                        break
        # Encode Torii/TungstenRod/Buffer/Intangible damage mitigation cleanly back into effective incoming.
        if (
            has_torii
            or has_tungsten
            or player_intangible
            or self.buffs.get("Buffer", 0) > 0
        ):
            incoming = self.block + effective_unblocked
        if incoming > self.block and self.has_relic("Self Forming Clay"):
            self.clay_triggers += 1
        # Surviving enemy end-of-turn Regenerate / Metallicize / Plated Armor.
        for i in self.living():
            e = self.enemies[i]
            if e.regenerate:
                healed = min(e.max_hp - e.hp, e.regenerate) if e.max_hp else e.regenerate
                self.enemies[i] = replace(e, hp=e.hp + max(0, healed))
                e = self.enemies[i]
            if e.metallicize:
                self.enemies[i] = replace(e, block=min(999, e.block + e.metallicize))
                e = self.enemies[i]
            if e.plated_armor:
                self.enemies[i] = replace(e, block=min(999, e.block + e.plated_armor))
        return incoming


def rule_exhausts(card, buffs, relics=()):
    return (
        card.rule.get("exhaust")
        or (card.rule.get("exhaust_base") and not card.level)
        or (card.kind == "skill" and "Corruption" in buffs)
        or (
            card.rule.get("unplayable")
            and card.rule.get("status")
            and any(r == "Medical Kit" for r, _ in relics)
        )
        or (
            card.rule.get("unplayable")
            and card.rule.get("curse")
            and any(r == "Blue Candle" for r, _ in relics)
        )
    )
