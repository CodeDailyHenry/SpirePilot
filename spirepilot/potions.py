"""Acts I-IV combat potion rules and retention (opportunity) costs."""

from dataclasses import dataclass

BOSSES = {
    # Act I
    "SlimeBoss",
    "TheGuardian",
    "Hexaghost",
    # Act II
    "BronzeAutomaton",
    "Champ",
    "TheCollector",
    # Act III
    "AwakenedOne",
    "Donu",
    "Deca",
    "TimeEater",
    # Act IV
    "CorruptHeart",
}

ELITES_AND_BOSSES = {
    # Act I
    "GremlinNob",
    "Lagavulin",
    "Sentry",
    "SlimeBoss",
    "TheGuardian",
    "Hexaghost",
    # Act II
    "BookOfStabbing",
    "GremlinLeader",
    "SlaverBoss",
    "BronzeAutomaton",
    "Champ",
    "TheCollector",
    # Act III
    "GiantHead",
    "Nemesis",
    "Reptomancer",
    "AwakenedOne",
    "Donu",
    "Deca",
    "TimeEater",
    # Act IV (The Ending)
    "SpireShield",
    "SpireSpear",
    "CorruptHeart",
}


@dataclass(frozen=True, slots=True)
class PotionRule:
    name: str
    target: str  # "one", "all", "self"
    kind: str
    cost_normal: int
    cost_boss: int


# Keys verified against POTION_ID constants in desktop-1.0.jar.
POTIONS = {
    "Fire Potion": PotionRule("火焰药水", "one", "damage", 440, 380),
    "Explosive Potion": PotionRule("爆炸药水", "all", "damage", 460, 380),
    "Block Potion": PotionRule("格挡药水", "self", "block", 420, 340),
    "EssenceOfSteel": PotionRule("钢铁精华", "self", "plated", 520, 300),
    "HeartOfIron": PotionRule("铁之心", "self", "metallicize", 520, 300),
    "LiquidBronze": PotionRule("液态青铜", "self", "thorns", 500, 310),
    "Strength Potion": PotionRule("力量药水", "self", "strength", 540, 310),
    "Dexterity Potion": PotionRule("敏捷药水", "self", "dexterity", 540, 310),
    "SteroidPotion": PotionRule("活动肌肉药水", "self", "temp_strength", 420, 340),
    "SpeedPotion": PotionRule("速度药水", "self", "temp_dexterity", 420, 340),
    "Weak Potion": PotionRule("虚弱药水", "one", "weak", 420, 340),
    "FearPotion": PotionRule("恐惧药水", "one", "vulnerable", 440, 340),
    "Ancient Potion": PotionRule("远古药水", "self", "artifact", 460, 350),
    "Energy Potion": PotionRule("能量药水", "self", "energy", 440, 350),
    "BloodPotion": PotionRule("嗜血药水", "self", "blood", 460, 380),
    "Regen Potion": PotionRule("再生药水", "self", "regen", 520, 340),
    "Fruit Juice": PotionRule("果汁", "self", "fruit", 700, 660),
    "Swift Potion": PotionRule("迅捷药水", "self", "draw", 440, 360),
    "AttackPotion": PotionRule("攻击药水", "self", "discover_attack", 440, 350),
    "SkillPotion": PotionRule("技能药水", "self", "discover_skill", 440, 350),
    "PowerPotion": PotionRule("能力药水", "self", "discover_power", 480, 320),
    "ColorlessPotion": PotionRule("无色药水", "self", "discover_colorless", 450, 360),
    "GamblersBrew": PotionRule("赌徒特酿", "self", "gamble", 480, 380),
    "SneckoOil": PotionRule("异蛇之油", "self", "snecko", 500, 400),
    "BlessingOfTheForge": PotionRule("锻造祝福", "self", "upgrade_hand", 480, 360),
    # Silent class potions (verified via desktop-1.0.jar)
    "Poison Potion": PotionRule("毒药水", "one", "poison", 440, 340),
    "CunningPotion": PotionRule("狡诈药水", "self", "cunning", 450, 350),
    "GhostInAJar": PotionRule("罐装幽灵", "self", "intangible", 580, 320),
    # Defect class potions (verified via desktop-1.0.jar)
    "FocusPotion": PotionRule("集中药水", "self", "focus", 540, 310),
    "PotionOfCapacity": PotionRule("扩容药水", "self", "orb_slots", 500, 320),
    "EssenceOfDarkness": PotionRule("暗之精华", "self", "dark_orbs", 540, 310),
    # Watcher class potions (verified via desktop-1.0.jar)
    "BottledMiracle": PotionRule("瓶装奇迹", "self", "miracle", 450, 340),
    "StancePotion": PotionRule("姿态药水", "self", "stance_choose", 480, 360),
    "Ambrosia": PotionRule("仙馔密酒", "self", "divinity", 580, 320),
    # Remaining active vanilla potions (41/41 active; FairyPotion is passive on lethal)
    "CultistPotion": PotionRule("邪教徒药水", "self", "ritual", 560, 290),
    "DuplicationPotion": PotionRule("复制药水", "self", "duplication", 500, 330),
    "DistilledChaos": PotionRule("精炼混沌", "self", "distilled_chaos", 470, 350),
    "ElixirPotion": PotionRule("万灵药水", "self", "elixir", 460, 370),
    "EntropicBrew": PotionRule("混沌药水", "self", "entropic", 540, 420),
    "LiquidMemories": PotionRule("液态记忆", "self", "liquid_memories", 490, 340),
    "SmokeBomb": PotionRule("烟雾弹", "self", "smoke_bomb", 2500, 2500),
}


def is_boss(enemies) -> bool:
    return any(e.id in BOSSES for e in enemies)


def is_elite_or_boss(enemies) -> bool:
    return any(e.id in ELITES_AND_BOSSES for e in enemies)


def is_final_boss(enemies) -> bool:
    return any(e.id == "CorruptHeart" for e in enemies)


def retention_cost(potion_id: str, enemies) -> int:
    rule = POTIONS[potion_id]
    if is_final_boss(enemies):
        # Final encounter of the run: potions have no future value beyond this fight.
        return 60
    return rule.cost_boss if is_elite_or_boss(enemies) else rule.cost_normal
