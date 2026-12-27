"""Acts I-III Ironclad combat potion rules and retention (opportunity) costs."""

from dataclasses import dataclass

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
}


def is_elite_or_boss(enemies) -> bool:
    return any(e.id in ELITES_AND_BOSSES for e in enemies)


def retention_cost(potion_id: str, enemies) -> int:
    rule = POTIONS[potion_id]
    return rule.cost_boss if is_elite_or_boss(enemies) else rule.cost_normal
