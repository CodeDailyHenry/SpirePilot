package spirepilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.cards.AbstractCard;
import com.megacrit.cardcrawl.characters.AbstractPlayer;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;
import com.megacrit.cardcrawl.events.AbstractEvent;
import com.megacrit.cardcrawl.events.GenericEventDialog;
import com.megacrit.cardcrawl.events.RoomEventDialog;
import com.megacrit.cardcrawl.events.exordium.BigFish;
import com.megacrit.cardcrawl.events.exordium.Cleric;
import com.megacrit.cardcrawl.events.exordium.GoldenIdolEvent;
import com.megacrit.cardcrawl.events.exordium.GoldenWing;
import com.megacrit.cardcrawl.events.exordium.GoopPuddle;
import com.megacrit.cardcrawl.events.exordium.LivingWall;
import com.megacrit.cardcrawl.events.exordium.ScrapOoze;
import com.megacrit.cardcrawl.events.exordium.ShiningLight;
import com.megacrit.cardcrawl.events.exordium.Sssserpent;
import com.megacrit.cardcrawl.map.MapEdge;
import com.megacrit.cardcrawl.map.MapRoomNode;
import com.megacrit.cardcrawl.neow.NeowEvent;
import com.megacrit.cardcrawl.neow.NeowReward;
import com.megacrit.cardcrawl.potions.AbstractPotion;
import com.megacrit.cardcrawl.potions.PotionSlot;
import com.megacrit.cardcrawl.rooms.AbstractRoom;
import com.megacrit.cardcrawl.rooms.CampfireUI;
import com.megacrit.cardcrawl.rooms.RestRoom;
import com.megacrit.cardcrawl.screens.CardRewardScreen;
import com.megacrit.cardcrawl.screens.select.GridCardSelectScreen;
import com.megacrit.cardcrawl.shop.ShopScreen;
import com.megacrit.cardcrawl.shop.StorePotion;
import com.megacrit.cardcrawl.shop.StoreRelic;
import com.megacrit.cardcrawl.ui.buttons.LargeDialogOptionButton;
import com.megacrit.cardcrawl.ui.buttons.SingingBowlButton;
import com.megacrit.cardcrawl.ui.buttons.SkipCardButton;
import com.megacrit.cardcrawl.ui.campfire.AbstractCampfireOption;

import java.lang.reflect.Field;
import java.util.List;
import java.util.Locale;

/** Only inspect the visible choice screen. Never call a reward generator or input handler. */
final class Choices {
    private Choices() {}

    static boolean canChooseRoute(AbstractRoom.RoomPhase phase, boolean clicked) {
        // Neow and combat rewards both open a selectable map with a Back button.
        // MapRoomNode checks the room phase for first-floor and later choices.
        return phase == AbstractRoom.RoomPhase.COMPLETE && !clicked;
    }

    static boolean applicable(AbstractRoom room) {
        if (AbstractDungeon.isScreenUp) {
            switch (AbstractDungeon.screen) {
                case MAP:
                    return AbstractDungeon.dungeonMapScreen != null
                        && canChooseRoute(room.phase, AbstractDungeon.dungeonMapScreen.clicked);
                case CARD_REWARD:
                case GRID:
                case SHOP:
                    return true;
                default:
                    return false;
            }
        }
        return room instanceof RestRoom || room.event instanceof NeowEvent
            || (room.phase == AbstractRoom.RoomPhase.EVENT && room.event != null);
    }

    static JsonObject capture(AbstractRoom room) throws ReflectiveOperationException {
        JsonObject result;
        if (AbstractDungeon.isScreenUp) {
            switch (AbstractDungeon.screen) {
                case MAP: result = map(); break;
                case CARD_REWARD: result = reward(); break;
                case SHOP: result = shop(); break;
                case GRID: result = grid(); break;
                default: return null;
            }
        } else if (room instanceof RestRoom) {
            result = campfire((RestRoom)room);
        } else {
            result = dialog(room.event);
        }
        if (result == null) return null;
        AbstractPlayer player = AbstractDungeon.player;
        JsonObject self = new JsonObject();
        self.addProperty("hp", player.currentHealth);
        self.addProperty("max_hp", player.maxHealth);
        self.addProperty("gold", player.gold);
        result.add("player", self);
        JsonArray deck = new JsonArray();
        for (AbstractCard c : player.masterDeck.group) deck.add(card(c));
        result.add("deck", deck);
        return result;
    }

    private static JsonObject card(AbstractCard c) {
        JsonObject item = new JsonObject();
        item.addProperty("id", c.cardID);
        item.addProperty("type", c.type.name());
        item.addProperty("name", c.name);
        item.addProperty("upgrades", c.timesUpgraded);
        item.addProperty("can_upgrade", c.canUpgrade());
        return item;
    }

    private static String clean(String text) {
        return text.replaceAll("#[rgbypkw]", "").replaceAll("\\s+NL\\s+", " ")
            .replaceAll("[\\[\\]]", "").replaceAll("\\s+", " ").trim();
    }

    private static JsonObject option(String kind, String label, boolean enabled) {
        JsonObject item = new JsonObject();
        item.addProperty("kind", kind);
        item.addProperty("label", clean(label));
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
    private static <T> T read(Class<?> owner, Object instance, String field)
            throws ReflectiveOperationException {
        Field f = owner.getDeclaredField(field);
        f.setAccessible(true);
        return (T)f.get(instance);
    }

    private static JsonObject dialog(AbstractEvent event) throws ReflectiveOperationException {
        if (event == null) return null;
        JsonArray options = new JsonArray();
        if (event instanceof NeowEvent) {
            List<LargeDialogOptionButton> buttons = RoomEventDialog.optionList;
            if (!RoomEventDialog.waitForInput || buttons == null || buttons.size() < 2
                    || !(boolean)read(RoomEventDialog.class, event.roomEventText, "show")) return null;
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

        if (event.imageEventText == null || !GenericEventDialog.waitForInput
                || !(boolean)read(GenericEventDialog.class, null, "show")) return null;
        List<LargeDialogOptionButton> buttons = event.imageEventText.optionList;
        if (buttons == null || buttons.size() < 2) return null;
        String[] kinds = eventKinds(event, buttons.size());
        for (int i = 0; i < buttons.size(); i++) {
            LargeDialogOptionButton b = buttons.get(i);
            if (b.pressed) return null;
            JsonObject item = option(kinds != null ? kinds[i] : "unknown", b.msg, !b.isDisabled);
            if (event.getClass() == ScrapOoze.class && kinds != null && i == 0) {
                item.addProperty("damage", (int)read(ScrapOoze.class, event, "dmg"));
                item.addProperty("chance", (int)read(ScrapOoze.class, event, "relicObtainChance"));
            }
            options.add(item);
        }
        JsonObject result = scene("event", options);
        result.addProperty("event", event.getClass().getSimpleName());
        return result;
    }

    private static String[] eventKinds(AbstractEvent event, int count) throws ReflectiveOperationException {
        Class<?> cls = event.getClass();
        if (cls == BigFish.class && count == 3) {
            return new String[]{"heal", "max_hp", "relic_curse"};
        }
        if (cls == GoldenWing.class && count == 3
                && "INTRO".equals(String.valueOf(read(GoldenWing.class, event, "screen")))) {
            return new String[]{"pray", "destroy", "leave"};
        }
        if (cls == GoldenIdolEvent.class) {
            int num = (int)read(GoldenIdolEvent.class, event, "screenNum");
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
                && (int)read(ScrapOoze.class, event, "screenNum") == 0) {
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
                && (int)read(AbstractEvent.class, event, "screenNum") == 0) {
            return new String[]{"heal", "purify", "leave"};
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
        if (rows == null || start < 0 || start >= rows.size()) return null;
        JsonArray starts = new JsonArray();
        JsonArray nodes = new JsonArray();
        for (int y = start; y < rows.size(); y++) {
            for (MapRoomNode node : rows.get(y)) {
                if (node.room == null || !node.hasEdges()) continue;
                if (y == start && (initial || current.isConnectedTo(node))) starts.add(node.x);
                JsonObject item = new JsonObject();
                item.addProperty("x", node.x);
                item.addProperty("y", node.y);
                item.addProperty("kind", roomType(node));
                JsonArray next = new JsonArray();
                for (MapEdge edge : node.getEdges()) {
                    if (y == rows.size() - 1) continue; // terminal boss edge
                    if (edge.dstY != y+1) return null;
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
        result.add("nodes", nodes);
        return result;
    }

    private static JsonObject reward() throws ReflectiveOperationException {
        CardRewardScreen screen = AbstractDungeon.cardRewardScreen;
        if (screen == null || screen.rewardGroup == null || screen.rewardGroup.isEmpty()
                || screen.rItem == null || screen.hasTakenAll || screen.discoveryCard != null) return null;
        JsonArray options = new JsonArray();
        for (AbstractCard c : screen.rewardGroup) {
            JsonObject item = option("card", c.name, true);
            item.addProperty("id", c.cardID);
            item.addProperty("upgrades", c.timesUpgraded);
            options.add(item);
        }
        SkipCardButton skip = read(CardRewardScreen.class, screen, "skipButton");
        if (skip != null && !(boolean)read(SkipCardButton.class, skip, "isHidden")) {
            options.add(option("skip", "跳过", !skip.screenDisabled));
        }
        SingingBowlButton bowl = read(CardRewardScreen.class, screen, "bowlButton");
        if (bowl != null && !bowl.isHidden()) options.add(option("bowl", "增加最大生命", true));
        return scene("card_reward", options);
    }

    private static JsonObject grid() {
        GridCardSelectScreen screen = AbstractDungeon.gridSelectScreen;
        if (screen == null || screen.targetGroup == null || screen.confirmScreenUp
                || screen.isJustForConfirming || !screen.selectedCards.isEmpty()) return null;
        String type = screen.forUpgrade ? "upgrade" : screen.forPurge ? "remove"
                     : screen.forTransform ? "transform" : null;
        if (type == null) return null;
        JsonArray items = new JsonArray();
        for (AbstractCard c : screen.targetGroup.group) {
            JsonObject item = card(c);
            item.addProperty("kind", "target");
            item.addProperty("label", c.name);
            item.addProperty("enabled", !screen.forUpgrade || c.canUpgrade());
            items.add(item);
        }
        return scene(type, items);
    }

    private static JsonObject campfire(RestRoom room) throws ReflectiveOperationException {
        CampfireUI ui = room.campfireUI;
        if (ui == null || CampfireUI.hidden || ui.somethingSelected) return null;
        List<AbstractCampfireOption> buttons = read(CampfireUI.class, ui, "buttons");
        JsonArray options = new JsonArray();
        for (AbstractCampfireOption b : buttons) {
            String kind = b.getClass().getSimpleName().replace("Option","").toLowerCase(Locale.ROOT);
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
        if (shop == null || !shop.isActive || shop.coloredCards == null || shop.colorlessCards == null)
            return null;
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
        for (StoreRelic item : relics)
            if (item.relic != null) product(options, "relic", item.relic.name,
                    item.relic.relicId, item.price, true);
        boolean canTake = false;
        for (AbstractPotion p : AbstractDungeon.player.potions)
            if (p instanceof PotionSlot) canTake = true;
        List<StorePotion> potions = read(ShopScreen.class, shop, "potions");
        for (StorePotion item : potions)
            if (item.potion != null) product(options, "potion", item.potion.name,
                    item.potion.ID, item.price, canTake && !AbstractDungeon.player.hasRelic("Sozu"));
        if (shop.purgeAvailable) product(options, "purge", "移除一张牌", "purge",
                                         ShopScreen.actualPurgeCost, true);
        if (options.size() == 0) return null;
        options.add(option("leave", "离开", true));
        return scene("shop", options);
    }
}
