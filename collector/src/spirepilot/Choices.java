package spirepilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.cards.AbstractCard;
import com.megacrit.cardcrawl.characters.AbstractPlayer;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;
import com.megacrit.cardcrawl.events.AbstractEvent;
import com.megacrit.cardcrawl.events.AbstractImageEvent;
import com.megacrit.cardcrawl.events.GenericEventDialog;
import com.megacrit.cardcrawl.events.RoomEventDialog;
import com.megacrit.cardcrawl.events.beyond.Falling;
import com.megacrit.cardcrawl.events.beyond.MindBloom;
import com.megacrit.cardcrawl.events.beyond.MoaiHead;
import com.megacrit.cardcrawl.events.beyond.MysteriousSphere;
import com.megacrit.cardcrawl.events.beyond.SecretPortal;
import com.megacrit.cardcrawl.events.beyond.SensoryStone;
import com.megacrit.cardcrawl.events.beyond.TombRedMask;
import com.megacrit.cardcrawl.events.beyond.WindingHalls;
import com.megacrit.cardcrawl.events.city.Addict;
import com.megacrit.cardcrawl.events.city.BackToBasics;
import com.megacrit.cardcrawl.events.city.Beggar;
import com.megacrit.cardcrawl.events.city.Colosseum;
import com.megacrit.cardcrawl.events.city.CursedTome;
import com.megacrit.cardcrawl.events.city.DrugDealer;
import com.megacrit.cardcrawl.events.city.ForgottenAltar;
import com.megacrit.cardcrawl.events.city.Ghosts;
import com.megacrit.cardcrawl.events.city.KnowingSkull;
import com.megacrit.cardcrawl.events.city.MaskedBandits;
import com.megacrit.cardcrawl.events.city.Nest;
import com.megacrit.cardcrawl.events.city.TheJoust;
import com.megacrit.cardcrawl.events.city.TheLibrary;
import com.megacrit.cardcrawl.events.city.TheMausoleum;
import com.megacrit.cardcrawl.events.city.Vampires;
import com.megacrit.cardcrawl.events.exordium.BigFish;
import com.megacrit.cardcrawl.events.exordium.Cleric;
import com.megacrit.cardcrawl.events.exordium.DeadAdventurer;
import com.megacrit.cardcrawl.events.exordium.GoldenIdolEvent;
import com.megacrit.cardcrawl.events.exordium.GoldenWing;
import com.megacrit.cardcrawl.events.exordium.GoopPuddle;
import com.megacrit.cardcrawl.events.exordium.LivingWall;
import com.megacrit.cardcrawl.events.exordium.Mushrooms;
import com.megacrit.cardcrawl.events.exordium.ScrapOoze;
import com.megacrit.cardcrawl.events.exordium.ShiningLight;
import com.megacrit.cardcrawl.events.exordium.Sssserpent;
import com.megacrit.cardcrawl.events.shrines.AccursedBlacksmith;
import com.megacrit.cardcrawl.events.shrines.Bonfire;
import com.megacrit.cardcrawl.events.shrines.Designer;
import com.megacrit.cardcrawl.events.shrines.Duplicator;
import com.megacrit.cardcrawl.events.shrines.FaceTrader;
import com.megacrit.cardcrawl.events.shrines.FountainOfCurseRemoval;
import com.megacrit.cardcrawl.events.shrines.GoldShrine;
import com.megacrit.cardcrawl.events.shrines.Lab;
import com.megacrit.cardcrawl.events.shrines.Nloth;
import com.megacrit.cardcrawl.events.shrines.PurificationShrine;
import com.megacrit.cardcrawl.events.shrines.Transmogrifier;
import com.megacrit.cardcrawl.events.shrines.UpgradeShrine;
import com.megacrit.cardcrawl.events.shrines.WeMeetAgain;
import com.megacrit.cardcrawl.events.shrines.WomanInBlue;
import com.megacrit.cardcrawl.map.MapEdge;
import com.megacrit.cardcrawl.map.MapRoomNode;
import com.megacrit.cardcrawl.neow.NeowEvent;
import com.megacrit.cardcrawl.neow.NeowReward;
import com.megacrit.cardcrawl.potions.AbstractPotion;
import com.megacrit.cardcrawl.potions.PotionSlot;
import com.megacrit.cardcrawl.relics.AbstractRelic;
import com.megacrit.cardcrawl.rewards.RewardItem;
import com.megacrit.cardcrawl.rewards.chests.AbstractChest;
import com.megacrit.cardcrawl.rooms.AbstractRoom;
import com.megacrit.cardcrawl.rooms.CampfireUI;
import com.megacrit.cardcrawl.rooms.RestRoom;
import com.megacrit.cardcrawl.rooms.ShopRoom;
import com.megacrit.cardcrawl.rooms.TreasureRoom;
import com.megacrit.cardcrawl.rooms.TreasureRoomBoss;
import com.megacrit.cardcrawl.screens.CardRewardScreen;
import com.megacrit.cardcrawl.screens.CombatRewardScreen;
import com.megacrit.cardcrawl.screens.select.BossRelicSelectScreen;
import com.megacrit.cardcrawl.screens.select.GridCardSelectScreen;
import com.megacrit.cardcrawl.shop.ShopScreen;
import com.megacrit.cardcrawl.shop.StorePotion;
import com.megacrit.cardcrawl.shop.StoreRelic;
import com.megacrit.cardcrawl.ui.buttons.LargeDialogOptionButton;
import com.megacrit.cardcrawl.ui.buttons.ProceedButton;
import com.megacrit.cardcrawl.ui.buttons.SingingBowlButton;
import com.megacrit.cardcrawl.ui.buttons.SkipCardButton;
import com.megacrit.cardcrawl.ui.campfire.AbstractCampfireOption;
import java.lang.reflect.Field;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** Only inspect the visible choice screen. Never call a reward generator or input handler. */
final class Choices {
    private static final Set<RewardItem> HANDLED_CARD_REWARDS =
            Collections.newSetFromMap(new IdentityHashMap<>());
    private static int handledFloor = -1;
    private static int shopVisitedFloor = -1;

    private Choices() {}

    static void markShopVisited() {
        shopVisitedFloor = AbstractDungeon.floorNum;
    }

    static boolean isShopVisited() {
        return shopVisitedFloor == AbstractDungeon.floorNum;
    }

    static void markCardRewardHandled(RewardItem item) {
        if (item == null) return;
        syncHandledFloor();
        HANDLED_CARD_REWARDS.add(item);
    }

    static boolean isCardRewardHandled(RewardItem item) {
        syncHandledFloor();
        return item != null && HANDLED_CARD_REWARDS.contains(item);
    }

    private static void syncHandledFloor() {
        int floor = AbstractDungeon.floorNum;
        if (floor != handledFloor) {
            HANDLED_CARD_REWARDS.clear();
            handledFloor = floor;
        }
    }

    static boolean canChooseRoute(AbstractRoom.RoomPhase phase, boolean clicked) {
        // Neow and combat rewards both open a selectable map with a Back button.
        return phase == AbstractRoom.RoomPhase.COMPLETE && !clicked;
    }

    static boolean isProceedVisible() {
        if (AbstractDungeon.overlayMenu == null || AbstractDungeon.overlayMenu.proceedButton == null) {
            return false;
        }
        try {
            return !(boolean) read(ProceedButton.class, AbstractDungeon.overlayMenu.proceedButton, "isHidden");
        } catch (ReflectiveOperationException ignored) {
            return false;
        }
    }

    static boolean applicable(AbstractRoom room) {
        if (AbstractDungeon.isScreenUp) {
            switch (AbstractDungeon.screen) {
                case MAP:
                    return AbstractDungeon.dungeonMapScreen != null
                            && canChooseRoute(room.phase, AbstractDungeon.dungeonMapScreen.clicked);
                case COMBAT_REWARD:
                case CARD_REWARD:
                case BOSS_REWARD:
                case GRID:
                case SHOP:
                    return true;
                default:
                    return false;
            }
        }
        if (room instanceof RestRoom) return true;
        if (room instanceof TreasureRoom || room instanceof TreasureRoomBoss) return true;
        if (room instanceof ShopRoom) return true;
        if (room.event instanceof NeowEvent) return true;
        if (room.phase == AbstractRoom.RoomPhase.EVENT && room.event != null) return true;
        return room.phase == AbstractRoom.RoomPhase.COMPLETE && isProceedVisible();
    }

    static JsonObject capture(AbstractRoom room) throws ReflectiveOperationException {
        JsonObject result;
        if (AbstractDungeon.isScreenUp) {
            switch (AbstractDungeon.screen) {
                case MAP: result = map(); break;
                case COMBAT_REWARD: result = combatReward(); break;
                case CARD_REWARD: result = reward(); break;
                case BOSS_REWARD: result = bossRelic(); break;
                case SHOP: result = shop(); break;
                case GRID: result = grid(); break;
                default: return null;
            }
        } else if (room instanceof RestRoom) {
            result = campfire((RestRoom) room);
            if (result == null && isProceedVisible()) result = proceedOnly(false);
        } else if (room instanceof TreasureRoom) {
            result = chest(((TreasureRoom) room).chest);
        } else if (room instanceof TreasureRoomBoss) {
            result = chest(((TreasureRoomBoss) room).chest);
        } else if (room instanceof ShopRoom) {
            result = proceedOnly(true);
        } else {
            result = dialog(room.event);
            if (result == null && room.phase == AbstractRoom.RoomPhase.COMPLETE && isProceedVisible()) {
                result = proceedOnly(false);
            }
        }
        if (result == null) return null;
        AbstractPlayer player = AbstractDungeon.player;
        JsonObject self = new JsonObject();
        self.addProperty("hp", player.currentHealth);
        self.addProperty("max_hp", player.maxHealth);
        self.addProperty("gold", player.gold);
        result.add("player", self);
        JsonArray deck = new JsonArray();
        for (AbstractCard c : player.masterDeck.group) {
            if (c == null || c.cardID == null || c.cardID.isEmpty()) continue;
            deck.add(card(c));
        }
        result.add("deck", deck);
        if (AbstractDungeon.bossKey != null && !AbstractDungeon.bossKey.isEmpty()) {
            result.addProperty("boss", AbstractDungeon.bossKey);
        }
        JsonArray potions = new JsonArray();
        for (int i = 0; i < player.potions.size(); i++) {
            AbstractPotion p = player.potions.get(i);
            if (p == null || p instanceof PotionSlot
                    || p.ID == null || p.ID.isEmpty() || "Potion Slot".equals(p.ID)) {
                continue;
            }
            JsonObject pItem = new JsonObject();
            pItem.addProperty("slot", i);
            pItem.addProperty("id", p.ID);
            pItem.addProperty("name", (p.name != null && !p.name.isEmpty()) ? p.name : p.ID);
            potions.add(pItem);
        }
        result.add("potions", potions);
        return result;
    }

    private static JsonObject card(AbstractCard c) {
        JsonObject item = new JsonObject();
        item.addProperty("id", c.cardID);
        item.addProperty("type", c.type != null ? c.type.name() : "SKILL");
        item.addProperty("name", (c.name != null && !c.name.isEmpty()) ? c.name : c.cardID);
        item.addProperty("upgrades", c.timesUpgraded);
        item.addProperty("can_upgrade", c.canUpgrade());
        return item;
    }

    static String clean(String text) {
        if (text == null) return "";
        return text.replaceAll("#[rgbypkw]", "").replaceAll("\\s+NL\\s+", " ")
                .replaceAll("[\\[\\]]", "").replaceAll("\\s+", " ").trim();
    }

    private static JsonObject option(String kind, String label, boolean enabled) {
        JsonObject item = new JsonObject();
        String safeKind = (kind != null && !kind.isEmpty()) ? kind : "unknown";
        String cleaned = clean(label);
        if (cleaned.isEmpty()) cleaned = safeKind;
        item.addProperty("kind", safeKind);
        item.addProperty("label", cleaned);
        item.addProperty("enabled", enabled);
        return item;
    }

    private static JsonObject scene(String type, JsonArray options) {
        if (options.size() == 0) return null;
        JsonObject result = new JsonObject();
        result.addProperty("scene", type);
        result.add("options", options);
        return result;
    }

    // Use the declaring class, including for fields inherited by modded screens.
    @SuppressWarnings("unchecked")
    static <T> T read(Class<?> owner, Object instance, String field)
            throws ReflectiveOperationException {
        Field f = owner.getDeclaredField(field);
        f.setAccessible(true);
        return (T) f.get(instance);
    }

    private static JsonObject combatReward() {
        CombatRewardScreen screen = AbstractDungeon.combatRewardScreen;
        if (screen == null || screen.rewards == null) return null;
        boolean hasSlot = false;
        for (AbstractPotion p : AbstractDungeon.player.potions) {
            if (p instanceof PotionSlot) {
                hasSlot = true;
                break;
            }
        }
        boolean sozu = AbstractDungeon.player.hasRelic("Sozu");
        JsonArray options = new JsonArray();
        for (RewardItem item : screen.rewards) {
            if (item == null || item.isDone || item.ignoreReward) continue;
            if (item.type == RewardItem.RewardType.CARD && isCardRewardHandled(item)) continue;
            String kind;
            boolean enabled = true;
            switch (item.type) {
                case GOLD: kind = "gold"; break;
                case STOLEN_GOLD: kind = "stolen_gold"; break;
                case RELIC: kind = "relic"; break;
                case CARD: kind = "card"; break;
                case POTION:
                    kind = "potion";
                    enabled = hasSlot && !sozu;
                    break;
                case EMERALD_KEY: kind = "emerald_key"; break;
                case SAPPHIRE_KEY: kind = "sapphire_key"; break;
                default: kind = "unknown"; break;
            }
            JsonObject opt = option(kind, item.text != null ? item.text : kind, enabled);
            if (item.relic != null) opt.addProperty("id", item.relic.relicId);
            if (item.potion != null) opt.addProperty("id", item.potion.ID);
            options.add(opt);
        }
        if (isProceedVisible()) {
            options.add(option("proceed", "继续前进", true));
        }
        return scene("combat_reward", options);
    }

    private static JsonObject bossRelic() {
        BossRelicSelectScreen screen = AbstractDungeon.bossRelicScreen;
        if (screen == null || screen.relics == null || screen.relics.isEmpty()) return null;
        JsonArray options = new JsonArray();
        for (AbstractRelic relic : screen.relics) {
            if (relic == null) continue;
            JsonObject opt = option("relic", relic.name, true);
            opt.addProperty("id", relic.relicId);
            options.add(opt);
        }
        options.add(option("skip", "跳过首领遗物", true));
        return scene("boss_relic", options);
    }

    private static JsonObject chest(AbstractChest chest) {
        JsonArray options = new JsonArray();
        if (chest != null && !chest.isOpen) {
            options.add(option("open", "打开宝箱", true));
            return scene("chest", options);
        }
        if (isProceedVisible()) {
            options.add(option("proceed", "继续前进", true));
            return scene("chest", options);
        }
        return null;
    }

    private static JsonObject proceedOnly(boolean shopRoom) {
        JsonArray options = new JsonArray();
        if (shopRoom && !isShopVisited()) {
            options.add(option("open_shop", "打开商店", true));
        }
        if (isProceedVisible()) {
            options.add(option("proceed", "继续前进", true));
        }
        return scene("proceed", options);
    }

    private static JsonObject dialog(AbstractEvent event) throws ReflectiveOperationException {
        if (event == null) return null;
        JsonArray options = new JsonArray();
        if (event instanceof NeowEvent) {
            List<LargeDialogOptionButton> buttons = RoomEventDialog.optionList;
            if (!RoomEventDialog.waitForInput || buttons == null || buttons.isEmpty()
                    || !(boolean) read(RoomEventDialog.class, event.roomEventText, "show")) return null;
            if (buttons.size() == 1) {
                LargeDialogOptionButton b = buttons.get(0);
                if (b.pressed) return null;
                options.add(option("continue", b.msg, !b.isDisabled));
                JsonObject cont = scene("event", options);
                cont.addProperty("event", "NeowEvent");
                return cont;
            }
            List<NeowReward> rewards = read(NeowEvent.class, event, "rewards");
            if (rewards == null || rewards.size() != buttons.size()) return null;
            for (int i = 0; i < buttons.size(); i++) {
                LargeDialogOptionButton button = buttons.get(i);
                NeowReward reward = rewards.get(i);
                if (button.pressed || reward.type == null || reward.drawback == null
                        || reward.optionLabel == null || !clean(button.msg).equals(clean(reward.optionLabel))) {
                    return null;
                }
                JsonObject item = option(reward.type.name(), button.msg, !button.isDisabled);
                item.addProperty("drawback", reward.drawback.name());
                options.add(item);
            }
            return scene("neow", options);
        }

        List<LargeDialogOptionButton> buttons;
        if (!(event instanceof AbstractImageEvent)) {
            if (!RoomEventDialog.waitForInput || event.roomEventText == null
                    || !(boolean) read(RoomEventDialog.class, event.roomEventText, "show")) {
                return null;
            }
            buttons = RoomEventDialog.optionList;
        } else {
            if (event.imageEventText == null || !GenericEventDialog.waitForInput
                    || !(boolean) read(GenericEventDialog.class, null, "show")) {
                return null;
            }
            buttons = event.imageEventText.optionList;
        }
        if (buttons == null || buttons.isEmpty()) return null;
        if (buttons.size() == 1) {
            LargeDialogOptionButton b = buttons.get(0);
            if (b.pressed) return null;
            String label = clean(b.msg);
            String kind = (label.contains("战斗") || label.toLowerCase(Locale.ROOT).contains("fight"))
                    ? "fight"
                    : (label.contains("离开") || label.toLowerCase(Locale.ROOT).contains("leave"))
                    ? "leave" : "continue";
            options.add(option(kind, b.msg, !b.isDisabled));
            JsonObject single = scene("event", options);
            single.addProperty("event", event.getClass().getSimpleName());
            return single;
        }
        String[] kinds = eventKinds(event, buttons);
        for (int i = 0; i < buttons.size(); i++) {
            LargeDialogOptionButton b = buttons.get(i);
            if (b.pressed) return null;
            JsonObject item = option(kinds != null ? kinds[i] : "unknown", b.msg, !b.isDisabled);
            if (event.getClass() == ScrapOoze.class && kinds != null && i == 0) {
                item.addProperty("damage", (int) read(ScrapOoze.class, event, "dmg"));
                item.addProperty("chance", (int) read(ScrapOoze.class, event, "relicObtainChance"));
            }
            if (event.getClass() == DeadAdventurer.class && kinds != null && i == 0) {
                item.addProperty("chance", (int) read(DeadAdventurer.class, event, "encounterChance"));
            }
            options.add(item);
        }
        JsonObject result = scene("event", options);
        result.addProperty("event", event.getClass().getSimpleName());
        return result;
    }

    private static String[] eventKinds(AbstractEvent event, List<LargeDialogOptionButton> buttons)
            throws ReflectiveOperationException {
        int count = buttons.size();
        Class<?> cls = event.getClass();
        // Exordium events
        if (cls == BigFish.class && count == 3) {
            return new String[]{"heal", "max_hp", "relic_curse"};
        }
        if (cls == GoldenWing.class && count == 3
                && "INTRO".equals(String.valueOf(read(GoldenWing.class, event, "screen")))) {
            return new String[]{"pray", "destroy", "leave"};
        }
        if (cls == GoldenIdolEvent.class) {
            int num = (int) read(GoldenIdolEvent.class, event, "screenNum");
            if (num == 0 && count == 2) return new String[]{"take_idol", "leave"};
            if (num == 1 && count == 3) return new String[]{"injury", "damage", "max_hp_loss"};
        }
        if (cls == LivingWall.class && count == 3
                && "INTRO".equals(String.valueOf(read(LivingWall.class, event, "screen")))) {
            return new String[]{"forget", "change", "grow"};
        }
        if (cls == ShiningLight.class && count == 2
                && "INTRO".equals(String.valueOf(read(ShiningLight.class, event, "screen")))) {
            return new String[]{"enter", "leave"};
        }
        if (cls == ScrapOoze.class && count == 2
                && (int) read(ScrapOoze.class, event, "screenNum") == 0) {
            return new String[]{"reach", "leave"};
        }
        if (cls == Sssserpent.class && count == 2
                && "INTRO".equals(String.valueOf(read(Sssserpent.class, event, "screen")))) {
            return new String[]{"agree", "disagree"};
        }
        if (cls == GoopPuddle.class && count == 2
                && "INTRO".equals(String.valueOf(read(GoopPuddle.class, event, "screen")))) {
            return new String[]{"gather", "leave"};
        }
        if (cls == Cleric.class && count == 3
                && (int) read(AbstractEvent.class, event, "screenNum") == 0) {
            return new String[]{"heal", "purify", "leave"};
        }
        if (cls == Mushrooms.class && count == 2
                && (int) read(Mushrooms.class, event, "screenNum") == 0) {
            return new String[]{"stomp", "eat"};
        }
        if (cls == DeadAdventurer.class && count == 2
                && "INTRO".equals(String.valueOf(read(DeadAdventurer.class, event, "screen")))) {
            return new String[]{"search", "leave"};
        }
        // Shrine events (Acts 1-3)
        if (cls == AccursedBlacksmith.class && count == 3
                && (int) read(AccursedBlacksmith.class, event, "screenNum") == 0) {
            return new String[]{"forge", "rummage", "leave"};
        }
        if (cls == PurificationShrine.class && count == 2
                && "INTRO".equals(String.valueOf(read(PurificationShrine.class, event, "screen")))) {
            return new String[]{"pray", "leave"};
        }
        if (cls == UpgradeShrine.class && count == 2
                && "INTRO".equals(String.valueOf(read(UpgradeShrine.class, event, "screen")))) {
            return new String[]{"pray", "leave"};
        }
        if (cls == Transmogrifier.class && count == 2
                && "INTRO".equals(String.valueOf(read(Transmogrifier.class, event, "screen")))) {
            return new String[]{"pray", "leave"};
        }
        if (cls == Duplicator.class && count == 2
                && (int) read(Duplicator.class, event, "screenNum") == 0) {
            return new String[]{"pray", "leave"};
        }
        if (cls == GoldShrine.class && count == 3
                && "INTRO".equals(String.valueOf(read(GoldShrine.class, event, "screen")))) {
            return new String[]{"pray", "desecrate", "leave"};
        }
        if (cls == FountainOfCurseRemoval.class && count == 2
                && (int) read(FountainOfCurseRemoval.class, event, "screenNum") == 0) {
            return new String[]{"drink", "leave"};
        }
        if (cls == Bonfire.class && count == 2
                && "CHOOSE".equals(String.valueOf(read(Bonfire.class, event, "screen")))) {
            return new String[]{"offer", "leave"};
        }
        if (cls == FaceTrader.class && count == 3
                && "MAIN".equals(String.valueOf(read(FaceTrader.class, event, "screen")))) {
            return new String[]{"touch", "trade", "leave"};
        }
        if (cls == Lab.class && count == 1
                && "INTRO".equals(String.valueOf(read(Lab.class, event, "screen")))) {
            return new String[]{"search"};
        }
        if (cls == WomanInBlue.class && count == 4
                && "INTRO".equals(String.valueOf(read(WomanInBlue.class, event, "screen")))) {
            return new String[]{"buy_1", "buy_2", "buy_3", "leave"};
        }
        if (cls == WeMeetAgain.class && count == 4
                && "INTRO".equals(String.valueOf(read(WeMeetAgain.class, event, "screen")))) {
            return new String[]{"potion", "gold", "card", "attack"};
        }
        if (cls == Nloth.class && count == 3
                && (int) read(Nloth.class, event, "screenNum") == 0) {
            return new String[]{"trade_0", "trade_1", "leave"};
        }
        if (cls == Designer.class && count == 4
                && "MAIN".equals(String.valueOf(read(Designer.class, event, "curScreen")))) {
            return new String[]{"adjust", "clean", "full", "punch"};
        }
        // Act II (The City) events
        if (cls == Addict.class && count == 3 && (int) read(Addict.class, event, "screenNum") == 0) {
            return new String[]{"pay", "steal", "leave"};
        }
        if (cls == BackToBasics.class && count == 2
                && "INTRO".equals(String.valueOf(read(BackToBasics.class, event, "screen")))) {
            return new String[]{"elegance", "simplicity"};
        }
        if (cls == Beggar.class && count == 2
                && "INTRO".equals(String.valueOf(read(Beggar.class, event, "screen")))) {
            return new String[]{"pay", "leave"};
        }
        if (cls == Colosseum.class && count == 2) {
            return new String[]{"cowardice", "victory"};
        }
        if (cls == CursedTome.class && count == 2) {
            String scr = String.valueOf(read(CursedTome.class, event, "screen"));
            if ("INTRO".equals(scr)) return new String[]{"read", "leave"};
            if ("LAST_PAGE".equals(scr)) return new String[]{"take", "stop"};
            return new String[]{"continue", "stop"};
        }
        if (cls == DrugDealer.class && count == 3 && (int) read(DrugDealer.class, event, "screenNum") == 0) {
            return new String[]{"jax", "transform", "mutagen"};
        }
        if (cls == ForgottenAltar.class && count == 3
                && (int) read(AbstractEvent.class, event, "screenNum") == 0) {
            return new String[]{"idol", "sacrifice", "desecrate"};
        }
        if (cls == Ghosts.class && count == 2 && (int) read(Ghosts.class, event, "screenNum") == 0) {
            return new String[]{"accept", "refuse"};
        }
        if (cls == KnowingSkull.class && count == 4) {
            return new String[]{"potion", "gold", "card", "leave"};
        }
        if (cls == MaskedBandits.class && count == 2
                && "INTRO".equals(String.valueOf(read(MaskedBandits.class, event, "screen")))) {
            return new String[]{"pay", "fight"};
        }
        if (cls == Nest.class && count == 2 && (int) read(Nest.class, event, "screenNum") == 1) {
            return new String[]{"steal", "dagger"};
        }
        if (cls == TheJoust.class && count == 2) {
            return new String[]{"murderer", "owner"};
        }
        if (cls == TheLibrary.class && count == 2 && (int) read(TheLibrary.class, event, "screenNum") == 0) {
            return new String[]{"read", "sleep"};
        }
        if (cls == TheMausoleum.class && count == 2
                && "INTRO".equals(String.valueOf(read(TheMausoleum.class, event, "screen")))) {
            return new String[]{"open", "leave"};
        }
        if (cls == Vampires.class && count == 2 && (int) read(Vampires.class, event, "screenNum") == 0) {
            return new String[]{"accept", "refuse"};
        }
        // Act III (The Beyond) events
        if (cls == Falling.class && count == 3
                && "CHOICE".equals(String.valueOf(read(Falling.class, event, "screen")))) {
            return new String[]{"skill", "power", "attack"};
        }
        if (cls == MindBloom.class && count == 3
                && "INTRO".equals(String.valueOf(read(MindBloom.class, event, "screen")))) {
            String third = clean(buttons.get(2).msg);
            String k3 = (third.contains("999") || third.contains("富有")) ? "rich" : "heal";
            return new String[]{"fight", "upgrade", k3};
        }
        if (cls == MoaiHead.class && count == 3 && (int) read(MoaiHead.class, event, "screenNum") == 0) {
            return new String[]{"jump", "idol", "leave"};
        }
        if (cls == MysteriousSphere.class && count == 2
                && "INTRO".equals(String.valueOf(read(MysteriousSphere.class, event, "screen")))) {
            return new String[]{"open", "leave"};
        }
        if (cls == SecretPortal.class && count == 2
                && "INTRO".equals(String.valueOf(read(SecretPortal.class, event, "screen")))) {
            return new String[]{"enter", "leave"};
        }
        if (cls == SensoryStone.class && count == 3
                && "INTRO_2".equals(String.valueOf(read(SensoryStone.class, event, "screen")))) {
            return new String[]{"recall_1", "recall_2", "recall_3"};
        }
        if (cls == TombRedMask.class && count >= 2
                && "INTRO".equals(String.valueOf(read(TombRedMask.class, event, "screen")))) {
            if (count == 2) {
                String first = clean(buttons.get(0).msg);
                return new String[]{first.contains("面具") ? "mask" : "offer", "leave"};
            }
            if (count == 3) return new String[]{"mask", "offer", "leave"};
        }
        if (cls == WindingHalls.class && count == 3
                && (int) read(WindingHalls.class, event, "screenNum") == 1) {
            return new String[]{"madness", "focus", "retrace"};
        }
        return null;
    }

    private static String roomType(MapRoomNode node) {
        switch (node.room.getMapSymbol()) {
            case "M": return "fight";
            case "E": return node.hasEmeraldKey ? "burning" : "elite";
            case "?": return "event";
            case "R": return "rest";
            case "$": return "shop";
            case "T": return "chest";
            default: return "unknown";
        }
    }

    private static JsonObject map() {
        List<? extends List<MapRoomNode>> rows = AbstractDungeon.map;
        MapRoomNode current = AbstractDungeon.currMapNode;
        boolean initial = !AbstractDungeon.firstRoomChosen;
        int start = initial ? 0 : current.y + 1;
        if (rows == null || start < 0) return null;
        // Act IV (TheEnding) map has 5 rows where rows 0..2 are Rest -> Shop -> Elite (Shield & Spear),
        // row 3 is MonsterRoomBoss (Corrupt Heart), and row 4 is TrueVictoryRoom.
        int playableRows = "TheEnding".equals(AbstractDungeon.id)
                ? Math.min(3, rows.size())
                : rows.size();
        if (start >= playableRows) {
            // Top playable row (y == 14 in Acts I-III, y == 2 in Act IV): next step is the Act Boss icon.
            if (!initial && current != null && current.y == playableRows - 1) {
                JsonArray options = new JsonArray();
                options.add(option("enter_boss", "挑战本层首领", true));
                return scene("proceed", options);
            }
            return null;
        }
        JsonArray starts = new JsonArray();
        JsonArray flightStarts = new JsonArray();
        boolean canFly = !initial && AbstractDungeon.player != null
                && AbstractDungeon.player.hasRelic("WingedGreaves")
                && AbstractDungeon.player.getRelic("WingedGreaves").counter > 0;
        JsonArray nodes = new JsonArray();
        for (int y = start; y < playableRows; y++) {
            for (MapRoomNode node : rows.get(y)) {
                if (node.room == null || !node.hasEdges()) continue;
                if (y == start) {
                    if (initial || current.isConnectedTo(node)) {
                        starts.add(node.x);
                    } else if (canFly) {
                        starts.add(node.x);
                        flightStarts.add(node.x);
                    }
                }
                JsonObject item = new JsonObject();
                item.addProperty("x", node.x);
                item.addProperty("y", node.y);
                item.addProperty("kind", roomType(node));
                JsonArray next = new JsonArray();
                for (MapEdge edge : node.getEdges()) {
                    if (y == playableRows - 1) continue; // terminal boss edge
                    if (edge.dstY != y + 1) return null;
                    next.add(edge.dstX);
                }
                item.add("next", next);
                nodes.add(item);
            }
        }
        if (starts.size() == 0) return null;
        JsonObject result = new JsonObject();
        result.addProperty("scene", "map");
        result.add("starts", starts);
        if (flightStarts.size() > 0) {
            result.add("flight_starts", flightStarts);
        }
        result.add("nodes", nodes);
        return result;
    }

    private static JsonObject reward() throws ReflectiveOperationException {
        CardRewardScreen screen = AbstractDungeon.cardRewardScreen;
        if (screen == null || screen.rewardGroup == null || screen.rewardGroup.isEmpty()
                || screen.hasTakenAll || screen.discoveryCard != null) return null;
        if ((boolean) read(CardRewardScreen.class, screen, "discovery")
                || (boolean) read(CardRewardScreen.class, screen, "codex")
                || (boolean) read(CardRewardScreen.class, screen, "chooseOne")) {
            return null;
        }
        JsonArray options = new JsonArray();
        for (AbstractCard c : screen.rewardGroup) {
            if (c == null || c.cardID == null || c.cardID.isEmpty()) continue;
            JsonObject item = option("card", (c.name != null && !c.name.isEmpty()) ? c.name : c.cardID, true);
            item.addProperty("id", c.cardID);
            item.addProperty("upgrades", c.timesUpgraded);
            options.add(item);
        }
        SkipCardButton skip = read(CardRewardScreen.class, screen, "skipButton");
        if (skip != null && !(boolean) read(SkipCardButton.class, skip, "isHidden")) {
            options.add(option("skip", "跳过", !skip.screenDisabled));
        }
        SingingBowlButton bowl = read(CardRewardScreen.class, screen, "bowlButton");
        if (bowl != null && !bowl.isHidden()) options.add(option("bowl", "增加最大生命", true));
        return scene("card_reward", options);
    }

    private static JsonObject grid() throws ReflectiveOperationException {
        GridCardSelectScreen screen = AbstractDungeon.gridSelectScreen;
        if (screen == null || screen.targetGroup == null || screen.confirmScreenUp
                || screen.isJustForConfirming) return null;
        int numCards = Math.max(1, (int) read(GridCardSelectScreen.class, screen, "numCards"));
        if (screen.selectedCards.size() >= numCards) return null;
        String type = screen.forUpgrade ? "upgrade" : screen.forPurge ? "remove"
                : screen.forTransform ? "transform" : null;
        if (type == null) return null;
        JsonArray items = new JsonArray();
        for (AbstractCard c : screen.targetGroup.group) {
            if (c == null || c.cardID == null || c.cardID.isEmpty()) continue;
            if (screen.selectedCards.contains(c)) continue;
            JsonObject item = card(c);
            item.addProperty("kind", "target");
            item.addProperty("label", (c.name != null && !c.name.isEmpty()) ? c.name : c.cardID);
            item.addProperty("enabled", !screen.forUpgrade || c.canUpgrade());
            items.add(item);
        }
        JsonObject result = scene(type, items);
        if (result != null) {
            boolean canCancel = (boolean) read(GridCardSelectScreen.class, screen, "canCancel");
            result.addProperty("can_cancel", canCancel);
        }
        return result;
    }

    private static JsonObject campfire(RestRoom room) throws ReflectiveOperationException {
        CampfireUI ui = room.campfireUI;
        if (ui == null || CampfireUI.hidden || ui.somethingSelected) return null;
        List<AbstractCampfireOption> buttons = read(CampfireUI.class, ui, "buttons");
        JsonArray options = new JsonArray();
        for (AbstractCampfireOption b : buttons) {
            String kind = b.getClass().getSimpleName().replace("Option", "").toLowerCase(Locale.ROOT);
            String text = read(AbstractCampfireOption.class, b, "label");
            options.add(option(kind, text, b.usable));
        }
        return scene("campfire", options);
    }

    private static void product(JsonArray items, String kind, String name, String id,
                                int price, boolean available) {
        if (price < 0) return;
        JsonObject item = option(kind, name, available);
        item.addProperty("id", id);
        item.addProperty("price", price);
        items.add(item);
    }

    private static JsonObject shop() throws ReflectiveOperationException {
        ShopScreen shop = AbstractDungeon.shopScreen;
        if (shop == null || !shop.isActive || shop.coloredCards == null || shop.colorlessCards == null) {
            return null;
        }
        JsonArray options = new JsonArray();
        for (List<AbstractCard> group : java.util.Arrays.asList(shop.coloredCards, shop.colorlessCards)) {
            for (AbstractCard c : group) {
                if (c == null || c.price < 0) continue;
                JsonObject item = option("card", c.name, true);
                item.addProperty("id", c.cardID);
                item.addProperty("upgrades", c.timesUpgraded);
                item.addProperty("price", c.price);
                options.add(item);
            }
        }
        List<StoreRelic> relics = read(ShopScreen.class, shop, "relics");
        for (StoreRelic item : relics) {
            if (item != null && !item.isPurchased && item.relic != null) {
                product(options, "relic", item.relic.name, item.relic.relicId, item.price, true);
            }
        }
        boolean canTake = false;
        for (AbstractPotion p : AbstractDungeon.player.potions) {
            if (p instanceof PotionSlot) canTake = true;
        }
        List<StorePotion> potions = read(ShopScreen.class, shop, "potions");
        for (StorePotion item : potions) {
            if (item != null && !item.isPurchased && item.potion != null) {
                product(options, "potion", item.potion.name, item.potion.ID, item.price,
                        canTake && !AbstractDungeon.player.hasRelic("Sozu"));
            }
        }
        if (shop.purgeAvailable) {
            product(options, "purge", "移除一张牌", "purge", ShopScreen.actualPurgeCost, true);
        }
        if (options.size() == 0) return null;
        options.add(option("leave", "离开", true));
        return scene("shop", options);
    }
}
