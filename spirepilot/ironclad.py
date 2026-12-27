"""Act I draft notes keyed by the game's red card IDs, independent of combat."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    name: str
    value: int  # Before needs, synergies, risks and duplicate penalties
    smith: int  # How useful a single permanent upgrade usually is
    roles: str  # Space-separated functional tags, several can apply
    normal: str
    upgraded: str | None = None

    def effect(self, level: int) -> str:
        if self.upgraded is None:
            # Searing Blow gains 4, then 5, then 6, etc.
            return self.normal.format(12 + level * (level + 7) // 2)
        return self.upgraded if level else self.normal


# 'burn' exhausts other cards, 'once' exhausts itself. Neither implies that
# the deck has a payoff. 'guard' marks substantial sources of usable block.
# fmt: off
RULES = {
    "Strike_R": Rule("打击", 15, 25, "starter", "1 费单体 6 伤害。", "1 费单体 9 伤害。"),
    "Defend_R": Rule("防御", 15, 30, "starter", "1 费 5 格挡。", "1 费 8 格挡。"),
    "Bash": Rule("痛击", 24, 90, "starter", "2 费打 8，附加 2 层易伤。", "2 费打 10，附加 3 层易伤。"),
    "Anger": Rule("愤怒", 62, 44, "attack", "零费打 6，复制到弃牌堆，长战会稀释牌组。", "零费打 8，复制到弃牌堆，长战会稀释牌组。"),
    "Armaments": Rule("武装", 49, 78, "defense", "5 格挡，临时升级一张手牌。", "5 格挡，临时升级全部手牌。"),
    "Barricade": Rule("壁垒", 40, 85, "store", "3 费让格挡跨回合保留，启动慢。", "2 费让格挡跨回合保留。"),
    "Battle Trance": Rule("战斗专注", 64, 72, "draw", "零费抽 3，之后本回合不能再抽牌。", "零费抽 4，之后本回合不能再抽牌。"),
    "Berserk": Rule("狂暴", 32, 74, "energy", "承担 2 层易伤，以后每回合多 1 能量。", "承担 1 层易伤，以后每回合多 1 能量。"),
    "Blood for Blood": Rule("以血还血", 39, 79, "attack", "4 费打 18，战斗中每次失去生命减 1 费。", "3 费打 22，战斗中每次失去生命减 1 费。"),
    "Bloodletting": Rule("放血", 47, 62, "energy risk", "失去 3 生命换 2 能量。", "失去 3 生命换 3 能量。"),
    "Bludgeon": Rule("重锤", 65, 78, "attack", "3 费打 32，容易挤占防守能量。", "3 费打 42，容易挤占防守能量。"),
    "Body Slam": Rule("全身撞击", 34, 86, "convert", "1 费把当前格挡转为等量基础伤害，不消耗格挡。", "零费把当前格挡转为等量基础伤害，不消耗格挡。"),
    "Brutality": Rule("残暴", 44, 41, "draw risk", "回合开始失去 1 生命，多抽 1 张。", "固有，回合开始失去 1 生命，多抽 1 张。"),
    "Burning Pact": Rule("燃烧契约", 56, 74, "draw burn", "消耗一张手牌再抽 2，可清理杂牌。", "消耗一张手牌再抽 3，可清理杂牌。"),
    "Carnage": Rule("残杀", 67, 80, "attack", "2 费打 20，虚无，不用会消耗。", "2 费打 28，虚无，不用会消耗。"),
    "Clash": Rule("交锋", 21, 27, "attack", "零费打 14，手里有非攻击牌就打不出。", "零费打 18，手里有非攻击牌就打不出。"),
    "Cleave": Rule("顺劈斩", 64, 63, "area attack", "1 费群攻 8，能同时处理多个目标。", "1 费群攻 11，能同时处理多个目标。"),
    "Clothesline": Rule("金刚臂", 58, 75, "attack defense", "2 费打 12，附加 2 层虚弱。", "2 费打 14，附加 3 层虚弱。"),
    "Combust": Rule("自燃", 55, 68, "area risk", "回合结束失去 1 生命，群伤 5，长战会持续掉血。", "回合结束失去 1 生命，群伤 7，长战会持续掉血。"),
    "Corruption": Rule("腐化", 56, 88, "burn engine", "3 费让技能免费，打出就消耗，长战要留防守。", "2 费让技能免费，打出就消耗，长战要留防守。"),
    "Dark Embrace": Rule("黑暗之拥", 38, 85, "payoff", "2 费，每消耗一张牌就抽 1 张。", "1 费，每消耗一张牌就抽 1 张。"),
    "Demon Form": Rule("恶魔形态", 54, 72, "source", "3 费启动，每回合增加 2 力量，短战慢。", "3 费启动，每回合增加 3 力量，短战慢。"),
    "Disarm": Rule("缴械", 64, 76, "defense once", "削弱敌人 2 力量，克制多段攻击，消耗。", "削弱敌人 3 力量，克制多段攻击，消耗。"),
    "Double Tap": Rule("双发", 47, 50, "repeat", "本回合下一张攻击打两次，需预留能量。", "本回合接下来两张攻击各打两次。"),
    "Dropkick": Rule("飞身踢", 43, 47, "attack", "打 5，目标易伤才返 1 能量并抽 1。", "打 8，目标易伤才返 1 能量并抽 1。"),
    "Dual Wield": Rule("双持", 40, 45, "repeat", "复制一张攻击或能力，需有合适目标。", "复制一张攻击或能力两次，注意手牌上限。"),
    "Entrench": Rule("巩固", 30, 83, "double", "2 费翻倍现有格挡，空甲时无收益。", "1 费翻倍现有格挡，空甲时无收益。"),
    "Evolve": Rule("进化", 35, 67, "status", "抽到状态牌时补抽 1 张。", "抽到状态牌时补抽 2 张。"),
    "Exhume": Rule("发掘", 39, 63, "recover once", "1 费取回已消耗的牌，自身消耗。", "零费取回已消耗的牌，自身消耗。"),
    "Feed": Rule("狂宴", 75, 84, "attack once", "打 10，斩杀可永久加 3 生命上限，消耗。", "打 12，斩杀可永久加 4 生命上限，消耗。"),
    "Feel No Pain": Rule("无惧疼痛", 42, 75, "payoff", "每消耗一张牌获得 3 格挡。", "每消耗一张牌获得 4 格挡。"),
    "Fiend Fire": Rule("恶魔之焰", 65, 83, "attack multi burn once", "消耗其余手牌，每张打 7，自身消耗，先打出核心。", "消耗其余手牌，每张打 10，自身消耗，先打出核心。"),
    "Fire Breathing": Rule("火焰吐息", 32, 65, "status", "抽到状态或诅咒时群伤 6。", "抽到状态或诅咒时群伤 10。"),
    "Flame Barrier": Rule("火焰屏障", 66, 82, "defense guard", "2 费 12 格挡，本回合每次受攻击反伤 4。", "2 费 16 格挡，本回合每次受攻击反伤 6。"),
    "Flex": Rule("活动肌肉", 39, 53, "temp", "本回合临时增加 2 力量。", "本回合临时增加 4 力量。"),
    "Ghostly Armor": Rule("幽灵铠甲", 54, 59, "defense guard", "1 费 10 格挡，虚无，不用会消耗。", "1 费 13 格挡，虚无，不用会消耗。"),
    "Havoc": Rule("破灭", 35, 62, "burn", "1 费打出并消耗牌堆顶牌，可能损失核心。", "零费打出并消耗牌堆顶牌，可能损失核心。"),
    "Headbutt": Rule("头槌", 56, 53, "attack", "打 9，把弃牌放回牌堆顶，方便复用关键牌。", "打 12，把弃牌放回牌堆顶，方便复用关键牌。"),
    "Heavy Blade": Rule("重刃", 43, 67, "attack scale", "2 费打 14，力量加成按 3 倍算。", "2 费打 14，力量加成按 5 倍算。"),
    "Hemokinesis": Rule("御血术", 61, 74, "attack risk", "失去 2 生命，1 费打 15。", "失去 2 生命，1 费打 20。"),
    "Immolate": Rule("燔祭", 72, 80, "area attack debris", "2 费群攻 21，弃牌堆增加一张灼伤。", "2 费群攻 28，弃牌堆增加一张灼伤。"),
    "Impervious": Rule("岿然不动", 72, 78, "defense guard once", "2 费一次性获得 30 格挡，消耗。", "2 费一次性获得 40 格挡，消耗。"),
    "Infernal Blade": Rule("地狱之刃", 43, 61, "once", "1 费生成本回合免费的随机攻击，消耗。", "零费生成本回合免费的随机攻击，消耗。"),
    "Inflame": Rule("燃烧", 69, 85, "source", "本场战斗增加 2 力量。", "本场战斗增加 3 力量。"),
    "Intimidate": Rule("威吓", 45, 56, "defense once", "全体虚弱 1 层，消耗。", "全体虚弱 2 层，消耗。"),
    "Iron Wave": Rule("铁斩波", 52, 58, "attack defense", "1 费打 5，同时给 5 格挡。", "1 费打 7，同时给 7 格挡。"),
    "Juggernaut": Rule("势不可当", 37, 60, "convert", "每次获得格挡对随机敌人打 5，依赖触发频率。", "每次获得格挡对随机敌人打 7，依赖触发频率。"),
    "Limit Break": Rule("突破极限", 32, 74, "amplify once", "力量翻倍后消耗，零力量时无收益。", "力量翻倍，不再消耗，可在洗牌后复用。"),
    "Metallicize": Rule("金属化", 51, 57, "defense", "回合结束加 3 格挡，当回合出牌时用不到。", "回合结束加 4 格挡，当回合出牌时用不到。"),
    "Offering": Rule("祭品", 74, 74, "draw energy risk once", "失去 6 生命，得 2 能量并抽 3，消耗。", "失去 6 生命，得 2 能量并抽 5，消耗。"),
    "Perfected Strike": Rule("完美打击", 52, 74, "attack", "2 费基础 6，每张打击牌再加 2，删打击会减伤。", "2 费基础 6，每张打击牌再加 3，删打击会减伤。"),
    "Pommel Strike": Rule("剑柄打击", 57, 82, "attack draw", "1 费打 9 并抽 1 张。", "1 费打 10 并抽 2 张。"),
    "Power Through": Rule("硬撑", 59, 68, "defense guard debris", "1 费 15 格挡，手里增加两张伤口。", "1 费 20 格挡，手里增加两张伤口。"),
    "Pummel": Rule("连续拳", 53, 70, "attack multi once", "每段打 2，共 4 段，消耗。", "每段打 2，共 5 段，消耗。"),
    "Rage": Rule("狂怒", 43, 55, "defense", "本回合之后每打出攻击获得 3 格挡。", "本回合之后每打出攻击获得 5 格挡。"),
    "Rampage": Rule("暴走", 46, 58, "attack", "初始打 8，每次打出本场再加 5，需快速循环。", "初始打 8，每次打出本场再加 8，需快速循环。"),
    "Reaper": Rule("死亡收割", 55, 42, "area heal once", "群攻 4，按未格挡伤害回血，消耗。", "群攻 5，按未格挡伤害回血，消耗。"),
    "Reckless Charge": Rule("无谋冲锋", 47, 44, "attack debris", "零费打 7，晕眩混入抽牌堆。", "零费打 10，晕眩混入抽牌堆。"),
    "Rupture": Rule("撕裂", 29, 71, "rupture", "每次因卡牌失去生命才增加 1 力量。", "每次因卡牌失去生命才增加 2 力量。"),
    "Searing Blow": Rule("灼热攻击", 42, 65, "attack", "2 费单体 {0} 伤害，可反复升级。"),
    "Second Wind": Rule("重振精神", 48, 69, "burn defense guard", "消耗其余非攻击手牌，每张换 5 格挡，小心误烧。", "消耗其余非攻击手牌，每张换 7 格挡，小心误烧。"),
    "Seeing Red": Rule("盛怒", 47, 68, "energy once", "花 1 费获得 2 能量，消耗。", "零费获得 2 能量，消耗。"),
    "Sentinel": Rule("哨卫", 39, 55, "defense fuel", "5 格挡，若被消耗则给 2 能量。", "8 格挡，若被消耗则给 3 能量。"),
    "Sever Soul": Rule("断魂斩", 45, 60, "attack burn", "2 费打 16，消耗所有非攻击手牌，可能误烧。", "2 费打 22，消耗所有非攻击手牌，可能误烧。"),
    "Shockwave": Rule("震荡波", 69, 74, "defense once", "全体各 3 层虚弱和易伤，消耗。", "全体各 5 层虚弱和易伤，消耗。"),
    "Shrug It Off": Rule("耸肩无视", 61, 65, "defense guard draw", "1 费 8 格挡并抽 1 张。", "1 费 11 格挡并抽 1 张。"),
    "Spot Weakness": Rule("观察弱点", 62, 79, "source", "敌人有攻击意图时增加 3 力量。", "敌人有攻击意图时增加 4 力量。"),
    "Sword Boomerang": Rule("飞剑回旋镖", 55, 72, "attack multi", "随机 3 段，每段打 3，多目标时会分散。", "随机 4 段，每段打 3，多目标时会分散。"),
    "Thunderclap": Rule("闪电霹雳", 51, 48, "attack area", "群攻 4，再给全体 1 层易伤。", "群攻 7，再给全体 1 层易伤。"),
    "True Grit": Rule("坚毅", 52, 87, "defense burn", "7 格挡，随机消耗手牌，可能误烧核心。", "9 格挡，可指定消耗目标来保住核心。"),
    "Twin Strike": Rule("双重打击", 63, 72, "attack multi", "1 费两段各打 5。", "1 费两段各打 7。"),
    "Uppercut": Rule("上勾拳", 62, 96, "attack defense", "打 13，附加虚弱和易伤各 1 层。", "打 13，附加虚弱和易伤各 2 层。"),
    "Warcry": Rule("战吼", 32, 66, "once", "抽 1 再放回 1 张到牌堆顶，消耗。", "抽 2 再放回 1 张到牌堆顶，消耗。"),
    "Whirlwind": Rule("旋风斩", 60, 82, "attack area multi", "每投入 1 能量群攻一段，每段打 5。", "每投入 1 能量群攻一段，每段打 8。"),
    "Wild Strike": Rule("狂野打击", 54, 53, "attack debris", "1 费打 12，伤口混入抽牌堆。", "1 费打 17，伤口混入抽牌堆。"),
}
# fmt: on
