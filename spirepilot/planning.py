"""Conservative, deterministic comparisons for visible Act I choices."""

from dataclasses import dataclass

from .builds import UNREMOVABLE, Plan, Strategy
from .capabilities import check_scene
from .model import Unsupported, _items, _number, _text
from .routes import routes

TITLES = {
    "neow": "鲸鱼开局",
    "map": "地图选路",
    "combat_reward": "战后奖励",
    "card_reward": "卡牌奖励",
    "boss_relic": "首领遗物",
    "chest": "宝箱",
    "proceed": "继续前进",
    "campfire": "篝火",
    "shop": "商店",
    "event": "事件",
    "upgrade": "选择升级",
    "remove": "选择移除",
    "transform": "选择变化",
}
GRID_SCENES = {"upgrade", "remove", "transform"}
PARTIAL_SCENES = GRID_SCENES | {"card_reward", "shop", "boss_relic"}


@dataclass(frozen=True)
class Option:
    label: str
    reason: str
    enabled: bool
    path: tuple[str, ...] = ()
    columns: tuple[int, ...] = ()


@dataclass(frozen=True)
class Advice:
    scene: str
    options: tuple[Option, ...]
    pick: int | None
    note: str
    strategy: Strategy
    build: str
    partial: bool
    tied: tuple[int, ...]

    @property
    def recommendation(self):
        prefix = "已知选项中" if self.partial else ""
        return prefix + ("并列首选" if self.tied else "首选")

    @property
    def best(self):
        return self.options[self.pick] if self.pick is not None else None


def historical(saved):
    """Describe the recorded answer without inferring missing strategy or player actions."""
    if not isinstance(saved, dict):
        return "当时 · 未保存实时建议"
    try:
        mode = saved.get("strategy")
        title = Strategy(**mode).label if mode else "旧版未记录策略"
        pick = saved.get("pick")
        if pick is None:
            return f"当时 · {title} · 无首选  {saved.get('note', '')}"
        if type(pick) is not int or pick < 0:
            raise ValueError
        option = saved["options"][pick]
        prefix = "仅比较已知项 · " if saved.get("partial") else ""
        tied = (
            ("并列第 " + "、".join(str(i + 1) for i in saved["tied"]) + " 项 · ")
            if saved.get("tied")
            else ""
        )
        return f"当时 · {title} · {prefix}{tied}第 {pick + 1} 项 {option['label']}\n{option['reason']}"
    except (KeyError, TypeError, ValueError, IndexError):
        return "当时 · 保存的建议无法解读"


NEOW = {
    "REMOVE_CARD": (72, "精简初始牌组，保留初始遗物。"),
    "REMOVE_TWO": (93, "一次精简两张牌，后续更容易抽到关键牌。"),
    "TRANSFORM_CARD": (63, "变化基础牌有提升空间，结果随机。"),
    "TRANSFORM_TWO_CARDS": (89, "可替换两张基础牌，结果随机。"),
    "UPGRADE_CARD": (70, "提前强化常用牌，可优先考虑痛击。"),
    "THREE_CARDS": (66, "从候选牌中挑选，优先补第一章的输出。"),
    "ONE_RANDOM_RARE_CARD": (57, "随机稀有牌可能暂时缺少配合。"),
    "THREE_RARE_CARDS": (94, "可以挑选稀有牌，未知具体牌面。"),
    "RANDOM_COLORLESS": (55, "无色牌可能补充功能，候选牌面未知。"),
    "RANDOM_COLORLESS_2": (73, "稀有无色牌的效果取决于实际候选。"),
    "THREE_SMALL_POTIONS": (59, "药水能缓解前期战斗压力，具体种类随机。"),
    "RANDOM_COMMON_RELIC": (78, "尽早获得持续收益，随机遗物的价值有差异。"),
    "ONE_RARE_RELIC": (90, "稀有遗物有成长潜力，具体效果随机。"),
    "TEN_PERCENT_HP_BONUS": (69, "提高生存余量，保留金币和初始牌组。"),
    "TWENTY_PERCENT_HP_BONUS": (85, "增加生命上限，提高生存余量。"),
    "HUNDRED_GOLD": (68, "提高首次进店时的购买力，需经过商店兑现。"),
    "TWO_FIFTY_GOLD": (95, "可以规划较早进店，购买力提升明显。"),
    "THREE_ENEMY_KILL": (71, "降低前三场战斗压力，能否利用到精英取决于路线。"),
    "BOSS_RELIC": (49, "放弃初始遗物的战后回复，随机首领遗物存在风险。"),
}


def _neow(kind, obj, hp_ratio, gold):
    cost = _text(obj, "drawback")
    costs = {
        "NONE": (0, ""),
        "NO_GOLD": (min(50, gold // 4), f"将失去 {gold} 金币。"),
        "CURSE": (28, "诅咒会影响抽牌。"),
        "TEN_PERCENT_HP_LOSS": (16, "生命上限降低。"),
        "PERCENT_DAMAGE": (24 if hp_ratio < 0.85 else 17, "开局先承受伤害。"),
    }
    if kind not in NEOW or cost not in costs:
        return None
    base, text = NEOW[kind]
    penalty, warning = costs[cost]
    if hp_ratio < 1 and kind in {"TEN_PERCENT_HP_BONUS", "TWENTY_PERCENT_HP_BONUS"}:
        base += 8
    return base - penalty, text + warning


SHOP_RELICS = {
    "Vajra": (100, "开战获得力量，多段攻击受益。"),
    "Anchor": (88, "降低第一回合的防守压力。"),
    "Bag of Marbles": (92, "首回合更容易打出爆发。"),
    "Oddly Smooth Stone": (91, "提高格挡效率。"),
    "Lantern": (87, "增加首回合可用能量。"),
    "Bag of Preparation": (96, "增加首回合手牌选择。"),
    "Paper Frog": (104, "易伤增伤从 50% 提到 75%，极度契合痛击与铁甲输出。"),
    "Champion Belt": (96, "施加易伤同时附加虚弱，攻防一体。"),
    "Red Skull": (88, "半血以下常驻 3 点力量，大幅提高斩杀速度。"),
    "Charon's Ashes": (94, "每次消耗对全体打 3，烧牌流强力输出组件。"),
    "Calipers": (84, "每回合最多损失 15 格挡，适合高额格挡牌组。"),
    "Orichalcum": (90, "未打防御牌时回合末自动 6 格挡，第一章极稳。"),
    "Bronze Scales": (85, "受攻击反伤 3 点，克制多段攻击敌人。"),
    "Mercury Hourglass": (83, "每回合稳定全体 3 伤害，加快清场。"),
    "Self Forming Clay": (86, "掉血后下回合加 3 格挡，契合卖血与换血战。"),
    "HornCleat": (89, "第二回合自动 14 格挡，显著缓解前期战损。"),
    "Shuriken": (97, "每打 3 张攻击永久加 1 力量，长战成长极快。"),
    "Kunai": (95, "每打 3 张攻击永久加 1 敏捷，提升持续防守。"),
    "Ornamental Fan": (84, "每打 3 张攻击获 4 格挡，攻守兼顾。"),
    "Pen Nib": (94, "每第 10 张攻击伤害翻倍，爆发能力显著提升。"),
    "Nunchaku": (88, "每打 10 张攻击返还 1 能量，平滑费用曲线。"),
    "InkBottle": (82, "每打 10 张牌抽 1 张，提供稳定过牌。"),
    "Dead Branch": (106, "每次消耗生成随机牌，搭配烧牌或腐化收益极高。"),
    "Akabeko": (85, "首张攻击附加 8 点伤害，配合多段或群攻爆发强。"),
    "ClockworkSouvenir": (91, "开战 1 层人工制品，可挡负面状态或保住活动肌肉力量。"),
    "FossilizedHelix": (95, "开战 1 层缓冲，免除首击高额掉血。"),
    "Gremlin Horn": (93, "击杀敌人回 1 能量并抽 1 牌，多怪战表现突出。"),
    "Happy Flower": (90, "每 3 回合额外获 1 能量，长战平滑出牌。"),
    "Lee's Waffle": (86, "提升 7 点生命上限并回满生命，残血进店极强。"),
    "Letter Opener": (78, "每回合打 3 张技能全体打 5，依赖技能密度。"),
    "Meat on the Bone": (94, "半血以下战后额外回 12 生命，大幅增强续航。"),
    "Membership Card": (102, "商店永久半价，第一章购入后续收益极大。"),
    "Mummified Hand": (93, "打出能力牌随机将一张手牌变零费，契合能力体系。"),
    "OrangePellets": (90, "同回合打齐三类牌可清自身负面，适用面广。"),
    "Potion Belt": (76, "增加 2 个药水栏位，提升精英与首领战容错。"),
    "Sling": (91, "精英战开局加 2 力量，直击第一章精英痛点。"),
    "Smiling Mask": (84, "商店删牌固定 50 金币，越早买越省钱。"),
    "StrikeDummy": (82, "打击类牌伤害 +3，配合完美打击或双重打击收益更高。"),
    "Thread and Needle": (92, "开战 4 层多层护甲，持续减伤效果稳定。"),
    "Torii": (94, "将 2～5 点未格挡攻击伤害压至 1 点，极克多段攻击。"),
    "TungstenRod": (98, "每次掉血减 1，全面克制多段攻击与自损牌。"),
    "Medical Kit": (85, "可主动打出并消耗状态牌，克制哨卫与史莱姆。"),
    "Chemical X": (79, "X 费牌效果 +2，有旋风斩时收益极高。"),
    "Orrery": (87, "连续提供 5 次选牌机会，快速成型。"),
    "Toolbox": (83, "每场开局三选一零费无色牌，提升首回合下限。"),
    # Silent class relics
    "Paper Crane": (102, "虚弱敌人的伤害降低从 25% 增至 40%，大幅提升猎人生存能力。"),
    "Snake Skull": (92, "每次施加中毒额外 +1 层，显著强化毒系叠层速度。"),
    "Tough Bandages": (96, "每次弃牌获 3 格挡，弃牌流顶配防线核心。"),
    "Tingsha": (92, "每次弃牌随机打 3，弃牌循环直接转化为输出。"),
    "The Specimen": (90, "中毒敌人死亡后毒层转移给存活目标，大幅提升毒流清群怪能力。"),
    "TwistedFunnel": (88, "开战全体 4 层毒，直接破人工制品并启动毒系协同。"),
    "Ninja Scroll": (84, "开局手牌增加 3 张小刀，配合精准/手里剑爆发强。"),
    # Defect class relics
    "DataDisk": (96, "开战永久 +1 集中，对所有冰/雷/暗球都有极高增益。"),
    "Cables": (94, "最右侧充能球被动额外触发一次，配合循环/黑暗/冰霜极强。"),
    "Emotion Chip": (86, "上回合掉血则下回合触发全部充能球被动，提升抗压能力。"),
    "Runic Capacitor": (95, "开战额外 +3 充能球栏位，球流与耗尽体系顶配遗物。"),
    "Symbiotic Virus": (88, "开战生成 1 个黑暗球，显著提升精英与首领爆发。"),
    # Watcher class relics
    "Damaru": (88, "每回合开始自动获得 1 真言，显著加速进入神格。"),
    "Yang": (92, "每次打出攻击获得 1 临时敏捷，大幅强化攻防一体回合。"),
    "GoldenEye": (86, "所有预见数量 +2，大幅提升控牌序与涅槃收益。"),
    "CloakClasp": (94, "回合末每保留 1 张手牌获 1 格挡，观者保留与过牌体系强力防线。"),
    "Melange": (84, "每次洗牌预见 3 张，减少鬼抽并联动涅槃。"),
    "TeardropLocket": (98, "开战自带平静姿态，首回合切愤怒直接多 2 能量，观者顶级遗物。"),
    # Remaining vanilla purchasable Common/Uncommon/Rare/Shop relics (127/127 complete)
    "TheAbacus": (82, "每次洗牌获 6 格挡，过牌快与小牌库防线极佳。"),
    "Ancient Tea Set": (83, "经过篝火后下战首回合 +2 能量，强力开局提速。"),
    "Art of War": (85, "未打攻击牌的次合 +1 能量，技能/毒/充能球卡组极稳。"),
    "Bird Faced Urn": (92, "每打一张能力牌回 2 血，能力流续航神遗物。"),
    "Blood Vial": (81, "每战开局回 2 生命，积少成多的稳健续航。"),
    "Blue Candle": (78, "可主动消耗诅咒牌，防卡手且配合烧牌/自损体系。"),
    "Boot": (76, "1～4 点穿甲攻击伤抬升至 5 点，克制天罚与低伤多段。"),
    "Bottled Flame": (78, "绑定一张核心攻击牌固有上手，首回合爆发更稳。"),
    "Bottled Lightning": (88, "绑定一张关键技能牌固有上手（如神化/寻找/战略大师）。"),
    "Bottled Tornado": (91, "绑定一张核心能力牌固有上手，彻底解决慢热问题。"),
    "Brimstone": (72, "每回合敌我各 +2/+1 力量，极高爆发但需注意心脏 15 连击。"),
    "CaptainsWheel": (91, "第三回合自动 18 格挡，精准应对精英/首领第三回合重击。"),
    "Cauldron": (74, "立刻获得 5 瓶随机药水，适合空槽多或持白兽/树皮时购入。"),
    "Centennial Puzzle": (93, "每战首次掉血抽 3 张牌，极其强力的防卡手保障。"),
    "CeramicFish": (68, "每次加牌获 9 金币，越早入手经济回报越可观。"),
    "The Courier": (90, "商店永久 8 折且自动补货，搭配大额金币或会员卡极强。"),
    "Darkstone Periapt": (66, "每次获诅咒加 6 最大生命，常规对局触发有限。"),
    "Discerning Monocle": (80, "商店物品全部 8 折，后续多次进店收益扎实。"),
    "DollysMirror": (94, "直接复制牌组最强核心牌（含升级），上限极高。"),
    "Dream Catcher": (73, "篝火休息额外选牌，适合需要频繁回血的发育局。"),
    "Du-Vu Doll": (75, "每张诅咒开战 +1 力量，高进阶自带进阶之灾保底 +1 力量。"),
    "Eternal Feather": (88, "进篝火按牌组厚度免费回血，大幅解放锻造机会。"),
    "Frozen Egg 2": (93, "之后获得的能力牌全部自动升级，全职业极强滚雪球遗物。"),
    "Frozen Eye": (82, "可查看抽牌堆精确顺序，大幅提升预见/过牌操作上限。"),
    "Gambling Chip": (101, "每战首回合免费换任意张手牌，全游最顶级启动遗物之一。"),
    "Ginger": (86, "完全免疫虚弱，稳定保障输出下限。"),
    "Girya": (84, "篝火可举重永久 +1 力量（最多 3 次），长线输出稳定。"),
    "HandDrill": (72, "击破敌人格挡附 2 层易伤，对盾类敌人与高塔之盾有效。"),
    "Ice Cream": (96, "多余能量保留到下回合，大幅放大爆发与 X 费卡上限。"),
    "Incense Burner": (103, "每 6 回合获得 1 层无实体，掌控计数可完美硬吃心脏大招。"),
    "Juzu Bracelet": (70, "问号房不再遇普通怪，偏向避战找事件。"),
    "Lizard Tail": (95, "免死一次并回至半血，终幕心脏战顶级保命保险。"),
    "Magic Flower": (87, "战斗内回复效果 +50%，搭配噬咬/收割/嗜血药水极强。"),
    "Mango": (86, "立即 +14 最大生命并回血，简单直接的生存补强。"),
    "Matryoshka": (80, "接下来 2 个普通宝箱双遗物，早买收益稳健。"),
    "MawBank": (84, "每爬一层 +12 金币（商店消费前有效），早拿滚经济极强。"),
    "MealTicket": (82, "每次进商店免费回 15 血，极佳的长途续航遗物。"),
    "Molten Egg 2": (89, "之后获得的攻击牌自动升级，显著提升中期战斗力。"),
    "Old Coin": (92, "立即获得 300 金币，直接拉满商店购买力。"),
    "Omamori": (85, "抵消接下来 2 次诅咒，大幅提升二三章事件收益上限。"),
    "Pantograph": (87, "首领战开局回 25 生命，大幅降低 Boss 战前休息压力。"),
    "Peace Pipe": (86, "篝火可永久删牌，显著加快牌组精简成型。"),
    "Pear": (82, "立即 +10 最大生命并回血，稳健提高血量上限。"),
    "Pocketwatch": (94, "本回合出牌 ≤3 张则下回合多抽 3 张，高费卡组核心引擎。"),
    "Prayer Wheel": (95, "普通战多一次选牌奖励，极大加速成型与找稀有核心。"),
    "PreservedInsect": (94, "精英敌人生命直接 -25%，大幅降低全塔精英战损。"),
    "PrismaticShard": (58, "混入跨职业牌，娱乐上限高但容易稀释本职业核心协同。"),
    "Question Card": (93, "每次选牌多 1 个选项，稳定提升卡组质量。"),
    "Regal Pillow": (80, "篝火休息额外回 15 血，大幅降低残血回复成本。"),
    "Shovel": (81, "篝火可挖掘遗物，血线健康且关键牌已升级时收益高。"),
    "Singing Bowl": (88, "跳过选牌改为 +2 最大生命，后期无脑堆血神遗物。"),
    "StoneCalendar": (79, "第 7 回合末全体 52 伤，慢速防御流保底终结手段。"),
    "Strange Spoon": (76, "消耗牌 50% 概率不消耗改入弃牌，配合灵体/强大一次性牌强。"),
    "Strawberry": (78, "立即 +7 最大生命并回血，基础生存补强。"),
    "Sundial": (90, "每洗牌 3 次回 2 能量，小牌库与过牌流无限循环核心。"),
    "Tiny Chest": (72, "每 4 个问号房必出宝箱，偏向事件路线的长线投资。"),
    "Toxic Egg 2": (96, "之后获得的技能牌全部自动升级，全游最强三蛋之首。"),
    "Toy Ornithopter": (84, "每喝一瓶药水回 5 血，强化药水续航价值。"),
    "Turnip": (89, "完全免疫脆弱，大幅提升面对心脏与精英时的格挡稳定性。"),
    "Unceasing Top": (79, "手牌打空自动抽 1 张，低费零费卡组爆发强。"),
    "War Paint": (78, "立即随机升级 2 张技能牌，即时战力提升明显。"),
    "Whetstone": (77, "立即随机升级 2 张攻击牌，前期过渡收益扎实。"),
    "White Beast Statue": (91, "战后必掉药水，显著增强精英与首领战资源储备。"),
    "WingedGreaves": (88, "3 次无视连线飞行选路，精准抢精英/篝火/商店路线。"),
}

SHOP_POTIONS = {
    "Fire Potion": (68, "提供可控的 20 点单体伤害，斩杀或救命都很实用。"),
    "Block Potion": (65, "即时获得 12 格挡，应对突发高伤害。"),
    "Explosive Potion": (67, "全体 10 伤害，显著缓解多目标与哨卫压力。"),
    "Strength Potion": (70, "本场永久加 2 力量，精英与首领战收益极高。"),
    "Dexterity Potion": (66, "本场永久加 2 敏捷，大幅降低长战掉血。"),
    "SteroidPotion": (61, "单回合 +5 力量，适合爆发斩杀或配合人工制品。"),
    "SpeedPotion": (58, "单回合 +5 敏捷，应急挡高伤或配合人工制品。"),
    "Weak Potion": (62, "施加 3 层虚弱，稳定降低高伤敌人输出。"),
    "FearPotion": (64, "施加 3 层易伤，帮助快速压血线。"),
    "Ancient Potion": (63, "获得 1 层人工制品，可挡关键削弱或留住临时增益。"),
    "Energy Potion": (66, "即时获得 2 能量，展开高费核心或抢爆发。"),
    "BloodPotion": (69, "恢复 20% 最大生命，血线紧张时性价比极高。"),
    "Regen Potion": (71, "持续回血总计 15 点，长战续航极强。"),
    "Fruit Juice": (68, "永久增加 5 点最大生命，无风险长期收益。"),
    "Swift Potion": (60, "立即抽 3 张牌，缓解卡手回合。"),
    "AttackPotion": (62, "三选一生成本回合零费攻击牌，补输出下限。"),
    "SkillPotion": (61, "三选一生成本回合零费技能牌，灵活补防守或过牌。"),
    "PowerPotion": (65, "三选一生成本回合零费能力牌，精英与首领战收益高。"),
    "ColorlessPotion": (57, "三选一无色牌，功能灵活但结果随机。"),
    "EssenceOfSteel": (67, "本场获得 4 层多层护甲，长战防线稳固。"),
    "LiquidBronze": (66, "获得 3 层荆棘，反伤克制多段攻击与六火亡魂。"),
    "GamblersBrew": (64, "重置不理想的手牌，关键回合防卡手利器。"),
    "FairyPotion": (72, "免死一次并回血，显著提升容错。"),
    "DuplicationPotion": (66, "本回合下张牌打两次，爆发或能力翻倍都很强。"),
    "BlessingOfTheForge": (64, "本场临时升级当前全部手牌，单回合提质明显。"),
    "HeartOfIron": (68, "每回合末获 6 格挡，金属化长战表现极稳。"),
    "ElixirPotion": (56, "可主动消耗任意张手牌，适合清理状态或触发烧牌。"),
    # Silent class potions
    "Poison Potion": (66, "直接给予 6 层中毒，精英与首领战持续伤害极高。"),
    "CunningPotion": (67, "生成 3 张升级小刀+，爆发与清小怪都非常灵活。"),
    "GhostInAJar": (76, "获得 1 层无实体，硬抗致命爆发的顶级保命药水。"),
    # Defect class potions
    "FocusPotion": (72, "本场永久 +2 集中，精英与首领战的球流核心药水。"),
    "PotionOfCapacity": (66, "本场增加 2 个充能球栏位，长战显著提升球流上限。"),
    "EssenceOfDarkness": (70, "每个球位生成 1 个黑暗球，配合激发爆发伤害惊人。"),
    # Watcher class potions
    "BottledMiracle": (66, "手牌增加 2 张零费保留奇迹，灵活补能量启动爆发。"),
    "StancePotion": (68, "随时进入平静或愤怒，极佳的急救退怒或斩杀提速药水。"),
    "Ambrosia": (78, "直接进入神格（+3 能量与 3 倍伤害），全游最强斩杀药水之一。"),
    # Remaining vanilla potions (42/42 complete)
    "CultistPotion": (74, "获得仪式每回合永久加力量，长战与心脏战顶级成长药水。"),
    "DistilledChaos": (63, "免费打出抽牌堆顶 3 张牌，爆发高但顺序随机。"),
    "EntropicBrew": (68, "将所有空药水栏位填满随机药水，空槽多时性价比极高。"),
    "LiquidMemories": (69, "从弃牌堆取回 1 张本回合零费的牌，精准再打核心爆发或保命牌。"),
    "SmokeBomb": (60, "非首领战直接逃生保命，可救急避开致命精英或高伤怪。"),
    "SneckoOil": (61, "立即抽 5 张并随机费用，卡手危急回合可强行翻盘。"),
}

BOSS_RELICS = {
    "Runic Pyramid": (98, "每回合保留手牌，大幅提升连招稳定性和节奏控制。"),
    "Snecko Eye": (94, "每回合多抽 2 张牌，手牌费用随机，高费铁甲牌组收益极高。"),
    "Coffee Dripper": (92, "每回合稳定 +1 能量，依靠燃烧之血等续航弥补无法篝火回血。"),
    "Fusion Hammer": (90, "每回合稳定 +1 能量，代价是无法篝火锻造，铁甲收益很稳。"),
    "Cursed Key": (89, "每回合稳定 +1 能量，后续普通宝箱可按需跳过以避开诅咒。"),
    "Philosopher's Stone": (88, "每回合稳定 +1 能量，敌人 +1 力量需留意第二章多段怪。"),
    "Mark of Pain": (85, "每回合稳定 +1 能量，开局加 2 张伤口，配合进化/火焰吐息更佳。"),
    "SlaversCollar": (84, "精英与首领战 +1 能量，无负面效果，下限极稳。"),
    "Sozu": (81, "每回合稳定 +1 能量，代价是无法再获得药水，需谨慎权衡。"),
    "Velvet Choker": (80, "每回合稳定 +1 能量，限每回合 6 张牌，适合高费厚重牌组。"),
    "Ectoplasm": (78, "每回合稳定 +1 能量，代价是后续无法获得金币。"),
    "Busted Crown": (74, "每回合稳定 +1 能量，但选牌候选减至 1 张，牌组未成型时偏伤。"),
    "Runic Dome": (64, "每回合稳定 +1 能量，但隐藏敌人意图且会暂停实时战斗推演。"),
    "Black Blood": (83, "替换燃烧之血，战后回复提升至 12 生命，续航极其扎实。"),
    "Runic Cube": (79, "每次掉血抽 1 张牌，配合自损卖血体系收益不错。"),
    "Astrolabe": (86, "变化并升级 3 张基础牌，显著提高牌组平均质量。"),
    "Pandora's Box": (87, "将所有打击防御替换为随机职业牌，牌组提速极明显。"),
    "Empty Cage": (77, "直接移除 2 张基础牌，稳定提高核心牌上手率。"),
    "Calling Bell": (82, "获得 3 件不同稀有度遗物与 1 张铃铛诅咒，收益上限可观。"),
    "Black Star": (76, "精英掉落双倍遗物，前提是当前牌组有能力持续打精英。"),
    "SacredBark": (72, "药水效果翻倍，搭配药水腰带或白兽雕像时收益翻倍。"),
    "Tiny House": (68, "无负面综合小幅补强，但上限不及能量遗物与核心转换。"),
    # Silent boss relics
    "Ring of the Serpent": (84, "替换蛇之戒指，改为每回合额外多抽 1 张，长战续航稳定。"),
    "WristBlade": (88, "所有零费攻击伤害 +4，小刀与零费攻击体系爆发极高。"),
    "HoveringKite": (86, "每回合首次弃牌获得 1 能量，有杂技/早有准备/必备工具时近似免费能量遗物。"),
    # Defect boss relics
    "FrozenCore": (84, "替换裂损核心，每回合末有空球位自动生成冰霜球，长战防线稳固。"),
    "Inserter": (90, "每 2 回合获得 1 个充能球栏位，搭配耗尽/集中上限极高。"),
    "Nuclear Battery": (92, "开战生成 1 个等离子球（每回合 +1 能量且可激发爆发），几乎无副作用。"),
    # Watcher boss relics
    "HolyWater": (86, "替换纯净之水，开局获得 3 张奇迹，爆发启动极快。"),
    "VioletLotus": (96, "离开平静额外 +1 能量（共 +3 能量），观者姿态循环天花板遗物。"),
}


def _boss_relic(kind, obj, ratio, plan, relics):
    if kind == "skip":
        return 30, "跳过首领遗物几乎总不如拿取正向遗物。"
    if kind != "relic":
        return None
    rid = _text(obj, "id")
    base_entry = BOSS_RELICS.get(rid)
    if base_entry is None:
        return None
    score, text = base_entry
    if rid == "Runic Pyramid" and "Snecko Eye" in relics:
        return 25, "已有异蛇之眼，金字塔易导致高费卡死手牌。"
    if rid == "Snecko Eye" and "Runic Pyramid" in relics:
        return 25, "已有符文金字塔，异蛇之眼容易导致手牌卡死。"
    if rid == "Coffee Dripper" and ratio < 0.55 and "Burning Blood" not in relics:
        score -= 14
        text += "当前缺少续航且血量偏低，需谨慎。"
    if rid == "Mark of Pain" and plan.focus == "exhaust":
        score += 6
        text += "当前烧牌/状态组件可化解伤口。"
    if rid == "SacredBark" and ("White Beast Statue" in relics or "Potion Belt" in relics):
        score += 12
        text += "已有药水遗物配合，收益显著提升。"
    if rid == "Sozu" and ("White Beast Statue" in relics or "Potion Belt" in relics):
        score -= 12
        text += "与现有药水遗物冲突。"
    if rid == "WristBlade" and "shiv" in plan.focus:
        score += 10
        text += "完美契合小刀流，每张小刀直接 +4 伤害。"
    if rid == "HoveringKite" and "discard" in plan.focus:
        score += 10
        text += "与现有弃牌体系契合，可稳定每回合产 1 能量。"
    if rid == "Inserter" and ("frost" in plan.focus or plan.copies["Consume"]):
        score += 10
        text += "与冰霜集中或耗尽高度契合，持续扩展球位上限。"
    if rid == "FrozenCore" and "frost" in plan.focus:
        score += 8
        text += "完美契合冰霜体系，持续补足防御。"
    if rid == "VioletLotus" and "stance" in plan.focus:
        score += 10
        text += "完美契合姿态切换体系，极大放大会合循环能量。"
    return score, text


def _combat_reward(kind, obj, data, relics):
    goal = data.get("goal", "act3")
    if kind in {"gold", "stolen_gold"}:
        return 96, "无代价领取金币。"
    if kind == "relic":
        return 98, "优先领取遗物。"
    if kind == "card":
        return 92, "打开卡牌奖励，结合构筑选牌或跳过。"
    if kind == "potion":
        if "Sozu" in relics:
            return None
        return 88, "药水栏有空位，优先领取药水提升容错。"
    if kind in {"emerald_key", "sapphire_key"}:
        if goal == "heart":
            return 99, "心脏路线优先收集钥匙。"
        return 25, "当前为第三章通关目标，优先常规遗物与资源。"
    if kind == "proceed":
        return 40, "已无待领奖励，继续前往下一房间。"
    return None


def _chest(kind, obj):
    if kind == "open":
        return 95, "打开宝箱查看遗物与金币。"
    if kind == "proceed":
        return 50, "宝箱已开启，继续前进。"
    return None


def _proceed(kind, obj):
    if kind == "open_shop":
        return 92, "进入商店界面查看商品与删牌服务。"
    if kind == "enter_boss":
        return 95, "前往挑战本层首领。"
    if kind == "proceed":
        return 85, "当前房间已处理完毕，点击继续前进。"
    return None


def _event(event_name, kind, obj, ratio, gold, plan, relics):
    hp = plan.hp
    if event_name == "BigFish":
        return {
            "heal": (
                91 if ratio < 0.7 else 35,
                "生命偏低，优先补血。" if ratio < 0.7 else "当前恢复需求较低。",
            ),
            "max_hp": (70, "提高生命上限，收益稳定。"),
            "relic_curse": (42, "遗物随机，诅咒会影响抽牌。"),
        }.get(kind)
    if event_name == "GoldenWing":
        rm = plan.best_target("remove")
        if kind == "pray":
            if hp <= 10:
                return 15, "当前生命过低，承受 7 点伤害风险过高。"
            if rm and ratio >= 0.45 and hp > 15:
                score = 88 if rm.value == 100 else 80
                return score, f"以 7 点生命换取删牌，优先移除「{rm.name}」。{rm.reason}"
            return 48, "生命偏低，失血删牌需谨慎。"
        if kind == "destroy":
            return (
                (84 if ratio < 0.45 else 72),
                "无伤获得金币，适合血线紧张或规划进店。",
            )
        if kind == "leave":
            return 30, "直接离开，不承担风险但也放弃收益。"
    if event_name == "GoldenIdolEvent":
        if kind == "take_idol":
            if ratio < 0.35:
                return 35, "生命过低，拿走神像后应对陷阱风险较大。"
            return 84 if ratio >= 0.5 else 60, "金神像永久增加 25% 金币，后续陷阱可优先选降上限。"
        if kind == "leave":
            return 45, "跳过神像可避开陷阱，但放弃长期经济增益。"
        if kind == "max_hp_loss":
            return 78, "小幅降低最大生命，避免诅咒与大量即时掉血。"
        if kind == "damage":
            if ratio >= 0.75:
                return 68, "血量充裕，承受一次伤害可保住生命上限且不吃诅咒。"
            return (45 if ratio >= 0.5 else 15), "直接承伤代价偏高，注意后续战损。"
        if kind == "injury":
            if "Omamori" in relics:
                return 90, "御守可抵消诅咒，几乎无代价拿走神像。"
            return 40, "受伤诅咒会污染抽牌，后续还需花金币删牌。"
    if event_name == "LivingWall":
        if kind == "forget":
            rm = plan.best_target("remove")
            if rm:
                return (
                    (96 if rm.value == 100 else 79),
                    f"永久移除一张牌，优先「{rm.name}」。{rm.reason}",
                )
            return 55, "精简牌组，当前可移除目标收益一般。"
        if kind == "grow":
            up = plan.best_target("upgrade")
            if up:
                return (
                    (84 if up.value >= 80 else 73),
                    f"免费升级一张牌，优先「{up.name}」。{up.reason}",
                )
            return 50, "免费升级一张牌。"
        if kind == "change":
            return 64, "变化基础牌有上限但结果随机，不如确定移除或强化稳定。"
    if event_name == "ShiningLight":
        if kind == "enter":
            if ratio >= 0.65:
                return 86, "血量充足，承伤换取随机强化 2 张牌性价比很高。"
            if ratio >= 0.45:
                return 64, "血量尚可，强化 2 张牌收益可观但需留意后续战斗。"
            return 26, "当前生命偏低，贸然承伤风险过高。"
        if kind == "leave":
            return 50, "保留血量直接离开。"
    if event_name == "ScrapOoze":
        dmg = obj.get("damage", 3)
        chance = obj.get("chance", 25)
        if kind == "reach":
            if hp - dmg <= 12 or ratio < 0.4:
                return 25, f"失 {dmg} 生命后血线偏危，不建议继续赌遗物。"
            if dmg <= 6 and ratio >= 0.55:
                return 76, f"失 {dmg} 生命换 {chance}% 遗物概率，健康血线下值得尝试。"
            return 52, f"失 {dmg} 生命换 {chance}% 遗物概率，收益与战损接近。"
        if kind == "leave":
            return 60, "止损离开，保留当前生命。"
    if event_name == "Sssserpent":
        if kind == "agree":
            if "Omamori" in relics:
                return 92, "御守可抵消疑虑诅咒，无代价拿走高额金币。"
            return (52 if gold < 100 else 40), "获得高额金币但塞入疑虑诅咒，第一章虚弱惩罚较高。"
        if kind == "disagree":
            return 66, "拒绝诅咒，保持牌组纯净。"
    if event_name == "GoopPuddle":
        if kind == "gather":
            if ratio >= 0.55 and hp > 20:
                return 78, "血量健康时以 11 生命换 75 金币，同时避免倒扣金币。"
            if ratio >= 0.4 and hp > 15:
                return 52, "血量偏紧张，承受 11 点伤害需谨慎权衡。"
            return 22, "生命过低，承受 11 点伤害风险太大。"
        if kind == "leave":
            return (68 if gold < 30 else 56), "损失少量金币保全生命。"
    if event_name == "Cleric":
        if kind == "heal":
            if ratio < 0.6:
                return 90, "35 金币回复 25% 生命，残血时性价比极高。"
            if ratio < 0.8:
                return 58, "可小幅补血，按后续精英规划取舍。"
            return 25, "生命已较充足，无需花钱回血。"
        if kind == "purify":
            rm = plan.best_target("remove")
            if rm:
                score = 94 if rm.value == 100 else (82 if ratio >= 0.6 else 66)
                return score, f"低价删牌机会，优先移除「{rm.name}」。{rm.reason}"
            return 55, "低价删牌，当前牌组移除收益一般。"
        if kind == "leave":
            return 42, "保留金币直接离开。"
    if kind in {"continue", "fight"} and event_name:
        if kind == "continue":
            return 80, "继续推进事件。"
        if kind == "fight":
            return 78, "进入事件战斗。"
    if event_name == "Mushrooms":
        if kind == "stomp":
            if ratio >= 0.5:
                return 86, "击败蘑菇获得古怪蘑菇遗物与战后奖励，血量健康时收益高。"
            return 45, "当前血量偏低，硬接蘑菇战有一定战损风险。"
        if kind == "eat":
            if "Omamori" in relics:
                return 90, "御守可抵消寄生诅咒，免费回血收益极高。"
            return (65 if ratio < 0.4 else 32), "回血但塞入寄生诅咒，长期污染抽牌。"
    if event_name == "DeadAdventurer":
        chance = obj.get("chance", 25)
        if kind == "search":
            if ratio >= 0.65 and chance <= 50:
                return 76, f"当前血量健康且遭遇精英概率 {chance}%，值得搜索一次。"
            return 35, f"遭遇精英概率 {chance}% 或血量偏低，继续搜索风险较大。"
        if kind == "leave":
            return 62, "见好就收离开，避免额外精英战损。"
    if event_name == "AccursedBlacksmith":
        if kind == "forge":
            up = plan.best_target("upgrade")
            if up:
                return 86, f"免费升级一张牌，优先「{up.name}」。{up.reason}"
            return 70, "免费升级一张牌。"
        if kind == "rummage":
            if "Omamori" in relics:
                return 94, "御守可抵消疼痛诅咒，直接获得弯曲铁钳收益极高。"
            return 42, "弯曲铁钳很强，但疼痛诅咒在删掉前风险极高。"
        if kind == "leave":
            return 35, "放弃升级直接离开。"
    if event_name in {"PurificationShrine", "UpgradeShrine", "Transmogrifier", "Duplicator"}:
        if kind == "pray":
            return 88, "无代价强化或精简牌组，优先使用祭坛。"
        if kind == "leave":
            return 30, "跳过免费祭坛收益偏低。"
    if event_name == "GoldShrine":
        if kind == "pray":
            return 82, "无代价获得金币，稳健实用。"
        if kind == "desecrate":
            if "Omamori" in relics:
                return 96, "御守可抵消悔恨诅咒，直接拿 275 金币。"
            return 38, "275 金币虽高，但悔恨诅咒每回合掉血代价极大。"
        if kind == "leave":
            return 25, "放弃金币直接离开。"
    if event_name == "FountainOfCurseRemoval":
        if kind == "drink":
            return 95, "免费移除牌组中全部可移除诅咒。"
        if kind == "leave":
            return 30, "保留诅咒离开。"
    if event_name == "Bonfire":
        if kind == "offer":
            return 88, "向篝火献祭诅咒或冗余基础牌可换取回血或奖励。"
        if kind == "leave":
            return 35, "直接离开。"
    if event_name == "FaceTrader":
        if kind == "touch":
            return (72 if ratio >= 0.6 else 35), "以少量生命换取金币。"
        if kind == "trade":
            return 58, "50% 概率获得正面面具，50% 概率获得负面面具。"
        if kind == "leave":
            return 60, "稳健离开，不赌面具。"
    if event_name == "Lab":
        if kind == "search":
            return 90, "免费获取药水奖励。"
    if event_name == "WomanInBlue":
        if kind == "buy_1":
            return (74 if gold >= 40 else 40), "20 金币买 1 瓶药水并避免离场掉血，性价比最高。"
        if kind == "buy_2":
            return (64 if gold >= 80 else 35), "30 金币买 2 瓶药水，按药水空槽取舍。"
        if kind == "buy_3":
            return (54 if gold >= 120 else 30), "40 金币买 3 瓶药水，注意药水栏上限。"
        if kind == "leave":
            return 48, "不买药水直接离开（高进阶会承受小额伤害）。"
    if event_name == "WeMeetAgain":
        if kind == "potion":
            return 86, "交出一瓶药水换取一件遗物，通常性价比最高。"
        if kind == "gold":
            return (80 if gold >= 80 else 65), "交出部分金币换取一件遗物，整体划算。"
        if kind == "card":
            return 74, "交出指定卡牌换取一件遗物，视卡牌价值权衡。"
        if kind == "attack":
            return 40, "直接离开放弃遗物。"
    if event_name == "Nloth":
        if kind in {"trade_0", "trade_1"}:
            return 58, "交出指定遗物换取恩洛斯的礼物，需权衡被替换遗物价值。"
        if kind == "leave":
            return 66, "默认保留现有遗物，避免损失核心战力。"
    if event_name == "Designer":
        if kind == "adjust":
            return (72 if gold >= 60 else 40), "低价升级卡牌，性价比稳定。"
        if kind == "clean":
            return (78 if gold >= 80 else 42), "按价格删牌或变化，精简牌组收益高。"
        if kind == "full":
            return (82 if gold >= 120 else 44), "删牌并随机升级，金币充裕时综合收益高。"
        if kind == "punch":
            return (55 if ratio >= 0.55 else 25), "省下金币但承受少量伤害。"
        if kind == "leave":
            return 50, "保留金币离开。"
    # Act II (The City: 15 events)
    if event_name == "Addict":
        if kind == "pay":
            return (86 if gold >= 85 else 30), "85 金币换取一件遗物，性价比很高。"
        if kind == "steal":
            if "Omamori" in relics:
                return 92, "御守可抵消羞耻诅咒，免费获得遗物。"
            return 35, "抢夺遗物但吃羞耻诅咒，虚弱/脆弱惩罚重。"
        if kind == "leave":
            return 45, "保留金币离开。"
    if event_name == "BackToBasics":
        if kind == "elegance":
            rm = plan.best_target("remove")
            return (84 if rm and rm.value == 100 else 72), "永久移除一张牌，精简牌组。"
        if kind == "simplicity":
            return 76, "升级全部打击与防御，基础牌较多时综合提升大。"
    if event_name == "Beggar":
        if kind == "pay":
            return (84 if gold >= 75 else 30), "75 金币换删牌，低于多次商店删牌成本。"
        if kind == "leave":
            return 45, "保留金币离开。"
    if event_name == "Colosseum":
        if kind == "cowardice":
            return (75 if ratio < 0.55 else 45), "血线偏低时稳健撤退，避免高强度连战。"
        if kind == "victory":
            return (82 if ratio >= 0.6 else 35), "血量充裕时挑战强敌换取丰厚遗物与金币奖励。"
    if event_name == "CursedTome":
        if kind in {"read", "continue"}:
            return (78 if ratio >= 0.55 else 35), "血量充裕时继续阅读以获取强力书籍遗物。"
        if kind == "take":
            return (88 if ratio >= 0.45 else 30), "收下强力特殊遗物（死灵之书/手册/法典）。"
        if kind in {"stop", "leave"}:
            return (65 if ratio < 0.5 else 40), "及时止损保留生命。"
    if event_name == "DrugDealer":
        if kind == "jax":
            return 74, "获得 J.A.X.，力量流可大幅放大输出。"
        if kind == "transform":
            return 80, "变化 2 张基础牌，整体牌组质量提升稳定。"
        if kind == "mutagen":
            return 84, "获得突变力量遗物，开局 +3 临时力量大幅提升首回合爆发。"
    if event_name == "ForgottenAltar":
        if kind == "idol":
            return 88, "交出金神像换取鲜血神像，续航能力大幅提升。"
        if kind == "sacrifice":
            return (76 if ratio >= 0.55 else 30), "以当前生命换取 +5 最大生命，避开腐朽诅咒。"
        if kind == "desecrate":
            return (90 if "Omamori" in relics else 32), "有御守无伤抵消腐朽，否则诅咒每回合掉血。"
    if event_name == "Ghosts":
        if kind == "accept":
            return (82 if ratio >= 0.45 else 72), "以一半最大生命换取无实体灵体牌，生存上限极高。"
        if kind == "refuse":
            return 66, "保留最大生命上限，稳健推进。"
    if event_name == "KnowingSkull":
        if kind == "potion":
            return (68 if ratio >= 0.7 else 30), "血量充裕时用生命换取药水。"
        if kind == "gold":
            return (72 if ratio >= 0.7 else 30), "血量充裕时用生命换取 90 金币。"
        if kind == "card":
            return (62 if ratio >= 0.75 else 28), "用生命换取无色牌。"
        if kind == "leave":
            return 76, "保留当前血线直接离开。"
    if event_name == "MaskedBandits":
        if kind == "fight":
            return (84 if (ratio >= 0.55 or gold >= 120) else 45), "击败盗贼保住金币并获红面具与战后奖励。"
        if kind == "pay":
            return (62 if gold <= 40 else 30), "金币很少或血线告急时花钱消灾。"
    if event_name == "Nest":
        if kind == "dagger":
            return (78 if ratio >= 0.5 else 42), "失 6 血获得仪式匕首，后期成长空间高。"
        if kind == "steal":
            return 74, "无伤拿走金币，稳健实用。"
    if event_name == "TheJoust":
        if kind == "murderer":
            return (74 if gold >= 50 else 30), "70% 胜率期望收益为正。"
        if kind == "owner":
            return 42, "30% 胜率方差较大，期望收益略低。"
    if event_name == "TheLibrary":
        if kind == "read":
            return (82 if ratio >= 0.6 else 55), "从 20 张职业牌中任选 1 张，补核心组件极强。"
        if kind == "sleep":
            return (88 if ratio < 0.6 else 45), "免费回复 33% 最大生命，残血时优先级最高。"
    if event_name == "TheMausoleum":
        if kind == "open":
            if "Omamori" in relics:
                return 94, "御守可抵消苦恼诅咒，稳赚遗物。"
            return 62, "获取遗物但有概率吃固有诅咒苦恼。"
        if kind == "leave":
            return 58, "稳健离开避免固有诅咒。"
    if event_name == "Vampires":
        if kind == "accept":
            return (74 if "Blood Vial" in relics else 60), "将全部打击替换为噬咬，续航显著增强。"
        if kind == "refuse":
            return 68, "保留最大生命上限与现有打击协同。"
    # Act III (The Beyond: 8 events)
    if event_name == "Falling":
        if kind in {"skill", "power", "attack"}:
            return (76 if kind == "attack" else 68 if kind == "skill" else 52), "优先放弃最不影响核心运转的卡牌。"
    if event_name == "MindBloom":
        if kind == "fight":
            return (92 if ratio >= 0.5 else 55), "击败第一章首领获得稀有遗物与丰厚奖励，性价比最高。"
        if kind == "upgrade":
            return (78 if ratio >= 0.75 else 35), "升级全牌组极强，但永久无法回血需极高血线与防线。"
        if kind == "rich":
            return (86 if "Omamori" in relics else 25), "有御守抵消两张凡庸，否则 999 金币代价过高。"
        if kind == "heal":
            return (82 if ratio < 0.45 else 30), "极低血线时满血救急，代价为疑虑诅咒。"
    if event_name == "MoaiHead":
        if kind == "idol":
            return 86, "交出金神像换 333 金币，第三章商店变现极强。"
        if kind == "jump":
            return (84 if ratio < 0.5 else 35), "残血时以少量最大生命换取回满生命。"
        if kind == "leave":
            return 60, "血量健康且无金神像时直接离开。"
    if event_name == "MysteriousSphere":
        if kind == "open":
            return (80 if ratio >= 0.65 else 38), "击败双球行者获得稀有遗物，血线健康时值得挑战。"
        if kind == "leave":
            return 62, "避免高伤战斗保留血线。"
    if event_name == "SecretPortal":
        if kind == "enter":
            return 35, "跳过剩余楼层直达首领，通常损失过多成长机会。"
        if kind == "leave":
            return 80, "继续正常爬塔获取遗物、金币与强化机会。"
    if event_name == "SensoryStone":
        if kind == "recall_1":
            return 78, "无伤获取 1 张无色牌，稳健划算。"
        if kind == "recall_2":
            return (74 if ratio >= 0.65 else 42), "失 5 血获取 2 张无色牌。"
        if kind == "recall_3":
            return (68 if ratio >= 0.75 else 28), "失 10 血获取 3 张无色牌。"
    if event_name == "TombRedMask":
        if kind == "mask":
            return 94, "凭红面具免费领取 222 金币。"
        if kind == "offer":
            return (76 if gold <= 120 else 48), "金币不多时换取红面具性价比高。"
        if kind == "leave":
            return 58, "保留大额金币离开。"
    if event_name == "WindingHalls":
        if kind == "retrace":
            return 78, "小幅降低最大生命，避免两张疯狂或苦恼诅咒污染牌库。"
        if kind == "focus":
            return (84 if ratio < 0.55 else 45), "回复 25% 生命但吃苦恼诅咒，仅在低血线或有御守时优先。"
        if kind == "madness":
            return (64 if ratio >= 0.65 else 30), "承伤换两张疯狂，依赖过牌与费用配合。"
    if event_name == "SpireHeart":
        return 90, "继续推进尖塔心脏过场。"
    return None


def _evaluate(scene, kind, obj, data, ratio, gold, plan, relics):
    if scene == "neow":
        return _neow(kind, obj, ratio, gold)
    if scene == "combat_reward":
        return _combat_reward(kind, obj, data, relics)
    if scene == "boss_relic":
        return _boss_relic(kind, obj, ratio, plan, relics)
    if scene == "chest":
        return _chest(kind, obj)
    if scene == "proceed":
        return _proceed(kind, obj)
    if scene in {"card_reward", "shop"} and kind == "card":
        return plan.reward(obj)
    if scene == "card_reward":
        return {
            "skip": plan.skip(),
            "bowl": (56, "放弃选牌，增加生命上限。"),
        }.get(kind)
    if scene == "campfire":
        goal = data.get("goal", "act3")
        keys = set(data.get("keys") or ()) if isinstance(data.get("keys"), list) else set()
        act = int(data.get("act") or 1)
        floor = int(data.get("floor") or 0)
        if kind == "recall":
            if act >= 4 or "ruby" in keys:
                return 10, "已拥有红钥匙或进入终幕，无需再冥想。"
            if goal == "heart":
                if act >= 3 and floor >= 45:
                    return 99, "心脏路线最后阶段必须冥想取得红钥匙。"
                if act >= 3:
                    return 80, "心脏路线在第三章安排冥想取得红钥匙。"
                return 32, "心脏路线可留到第三章再取红钥匙。"
            return 20, "当前为第三章通关目标，取钥匙会放弃本次篝火收益。"
        if kind == "smith":
            choice = plan.best_target("upgrade")
            if choice:
                return 73, f"可优先升级「{choice.name}」。{choice.reason}"
        rest_threshold = 0.68 if act >= 4 else 0.55
        return {
            "rest": (
                96 if ratio < rest_threshold else 40,
                (
                    "终幕高伤战前生命偏低，优先恢复。"
                    if act >= 4 and ratio < rest_threshold
                    else "当前生命偏低，优先恢复。"
                    if ratio < rest_threshold
                    else "当前生命尚可。"
                ),
            ),
            "lift": (76, "增加永久力量。"),
            "dig": (67, "遗物效果随机。"),
            "toke": (65, "精简牌组。"),
        }.get(kind)
    if scene == "shop":
        act = int(data.get("act") or 1)
        if kind == "leave":
            if act >= 4:
                return 12, "第四章为最终商店，尽量花完金币转化为战力。"
            return 43, "保留金币，等待后续商店。"
        if kind == "purge":
            choice = plan.best_target("remove")
            if choice:
                return (
                    105 if choice.value == 100 else 58
                ), f"优先考虑移除「{choice.name}」。{choice.reason}"
        if kind == "relic":
            rid = _text(obj, "id")
            if rid == "Lee's Waffle" and ratio < 0.6:
                return 102, "当前生命偏低，华夫饼回满血并加 7 上限性价比极高。"
            return SHOP_RELICS.get(rid)
        if kind == "potion":
            rid = _text(obj, "id")
            if rid in {"BloodPotion", "Regen Potion"} and ratio < 0.55:
                base, text = SHOP_POTIONS[rid]
                return base + 12, text
            return SHOP_POTIONS.get(rid)
    if scene == "event":
        res = _event(data.get("event"), kind, obj, ratio, gold, plan, relics)
        if res is None and kind == "leave" and len(data.get("options", ())) == 1:
            return 80, "事件已结束，离开当前房间。"
        return res
    if scene in GRID_SCENES and kind == "target":
        return plan.target(scene, obj)
    return None


def _read_card(card):
    for key in ("id", "type", "name"):
        _text(card, key)
    _number(card, "upgrades")
    if type(card["can_upgrade"]) is not bool:
        raise Unsupported("缺少升级条件")
    return card


NOTES = {
    "neow": "按稳健开局比较收益与代价，随机结果需重新评估。",
    "combat_reward": "按金币、遗物、卡牌、药水顺序依次领取，已处理的卡牌不重复打开。",
    "card_reward": "结合本局短板和已有配合选牌。",
    "boss_relic": "结合能量需求、续航与牌组协同比较首领遗物。",
    "chest": "宝箱房间先开启再决定是否领取或前进。",
    "proceed": "当前房间可继续推进或进入商店。",
    "campfire": "按当前生命与升级机会比较，暂按普通通关目标评估。",
    "event": "只比较当前可见选项，未揭示的结果保持未知。",
    "shop": "按当前价格比较单次购买与离开，购买后重新评估。",
    "upgrade": "仅列出当前可选的升级目标。",
    "remove": "永久移除会改变主牌组，与战斗中的消耗不同。",
    "transform": "变化结果未知，选定后等待新局面。",
}


def _decide(data, strategy):
    scene = _text(data, "scene")
    character = _text(data, "character")
    check_scene(
        character,
        _number(data, "act", 1),
        scene,
        Unsupported,
    )
    _text(data, "run")
    _number(data, "floor")
    _number(data, "ascension", 0, 20)
    p = data["player"]
    maximum = _number(p, "max_hp", 1)
    ratio = _number(p, "hp", 1, maximum) / maximum
    gold = _number(p, "gold", 0, 999999)
    deck = [_read_card(c) for c in _items(data, "deck", 150)]
    relics = {_text(r, "id") for r in _items(data, "relics", 128)}
    plan = Plan(deck, relics, p["hp"], ratio, data["floor"], strategy, character)
    options = []
    ranked = []
    partial = False
    if scene == "map":
        for value, label, reason, path, columns in routes(
            data, ratio, gold, relics, plan
        ):
            ranked.append((value, len(options)))
            options.append(Option(label, reason, True, path, columns))
        if ratio < 0.5:
            note = "生命不足一半，优先避开精英。"
            if "Coffee Dripper" in relics:
                note += "咖啡滤杯会阻止休息。"
        elif "attack" in plan.gaps or "defense" in plan.gaps:
            note = "当前牌组仍有攻防短板，直面精英前宜先补强或留药水。"
        else:
            note = "生命与牌组基础尚可，适当争取精英战和锻造机会。"
        if gold >= 100:
            note += "金币充足，途经商店更有利。"
        note += "问号内容未知。"
        if "WingedGreaves" in relics:
            wing_cnt = next(
                (
                    r.get("counter", 0)
                    for r in _items(data, "relics", 128)
                    if r.get("id") == "WingedGreaves"
                ),
                0,
            )
            if type(wing_cnt) is int and wing_cnt > 0:
                note += f"已计入羽翼之靴剩余 {wing_cnt} 次飞行跳线。"
            else:
                note += "羽翼之靴飞行次数已用尽，仅比较常规连线。"
    else:
        note = NOTES[scene]
        for i, obj in enumerate(_items(data, "options", 150)):
            kind = _text(obj, "kind")
            label = _text(obj, "label")
            enabled = obj["enabled"]
            if type(enabled) is not bool:
                raise Unsupported("缺少选项可用状态")
            if scene == "campfire":
                if kind == "rest" and "Coffee Dripper" in relics:
                    enabled = False
                if kind == "smith" and "Fusion Hammer" in relics:
                    enabled = False
            if scene == "shop" and kind == "potion" and "Sozu" in relics:
                enabled = False
            if scene in GRID_SCENES and kind == "target" and enabled:
                card = _read_card(obj)
                enabled = (
                    card["can_upgrade"]
                    if scene == "upgrade"
                    else card["id"] not in UNREMOVABLE
                )
            price = 0
            if scene == "shop" and kind != "leave":
                price = _number(obj, "price", 0, 999999)
            if not enabled or price > gold:
                reason = "金币不足" if price > gold else "当前不可选"
                enabled = False
            else:
                result = _evaluate(scene, kind, obj, data, ratio, gold, plan, relics)
                if result is None:
                    partial = True
                    reason = "未评估，规则尚未覆盖，请自行判断。"
                else:
                    value, reason = result
                    if value is not None:
                        ranked.append((value - price // 8, i))
            if price:
                reason = f"{price} 金币 · " + reason
            options.append(Option(label, reason, enabled))
    if not options:
        raise Unsupported("没有可显示的选项")
    pick, tied = None, ()
    if partial and scene not in PARTIAL_SCENES:
        note = "存在未覆盖的选项，暂停排序。" + note
    elif ranked:
        top = max(score for score, _ in ranked)
        leaders = [i for score, i in ranked if score == top]
        pick = leaders[0]
        if scene in PARTIAL_SCENES and len(leaders) > 1:
            # Stable identity for the representative. Never reorder the visible list.
            def key(i):
                obj = data["options"][i]
                return (
                    obj["kind"],
                    str(obj.get("id", "")),
                    obj.get("upgrades", 0) if obj["kind"] in {"card", "target"} else 0,
                    obj["label"],
                )

            pick = min(leaders, key=key)
            tied = tuple(leaders)
            note = (
                "第 "
                + "、".join(str(i + 1) for i in leaders)
                + " 项并列，当前短板、协同和代价的综合评价相同。"
                + note
            )
        if partial:
            note = "部分选项未评估，仅比较已知可选项。" + note
    elif partial:
        note = "缺少可评估的选项。" + note
    elif scene in {"remove", "transform"} and any(o.enabled for o in options):
        if data.get("can_cancel") is False:
            # Forced remove/transform with no cancel button: pick the least painful enabled card.
            enabled_indices = [i for i, o in enumerate(options) if o.enabled]
            def _forced_key(i):
                c = data["options"][i]
                cid = str(c.get("id", ""))
                ctype = str(c.get("type", ""))
                up = int(c.get("upgrades", 0))
                is_basic = cid.startswith(("Strike_", "Defend_"))
                tier = 0 if ctype == "CURSE" else (1 if is_basic else (2 if ctype == "ATTACK" else 3))
                return (tier, up, i)
            pick = min(enabled_indices, key=_forced_key)
            note = "强制选择且无法取消，已选损失最小项。" + note
        else:
            note = "可选牌均建议保留，若允许可取消。" + note
    return Advice(
        scene, tuple(options), pick, note, strategy, plan.summary(), partial, tied
    )


def decide(data, strategy=Strategy()) -> Advice:
    try:
        return _decide(data, strategy)
    except (KeyError, IndexError, TypeError) as exc:
        raise Unsupported(f"决策数据不完整 · {exc}") from exc
