"""Validate the decision boundary. Never infer absent combat facts."""

import json
from dataclasses import dataclass
from pathlib import Path

from .capabilities import check_combat

CARDS = json.loads(Path(__file__).with_name("cards.json").read_text(encoding="utf-8"))
# Passive modifiers already reflected in the snapshot, outside the turn, or modeled explicitly.
RELICS = {
    "Burning Blood",
    "Calipers",
    "Vajra",
    "Anchor",
    "Bag of Marbles",
    "Oddly Smooth Stone",
    "Lantern",
    "Strawberry",
    "Pear",
    "Mango",
    "Bag of Preparation",
    "Happy Flower",
    "Art of War",
    "Golden Idol",
    "CeramicFish",
    "Question Card",
    "Omamori",
    "Old Coin",
    "PreservedInsect",
    "Potion Belt",
    "Dream Catcher",
    "MealTicket",
    "Matryoshka",
    "Regal Pillow",
    "War Paint",
    "Whetstone",
    "Empty Cage",
    "NeowsBlessing",
    "Black Blood",
    "Singing Bowl",
    "Sozu",
    "WingedGreaves",
    "Fusion Hammer",
    "Coffee Dripper",
    "Pantograph",
    "Membership Card",
    "Smiling Mask",
    "Cursed Key",
    "Philosopher's Stone",
    "Ectoplasm",
    "SlaversCollar",
    "Tiny House",
    "Molten Egg 2",
    "Toxic Egg 2",
    "Frozen Egg 2",
    # Stage B Act I combat relics (verified via desktop-1.0.jar)
    "Paper Frog",
    "Champion Belt",
    "Red Skull",
    "Charon's Ashes",
    "Orichalcum",
    "Bronze Scales",
    "Mercury Hourglass",
    "Self Forming Clay",
    "HornCleat",
    "CaptainsWheel",
    "ClockworkSouvenir",
    "Blood Vial",
    "SacredBark",
    "Shuriken",
    "Kunai",
    "Ornamental Fan",
    "Pen Nib",
    "Nunchaku",
    "InkBottle",
    "Dead Branch",
    # Act I-III Boss, Event, Shrine & Cross-Act Relics (verified via desktop-1.0.jar)
    "Akabeko",
    "Ancient Tea Set",
    "Astrolabe",
    "Bird Faced Urn",
    "Black Star",
    "Bloody Idol",
    "Blue Candle",
    "Boot",
    "Bottled Flame",
    "Bottled Lightning",
    "Bottled Tornado",
    "Brimstone",
    "Busted Crown",
    "Calling Bell",
    "Cauldron",
    "Centennial Puzzle",
    "Chemical X",
    "Circlet",
    "CultistMask",
    "Darkstone Periapt",
    "Discerning Monocle",
    "DollysMirror",
    "Du-Vu Doll",
    "Enchiridion",
    "Eternal Feather",
    "FaceOfCleric",
    "FossilizedHelix",
    "Frozen Eye",
    "Gambling Chip",
    "Ginger",
    "Girya",
    "Gremlin Horn",
    "GremlinMask",
    "HandDrill",
    "Ice Cream",
    "Incense Burner",
    "Juzu Bracelet",
    "Lee's Waffle",
    "Letter Opener",
    "Lizard Tail",
    "Magic Flower",
    "Mark of Pain",
    "Mark of the Bloom",
    "MawBank",
    "Meat on the Bone",
    "Medical Kit",
    "Mummified Hand",
    "MutagenicStrength",
    "Necronomicon",
    "Nilry's Codex",
    "Nloth's Gift",
    "NlothsMask",
    "Odd Mushroom",
    "OrangePellets",
    "Orrery",
    "Pandora's Box",
    "Peace Pipe",
    "Pocketwatch",
    "Prayer Wheel",
    "Red Mask",
    "Runic Cube",
    "Runic Pyramid",
    "Shovel",
    "Sling",
    "Snecko Eye",
    "Spirit Poop",
    "SsserpentHead",
    "StoneCalendar",
    "Strange Spoon",
    "StrikeDummy",
    "Sundial",
    "The Courier",
    "TheAbacus",
    "Thread and Needle",
    "Tiny Chest",
    "Toolbox",
    "Torii",
    "Toy Ornithopter",
    "TungstenRod",
    "Turnip",
    "Unceasing Top",
    "Velvet Choker",
    "WarpedTongs",
    "White Beast Statue",
    # Silent class relics (verified via desktop-1.0.jar)
    "Ring of the Snake",
    "Ring of the Serpent",
    "WristBlade",
    "Paper Crane",
    "Snake Skull",
    "HoveringKite",
    "Tough Bandages",
    "Tingsha",
    "The Specimen",
    "TwistedFunnel",
    "Ninja Scroll",
    # Defect class relics (verified via desktop-1.0.jar)
    "Cracked Core",
    "FrozenCore",
    "DataDisk",
    "Cables",
    "Emotion Chip",
    "Inserter",
    "Nuclear Battery",
    "Runic Capacitor",
    "Symbiotic Virus",
    # Watcher class relics (verified via desktop-1.0.jar)
    "PureWater",
    "HolyWater",
    "Damaru",
    "Yang",
    "GoldenEye",
    "CloakClasp",
    "Melange",
    "TeardropLocket",
    "VioletLotus",
    # Remaining vanilla relics (verified via desktop-1.0.jar; Runic Dome excluded by design)
    "PrismaticShard",
    "Red Circlet",
}
ENEMIES = {
    # Act I (Exordium: 25)
    "Cultist",
    "JawWorm",
    "FuzzyLouseNormal",
    "FuzzyLouseDefensive",
    "AcidSlime_S",
    "AcidSlime_M",
    "AcidSlime_L",
    "SpikeSlime_S",
    "SpikeSlime_M",
    "SpikeSlime_L",
    "SlaverRed",
    "SlaverBlue",
    "Looter",
    "Sentry",
    "GremlinFat",
    "GremlinThief",
    "GremlinTsundere",
    "GremlinWarrior",
    "GremlinWizard",
    "FungiBeast",
    "GremlinNob",
    "Lagavulin",
    "SlimeBoss",
    "TheGuardian",
    "Hexaghost",
    # Act II (The City: 20, verified via desktop-1.0.jar)
    "BanditBear",
    "BanditLeader",
    "BanditChild",
    "BookOfStabbing",
    "BronzeAutomaton",
    "BronzeOrb",
    "Byrd",
    "Centurion",
    "Champ",
    "Chosen",
    "GremlinLeader",
    "Healer",
    "Mugger",
    "Shelled Parasite",
    "SnakePlant",
    "Snecko",
    "SphericGuardian",
    "SlaverBoss",
    "TheCollector",
    "TorchHead",
    # Act III (The Beyond: 17, verified via desktop-1.0.jar)
    "AwakenedOne",
    "Darkling",
    "Deca",
    "Donu",
    "Exploder",
    "GiantHead",
    "Maw",
    "Nemesis",
    "Orb Walker",
    "Reptomancer",
    "Repulsor",
    "Dagger",
    "Spiker",
    "Serpent",
    "TimeEater",
    "Transient",
    "WrithingMass",
    # Act IV (The Ending: 3, verified via desktop-1.0.jar)
    "CorruptHeart",
    "SpireShield",
    "SpireSpear",
}
# Vanilla Acts I-III enemies whose legitimate non-attacking intent uses Intent.UNKNOWN.
UNKNOWN_INTENT_ENEMIES = {
    # Act I
    "AcidSlime_L",
    "SpikeSlime_L",
    "SlimeBoss",
    "Hexaghost",
    "GremlinWizard",
    # Act II
    "BanditLeader",
    "BronzeAutomaton",
    "Byrd",
    "GremlinLeader",
    "TheCollector",
    # Act III
    "AwakenedOne",
    "Darkling",
    "Exploder",
    "Reptomancer",
}
ATTACKS = {"ATTACK", "ATTACK_BUFF", "ATTACK_DEBUFF", "ATTACK_DEFEND"}
PASSIVE = {
    "BUFF",
    "DEBUFF",
    "STRONG_DEBUFF",
    "DEFEND",
    "DEFEND_BUFF",
    "DEFEND_DEBUFF",
    "ESCAPE",
    "SLEEP",
    "STUN",
}
PLAYER_EXTRA_POWERS = {
    "No Draw",
    "Thorns",
    "Pen Nib",
    "Next Turn Block",
    "Artifact",
    "Entangled",
    "DexLoss",
    "Regeneration",
    "Plated Armor",
    "Vigor",
    "Buffer",
    "Blur",
    "Double Damage",
    "FreeAttackPower",
    "Ritual",
    # Acts II-III player powers (verified via desktop-1.0.jar)
    "Hex",
    "Confusion",
    "Constricted",
    "Draw Reduction",
    "NoBlockPower",
    "IntangiblePlayer",
    "EndTurnDeath",
    "Energized",
    "Phantasmal",
    "Mayhem",
    "Magnetism",
    "Panache",
    "Sadistic",
    "TheBomb",
    "Surrounded",
    # Silent player powers (verified via desktop-1.0.jar)
    "Accuracy",
    "After Image",
    "Thousand Cuts",
    "Envenom",
    "Noxious Fumes",
    "Infinite Blades",
    "Retain Cards",
    "Burst",
    "Wraith Form v2",
    "Tools Of The Trade",
    "Draw Card",
    "Night Terror",
    "DuplicationPower",
    # Defect player powers (verified via desktop-1.0.jar)
    "Bias",
    "Echo Form",
    "Electro",
    "StaticDischarge",
    "Loop",
    "Creative AI",
    "Heatsink",
    "Storm",
    "Amplify",
    "Hello",
    "Repair",
    "EnergizedBlue",
    "Rebound",
    "Equilibrium",
    "Conserve",
    "Draw",
    # Watcher player powers (verified via desktop-1.0.jar)
    "Mantra",
    "Adaptation",
    "Controlled",
    "Nirvana",
    "LikeWaterPower",
    "DevaForm",
    "DevotionPower",
    "EstablishmentPower",
    "BattleHymn",
    "Study",
    "WireheadingPower",
    "OmegaPower",
    "MasterRealityPower",
    "WaveOfTheHandPower",
    "CannotChangeStancePower",
    "WrathNextTurnPower",
    "Collect",
    "NoSkills",
    "EnergyDownPower",
    "AngelForm",
    "Vault",
}
ENEMY_POWERS = {
    "Strength",
    "Vulnerable",
    "Curl Up",
    "Ritual",
    "Weakened",
    "Thievery",
    "Artifact",
    "Spore Cloud",
    "Split",
    "Angry",
    "Anger",
    "Metallicize",
    "Regenerate",
    "Mode Shift",
    "Sharp Hide",
    # Acts II-III enemy powers (verified via desktop-1.0.jar)
    "Flight",
    "Malleable",
    "Barricade",
    "Plated Armor",
    "Painful Stabs",
    "Minion",
    "Stasis",
    "Slow",
    "Time Warp",
    "Curiosity",
    "Unawakened",
    "Life Link",
    "Explosive",
    "Fading",
    "Shifting",
    "Intangible",
    "Compulsive",
    "Thorns",
    "Generic Strength Up Power",
    # Silent enemy powers (verified via desktop-1.0.jar)
    "Poison",
    "Choked",
    "CorpseExplosionPower",
    "Shackled",
    # Defect enemy powers (verified via desktop-1.0.jar)
    "Lockon",
    # Watcher enemy powers (verified via desktop-1.0.jar)
    "BlockReturnPower",
    "PathToVictoryPower",
    # Act IV (The Ending) enemy powers (verified via desktop-1.0.jar)
    "Invincible",
    "BeatOfDeath",
    "BackAttack",
}
ORB_KINDS = {"Lightning", "Frost", "Dark", "Plasma"}
STANCES = {"Neutral", "Calm", "Wrath", "Divinity"}


class Unsupported(ValueError):
    """No advice until a valid snapshot arrives."""


@dataclass(frozen=True, slots=True)
class Card:
    slot: int
    id: str
    cost: int
    upgrades: int
    rampage: int = 0
    extra_block: int = 0
    magic: int = 0

    @property
    def rule(self):
        return CARDS[self.id]

    @property
    def name(self):
        suffix = (
            f"+{self.upgrades}"
            if self.id == "Searing Blow" and self.upgrades
            else "+" * self.upgrades
        )
        return self.rule["name"] + suffix

    @property
    def kind(self):
        rule = self.rule
        if rule.get("unplayable"):
            return "other"
        if rule.get("status"):
            return "status"
        if "damage" in rule or rule.get("use_block"):
            return "attack"
        return "power" if rule.get("power") else "skill"

    @property
    def level(self):
        return min(self.upgrades, 1)

    @property
    def base_damage(self):
        if self.id == "Searing Blow":
            return 12 + self.upgrades * (self.upgrades + 7) // 2
        return max(0, self.rule["damage"][self.level] + self.rampage)

    @property
    def base_block(self):
        return max(0, self.rule["block"][self.level] + self.extra_block)


@dataclass(frozen=True, slots=True)
class Orb:
    kind: str
    evoke: int
    passive: int


@dataclass(frozen=True, slots=True)
class Potion:
    slot: int
    id: str
    name: str
    potency: int
    usable: bool
    target_required: bool


@dataclass(frozen=True, slots=True)
class Enemy:
    name: str
    hp: int
    block: int
    incoming: int
    vulnerable: int
    curl: int
    artifact: int = 0
    hits: int = 0
    weak: int = 0
    # Raw per-hit damage after Strength, before Weak and Vulnerable.
    attack: int = 0
    ambiguous: bool = False
    disarmed: int = 0
    stripped: int = 0
    id: str = ""
    max_hp: int = 0
    intent: str = ""
    spore_cloud: int = 0
    split: bool = False
    angry: int = 0
    anger: int = 0
    metallicize: int = 0
    regenerate: int = 0
    mode_shift: int = 0
    sharp_hide: int = 0
    flight: int = 0
    malleable: int = 0
    plated_armor: int = 0
    slow: int = 0
    time_warp: int = 0
    curiosity: int = 0
    unawakened: bool = False
    life_link: bool = False
    explosive: int = 0
    shifting: bool = False
    intangible: int = 0
    compulsive: bool = False
    thorns: int = 0
    barricade: bool = False
    poison: int = 0
    choked: int = 0
    corpse_explosion: int = 0
    lockon: int = 0
    block_return: int = 0
    mark: int = 0
    invincible: int | None = None
    beat_of_death: int = 0
    back_attack: bool = False


@dataclass(frozen=True, slots=True)
class State:
    hp: int
    energy: int
    block: int
    strength: int
    dexterity: int
    weak: bool
    frail: bool
    hand: tuple[Card, ...]
    enemies: tuple[Enemy, ...]
    max_hp: int
    initial_hp: int
    vulnerable: bool
    buffs: tuple[tuple[str, int], ...]
    strike_count: int | None
    draw_count: int | None
    discard_count: int | None
    exhume_count: int | None
    relics: tuple[tuple[str, int], ...] = ()
    flex: int = 0
    initial_enemy_hp: int = 0
    initial_perm_strength: int = 0
    initial_dexterity: int = 0
    initial_buffs: tuple[tuple[str, int], ...] = ()
    initial_debuffs: tuple[tuple[int, int], ...] = ()
    cards_played: int | None = None
    red_skull_active: bool = False
    clay_triggers: int = 0
    potions: tuple[Potion, ...] = ()
    potion_cost: int = 0
    pending: tuple[str, ...] = ()
    opaque: bool = False
    info_draws: int = 0
    info_bonus: int = 0
    setup: int = 0
    max_hp_gain: int = 0
    time_warp_ended: bool = False
    attacks_played: int = 0
    discarded_this_turn: int = 0
    kite_used: bool = False
    orbs: tuple[Orb, ...] = ()
    orb_slots: int = 0
    focus: int = 0
    initial_focus: int = 0
    frost_channeled: int = 0
    lightning_channeled: int = 0
    echo_used: int = 0
    stance: str = "Neutral"
    mantra_gained: int = 0
    last_card_type: str = ""
    vaulted: bool = False
    turn_ended: bool = False
    escaped: bool = False
    panache_damage: int = 0
    the_bombs: tuple[tuple[int, int], ...] = ()

    def has_relic(self, rid: str) -> bool:
        return any(name == rid for name, _ in self.relics)

    def relic_counter(self, rid: str) -> int | None:
        for name, count in self.relics:
            if name == rid:
                return count
        return None


def intent_damage(
    base,
    weak,
    vulnerable,
    odd_mushroom=False,
    paper_crane=False,
    wrath=False,
    back_attack=False,
):
    weak_num = 12 if (weak and paper_crane) else (15 if weak else 20)
    vuln_num = 5 if (vulnerable and odd_mushroom) else (6 if vulnerable else 4)
    stance_num = 2 if wrath else 1
    if back_attack:
        # Matches AbstractMonster.calculateDamage: tmp = (float)((int)(tmp * 1.5f)).
        return max(0, base) * stance_num * weak_num * vuln_num * 3 // 160
    return max(0, base) * stance_num * weak_num * vuln_num // 80


def attack_damage(
    base,
    weak,
    vulnerable,
    paper_frog=False,
    pen_nib=False,
    double_damage=False,
    stance="Neutral",
):
    stance_mult = 3 if stance == "Divinity" else (2 if stance == "Wrath" else 1)
    num = (
        max(0, base)
        * stance_mult
        * (2 if pen_nib else 1)
        * (2 if double_damage else 1)
        * (3 if weak else 4)
        * (7 if (vulnerable and paper_frog) else 6 if vulnerable else 4)
    )
    return num // 16


def _number(obj, key, low=0, high=9999):
    value = obj[key]
    if type(value) is not int or not low <= value <= high:
        raise Unsupported(f"数值异常 · {key}")
    return value


def _text(obj, key):
    value = obj[key]
    if not isinstance(value, str) or not 0 < len(value) <= 512:
        raise Unsupported(f"文本异常 · {key}")
    return value


def _items(obj, key, limit):
    values = obj[key]
    if not isinstance(values, list) or len(values) > limit:
        raise Unsupported(f"列表异常 · {key}")
    if not all(isinstance(v, dict) for v in values):
        raise Unsupported(f"条目异常 · {key}")
    return values


def _is_the_bomb_power(key: str) -> bool:
    return key == "TheBomb" or (key.startswith("TheBomb") and key[7:].isdigit())


def _powers(obj, allowed, *, allow_bomb_suffix=False):
    values = obj["powers"]
    if not isinstance(values, dict):
        raise Unsupported("状态列表异常")
    for key in values:
        if key not in allowed and not (allow_bomb_suffix and _is_the_bomb_power(key)):
            raise Unsupported(f"暂未支持状态 · {key}")
        low = (
            -999
            if key
            in {
                "Strength",
                "Dexterity",
                "DexLoss",
                "Wraith Form v2",
                "Focus",
                "Shackled",
            }
            else 0
        )
        if key in {
            "Barricade",
            "Corruption",
            "No Draw",
            "Split",
            "Entangled",
            "Confusion",
            "Minion",
            "Painful Stabs",
            "Stasis",
            "Malleable",
            "Unawakened",
            "Life Link",
            "Shifting",
            "Compulsive",
            "Surrounded",
            "BackAttack",
            "EndTurnDeath",
            "Electro",
            "Conserve",
            "CannotChangeStancePower",
            "MasterRealityPower",
            "NoSkills",
            "WrathNextTurnPower",
            "Vault",
        }:
            low = -1
        _number(values, key, low)
    return values


def _enemy(obj, vulnerable, odd_mushroom=False, paper_crane=False, wrath=False):
    kind = _text(obj, "id")
    if kind not in ENEMIES:
        raise Unsupported(f"暂未支持敌人 · {kind}")
    powers = _powers(obj, ENEMY_POWERS)
    intent = _text(obj, "intent")
    damage = _number(obj, "damage")
    hits = _number(obj, "hits", 0, 100)
    passive = intent in PASSIVE or (
        intent == "UNKNOWN" and kind in UNKNOWN_INTENT_ENEMIES
    )
    if intent in ATTACKS:
        if not hits:
            raise Unsupported("缺少攻击次数")
    elif not passive or hits or damage:
        raise Unsupported(f"无法确定意图 · {intent}")
    # Preserve the displayed value exactly. Inverting rounded Weak damage may
    # yield two possibilities, so flag subsequent changes to that intent.
    weak = powers.get("Weakened", 0)
    back_attack = "BackAttack" in powers
    weak_num = 12 if (weak and paper_crane) else (15 if weak else 20)
    vuln_num = 5 if (vulnerable and odd_mushroom) else (6 if vulnerable else 4)
    stance_num = 2 if wrath else 1
    denom = 160 if back_attack else 80
    mult = stance_num * weak_num * vuln_num * (3 if back_attack else 1)
    base = (damage * denom + mult - 1) // mult
    ambiguous = (
        intent_damage(
            base, weak, vulnerable, odd_mushroom, paper_crane, wrath, back_attack
        )
        != damage
        or intent_damage(
            base + 1, weak, vulnerable, odd_mushroom, paper_crane, wrath, back_attack
        )
        == damage
    )
    if "attack_base" in obj:
        base = _number(obj, "attack_base")
        if (
            intent_damage(
                base, weak, vulnerable, odd_mushroom, paper_crane, wrath, back_attack
            )
            != damage
        ):
            raise Unsupported("攻击基础值与面板不符")
        ambiguous = False
    hp = _number(obj, "hp", 1)
    max_hp = _number(obj, "max_hp", hp) if "max_hp" in obj else hp
    return Enemy(
        _text(obj, "name"),
        hp,
        _number(obj, "block"),
        damage * hits,
        powers.get("Vulnerable", 0),
        powers.get("Curl Up", 0),
        powers.get("Artifact", 0),
        hits,
        weak,
        base,
        ambiguous,
        0,
        0,
        kind,
        max_hp,
        intent,
        powers.get("Spore Cloud", 0),
        "Split" in powers,
        powers.get("Angry", 0),
        powers.get("Anger", 0),
        powers.get("Metallicize", 0),
        powers.get("Regenerate", 0),
        powers.get("Mode Shift", 0),
        powers.get("Sharp Hide", 0),
        powers.get("Flight", 0),
        powers.get("Malleable", 0),
        powers.get("Plated Armor", 0),
        max(0, powers.get("Slow", 0)),
        max(0, powers.get("Time Warp", 0)),
        powers.get("Curiosity", 0),
        "Unawakened" in powers,
        "Life Link" in powers,
        powers.get("Explosive", 0),
        "Shifting" in powers,
        powers.get("Intangible", 0),
        "Compulsive" in powers,
        powers.get("Thorns", 0),
        "Barricade" in powers,
        powers.get("Poison", 0),
        powers.get("Choked", 0),
        powers.get("CorpseExplosionPower", 0),
        powers.get("Lockon", 0),
        powers.get("BlockReturnPower", 0),
        powers.get("PathToVictoryPower", 0),
        powers["Invincible"] if "Invincible" in powers else None,
        powers.get("BeatOfDeath", 0),
        back_attack,
    )


def _parse(obj):
    _text(obj, "run")
    character = _text(obj, "character")
    check_combat(character, _number(obj, "act", 1), Unsupported)
    _number(obj, "floor", 1)
    _number(obj, "turn", 1)
    _number(obj, "ascension", 0, 20)
    player = obj["player"]
    hp = _number(player, "hp", 1, _number(player, "max_hp", 1))
    base_powers = {
        "Strength",
        "Dexterity",
        "Frail",
        "Weakened",
        "Vulnerable",
        "Flex",
        "Focus",
    }
    powers = _powers(
        player,
        base_powers
        | PLAYER_EXTRA_POWERS
        | {cid for cid, rule in CARDS.items() if "buff" in rule},
        allow_bomb_suffix=True,
    )
    buffs = {}
    fallback_bombs = []
    for key, amount in powers.items():
        if key not in base_powers:
            if _is_the_bomb_power(key):
                if amount > 0:
                    fallback_bombs.append((amount, 40))
                continue
            if not amount:
                raise Unsupported(f"状态层数异常 · {key}")
            buffs[key] = amount if key == "Wraith Form v2" else max(1, amount)
    panache_damage = (
        _number(player, "panache_damage", 0, 9999)
        if "panache_damage" in player
        else (10 if "Panache" in buffs else 0)
    )
    the_bombs = []
    if "the_bombs" in player:
        for b in _items(player, "the_bombs", 20):
            the_bombs.append(
                (_number(b, "turns", 1, 99), _number(b, "damage", 1, 9999))
            )
    else:
        the_bombs = fallback_bombs
    if "Combust" in powers:
        total = powers["Combust"]
        # Each active copy deals 5 or 7. Never assume one life for a stack.
        costs = [
            n
            for n in range((total + 6) // 7, total // 5 + 1)
            if (total - 5 * n) % 2 == 0
        ]
        if "combust_cost" in player:
            costs = [n for n in costs if n == _number(player, "combust_cost", 1)]
        if len(costs) != 1:
            raise Unsupported("无法确定自燃的生命代价")
        buffs["combust_cost"] = costs[0]
    relics = []
    for relic in _items(obj, "relics", 128):
        rid = _text(relic, "id")
        if rid not in RELICS:
            raise Unsupported(f"暂未支持遗物 · {rid}")
        counter = _number(relic, "counter", -9999, 999999)
        relics.append((rid, counter))
        if rid == "Pen Nib" and counter == 9 and "Pen Nib" not in buffs:
            buffs["Pen Nib"] = 1
    hand = []
    for slot, item in enumerate(_items(obj, "hand", 10), 1):
        cid = _text(item, "id")
        if cid not in CARDS:
            raise Unsupported(f"暂未支持手牌 · {item.get('name') or cid}")
        if CARDS[cid].get("x_cost"):
            cost = _number(item, "cost", -1, -1)
        elif (
            "Corruption" in buffs
            and type(item["cost"]) is int
            and item["cost"] == -9
            and Card(slot, cid, 0, 0).kind == "skill"
        ):
            cost = 0
        else:
            cost = _number(item, "cost", -2 if CARDS[cid].get("unplayable") else 0, 999)
        level = _number(item, "upgrades", 0, 100 if cid == "Searing Blow" else 1)
        if cid == "Rampage" and "base_damage" in item:
            rampage = _number(item, "base_damage", 8) - 8
        elif cid == "Glass Knife" and "base_damage" in item:
            default_gk = CARDS[cid]["damage"][min(level, 1)]
            rampage = _number(item, "base_damage", 0) - default_gk
        elif CARDS[cid].get("dynamic_damage") and "base_damage" in item:
            default_d = CARDS[cid]["damage"][min(level, 1)]
            rampage = _number(item, "base_damage", 0) - default_d
        else:
            rampage = 0
        if CARDS[cid].get("dynamic_block") and "base_block" in item:
            default_b = CARDS[cid]["block"][min(level, 1)]
            extra_block = _number(item, "base_block", 0) - default_b
        else:
            extra_block = 0
        magic = _number(item, "base_magic", -99, 999) if "base_magic" in item else 0
        card = Card(slot, cid, cost, level, rampage, extra_block, magic)
        for stat in ("damage", "block"):
            field = "base_" + stat
            if (
                field in item
                and stat in CARDS[cid]
                and not CARDS[cid].get("dynamic_" + stat)
            ):
                expected = (
                    card.base_damage
                    if stat == "damage"
                    else card.base_block
                )
                if _number(item, field, -999) != expected:
                    raise Unsupported(f"基础属性不符 · {CARDS[cid]['name']} · {field}")
        hand.append(card)
    cards_played = (
        _number(obj, "cards_played", 0, 999) if "cards_played" in obj else None
    )
    if any(c.id == "Normality" for c in hand) and cards_played is None:
        raise Unsupported("手牌含凡庸且缺少本回合已出牌数，请更新采集器")
    potions = []
    if "potions" in obj:
        for item in _items(obj, "potions", 10):
            if item.get("id") in (None, "", "Potion Slot"):
                continue
            pid = _text(item, "id")
            slot = _number(item, "slot", 0, 9)
            name = _text(item, "name") if "name" in item else pid
            potency = _number(item, "potency", -99, 9999)
            usable = item.get("usable", True)
            target_required = item.get("target_required", False)
            if type(usable) is not bool or type(target_required) is not bool:
                raise Unsupported("药水标志异常")
            potions.append(Potion(slot, pid, name, potency, usable, target_required))
    stance = _text(obj, "stance") if "stance" in obj else "Neutral"
    if stance not in STANCES:
        raise Unsupported(f"暂未支持姿态 · {stance}")
    wrath = stance == "Wrath"
    vulnerable = bool(powers.get("Vulnerable"))
    odd_mushroom = any(r == "Odd Mushroom" for r, _ in relics)
    paper_crane = any(r == "Paper Crane" for r, _ in relics)
    enemies = tuple(
        _enemy(e, vulnerable, odd_mushroom, paper_crane, wrath)
        for e in _items(obj, "enemies", 5)
    )
    if not enemies:
        raise Unsupported("没有存活敌人")
    strikes = sum(1 for c in hand if c.rule.get("strike"))
    strength = powers.get("Strength", 0)
    dexterity = powers.get("Dexterity", 0)
    flex = powers.get("Flex", 0)
    sorted_buffs = tuple(sorted(buffs.items()))
    relic_tuple = tuple(relics)
    red_skull_active = any(r == "Red Skull" for r, _ in relic_tuple) and (
        hp <= player["max_hp"] // 2
    )
    attacks_played = (
        _number(obj, "attacks_played", 0, 999) if "attacks_played" in obj else 0
    )
    discarded_this_turn = (
        _number(obj, "discarded_this_turn", 0, 999)
        if "discarded_this_turn" in obj
        else 0
    )
    focus = powers.get("Focus", 0)
    orbs = []
    if "orbs" in obj:
        for orb_item in _items(obj, "orbs", 10):
            raw_oid = orb_item.get("id")
            if raw_oid in (None, "", "Empty"):
                continue
            oid = _text(orb_item, "id")
            if oid not in ORB_KINDS:
                raise Unsupported(f"暂未支持充能球 · {oid}")
            orbs.append(
                Orb(
                    oid,
                    _number(orb_item, "evoke", 0, 9999),
                    _number(orb_item, "passive", 0, 9999),
                )
            )
    default_slots = 3 if character == "DEFECT" else 0
    orb_slots = (
        _number(obj, "orb_slots", 0, 10) if "orb_slots" in obj else default_slots
    )
    orb_slots = max(orb_slots, len(orbs))
    frost_channeled = (
        _number(obj, "frost_channeled", 0, 999) if "frost_channeled" in obj else 0
    )
    lightning_channeled = (
        _number(obj, "lightning_channeled", 0, 999)
        if "lightning_channeled" in obj
        else 0
    )
    echo_used = (cards_played or 0) if "Echo Form" in buffs else 0
    mantra_gained = (
        _number(obj, "mantra_gained", 0, 999) if "mantra_gained" in obj else 0
    )
    last_card_type = (
        _text(obj, "last_card_type")
        if "last_card_type" in obj and obj["last_card_type"]
        else ""
    )
    return State(
        hp,
        _number(player, "energy", 0, 99),
        _number(player, "block", 0, 999),
        strength,
        dexterity,
        bool(powers.get("Weakened")),
        bool(powers.get("Frail")),
        tuple(hand),
        enemies,
        player["max_hp"],
        hp,
        vulnerable,
        sorted_buffs,
        _number(obj, "strike_count", strikes) if "strike_count" in obj else None,
        _number(obj, "draw_count") if "draw_count" in obj else None,
        _number(obj, "discard_count") if "discard_count" in obj else None,
        _number(obj, "exhume_count") if "exhume_count" in obj else None,
        relic_tuple,
        flex,
        sum(e.hp for e in enemies),
        strength - flex,
        dexterity,
        sorted_buffs,
        tuple((e.vulnerable, e.weak) for e in enemies),
        cards_played,
        red_skull_active,
        0,
        tuple(potions),
        attacks_played=attacks_played,
        discarded_this_turn=discarded_this_turn,
        kite_used=discarded_this_turn > 0,
        orbs=tuple(orbs),
        orb_slots=orb_slots,
        focus=focus,
        initial_focus=focus,
        frost_channeled=frost_channeled,
        lightning_channeled=lightning_channeled,
        echo_used=echo_used,
        stance=stance,
        mantra_gained=mantra_gained,
        last_card_type=last_card_type,
        panache_damage=panache_damage,
        the_bombs=tuple(the_bombs),
    )


def parse_state(data) -> State:
    try:
        return _parse(data)
    except (KeyError, TypeError, IndexError) as exc:
        raise Unsupported(f"局面字段缺失或格式错误 · {exc}") from exc
