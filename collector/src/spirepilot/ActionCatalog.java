package spirepilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.cards.AbstractCard;
import com.megacrit.cardcrawl.characters.AbstractPlayer;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;
import com.megacrit.cardcrawl.events.AbstractImageEvent;
import com.megacrit.cardcrawl.events.RoomEventDialog;
import com.megacrit.cardcrawl.map.MapRoomNode;
import com.megacrit.cardcrawl.monsters.AbstractMonster;
import com.megacrit.cardcrawl.neow.NeowEvent;
import com.megacrit.cardcrawl.potions.AbstractPotion;
import com.megacrit.cardcrawl.potions.PotionSlot;
import com.megacrit.cardcrawl.relics.AbstractRelic;
import com.megacrit.cardcrawl.rewards.RewardItem;
import com.megacrit.cardcrawl.rewards.chests.AbstractChest;
import com.megacrit.cardcrawl.rooms.AbstractRoom;
import com.megacrit.cardcrawl.rooms.CampfireUI;
import com.megacrit.cardcrawl.rooms.RestRoom;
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
import com.megacrit.cardcrawl.ui.campfire.AbstractCampfireOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Immutable legal-action catalog built strictly on the game main thread.
 * Separates search slots (1-based) from live Java object identity (card UUID/ref,
 * monster object ref & raw battle array index, potion slot & ref, and non-combat UI objects).
 */
final class ActionCatalog {
    static final class Binding {
        final String actionId;
        final String kind;
        final String subKind;
        final int slot;
        final int target;
        final int optionIndex;
        final int column;
        final String label;
        final AbstractCard card;
        final String cardUuid;
        final String cardId;
        final int expectedCost;
        final AbstractMonster monster;
        final int rawMonsterIndex;
        final AbstractPotion potion;
        final int potionSlot;
        // Live non-combat object references (never serialized).
        final RewardItem rewardItem;
        final StoreRelic storeRelic;
        final StorePotion storePotion;
        final AbstractRelic bossRelic;
        final AbstractCampfireOption campfireOption;
        final LargeDialogOptionButton dialogButton;
        final MapRoomNode mapNode;
        final AbstractChest chest;

        Binding(String actionId, String kind, int slot, int target, int optionIndex, int column,
                String label, AbstractCard card, String cardUuid, String cardId, int expectedCost,
                AbstractMonster monster, int rawMonsterIndex, AbstractPotion potion, int potionSlot) {
            this(actionId, kind, "", slot, target, optionIndex, column, label,
                    card, cardUuid, cardId, expectedCost, monster, rawMonsterIndex, potion, potionSlot,
                    null, null, null, null, null, null, null, null);
        }

        Binding(String actionId, String kind, String subKind, int slot, int target, int optionIndex, int column,
                String label, AbstractCard card, String cardUuid, String cardId, int expectedCost,
                AbstractMonster monster, int rawMonsterIndex, AbstractPotion potion, int potionSlot,
                RewardItem rewardItem, StoreRelic storeRelic, StorePotion storePotion,
                AbstractRelic bossRelic, AbstractCampfireOption campfireOption,
                LargeDialogOptionButton dialogButton, MapRoomNode mapNode, AbstractChest chest) {
            this.actionId = actionId;
            this.kind = kind;
            this.subKind = subKind == null ? "" : subKind;
            this.slot = slot;
            this.target = target;
            this.optionIndex = optionIndex;
            this.column = column;
            this.label = label == null ? "" : label;
            this.card = card;
            this.cardUuid = cardUuid == null ? "" : cardUuid;
            this.cardId = cardId == null ? "" : cardId;
            this.expectedCost = expectedCost;
            this.monster = monster;
            this.rawMonsterIndex = rawMonsterIndex;
            this.potion = potion;
            this.potionSlot = potionSlot;
            this.rewardItem = rewardItem;
            this.storeRelic = storeRelic;
            this.storePotion = storePotion;
            this.bossRelic = bossRelic;
            this.campfireOption = campfireOption;
            this.dialogButton = dialogButton;
            this.mapNode = mapNode;
            this.chest = chest;
        }

        boolean isStillValid() {
            if ("END_TURN".equals(kind)) {
                return AbstractDungeon.overlayMenu != null
                        && AbstractDungeon.overlayMenu.endTurnButton != null
                        && AbstractDungeon.overlayMenu.endTurnButton.enabled;
            }
            if ("PLAY_CARD".equals(kind)) {
                AbstractPlayer player = AbstractDungeon.player;
                if (player == null || card == null || player.hand == null) return false;
                boolean found = false;
                for (AbstractCard c : player.hand.group) {
                    if (c == card && cardUuid.equals(c.uuid.toString())) {
                        found = true;
                        break;
                    }
                }
                if (!found) return false;
                int actualCost = (card.cost == -1 || card.cost == -2)
                        ? card.cost
                        : (card.freeToPlayOnce ? 0 : card.costForTurn);
                if (actualCost != expectedCost) return false;
                if (monster != null) {
                    if (AbstractDungeon.getMonsters() == null
                            || !AbstractDungeon.getMonsters().monsters.contains(monster)
                            || monster.isDeadOrEscaped() || monster.isDying) {
                        return false;
                    }
                }
                return card.canUse(player, monster);
            }
            if ("USE_POTION".equals(kind)) {
                AbstractPlayer player = AbstractDungeon.player;
                if (player == null || potion == null || potionSlot < 0
                        || potionSlot >= player.potions.size()) {
                    return false;
                }
                if (player.potions.get(potionSlot) != potion || !potion.canUse()) return false;
                if (monster != null) {
                    if (AbstractDungeon.getMonsters() == null
                            || !AbstractDungeon.getMonsters().monsters.contains(monster)
                            || monster.isDeadOrEscaped() || monster.isDying) {
                        return false;
                    }
                }
                return true;
            }
            if ("CHOOSE_ROUTE".equals(kind)) {
                AbstractRoom room = AbstractDungeon.getCurrRoom();
                return mapNode != null && room != null && AbstractDungeon.dungeonMapScreen != null
                        && AbstractDungeon.screen == AbstractDungeon.CurrentScreen.MAP
                        && Choices.canChooseRoute(room.phase, AbstractDungeon.dungeonMapScreen.clicked);
            }
            if ("CHOOSE_OPTION".equals(kind)) {
                if ("reward_item".equals(subKind)) {
                    return rewardItem != null && !rewardItem.isDone && !rewardItem.ignoreReward
                            && AbstractDungeon.screen == AbstractDungeon.CurrentScreen.COMBAT_REWARD;
                }
                if ("dialog".equals(subKind)) {
                    return dialogButton != null && !dialogButton.pressed && !dialogButton.isDisabled;
                }
                if ("campfire".equals(subKind)) {
                    return campfireOption != null && campfireOption.usable;
                }
                if ("chest_open".equals(subKind)) {
                    return chest != null && !chest.isOpen;
                }
                if ("proceed".equals(subKind)) {
                    return Choices.isProceedVisible();
                }
                return true;
            }
            return false;
        }
    }

    private final String decisionId;
    private final String scene;
    private final Map<String, Binding> bindings;
    private final JsonArray wire;

    ActionCatalog(String decisionId, String scene, Map<String, Binding> bindings, JsonArray wire) {
        this.decisionId = decisionId;
        this.scene = scene;
        this.bindings = Collections.unmodifiableMap(bindings);
        this.wire = wire;
    }

    String decisionId() {
        return decisionId;
    }

    String scene() {
        return scene;
    }

    Binding get(String actionId) {
        return actionId == null ? null : bindings.get(actionId);
    }

    JsonArray toWire() {
        return wire;
    }

    int size() {
        return bindings.size();
    }

    static ActionCatalog buildCombat(String decisionId) {
        AbstractPlayer player = AbstractDungeon.player;
        Map<String, Binding> map = new LinkedHashMap<>();
        JsonArray wire = new JsonArray();
        int nextId = 1;

        List<AbstractMonster> alive = new ArrayList<>();
        List<Integer> rawIndices = new ArrayList<>();
        List<AbstractMonster> rawMonsters = AbstractDungeon.getMonsters().monsters;
        for (int idx = 0; idx < rawMonsters.size(); idx++) {
            AbstractMonster m = rawMonsters.get(idx);
            if (m == null || m.isDeadOrEscaped() || m.isDying) continue;
            alive.add(m);
            rawIndices.add(idx);
        }

        for (int i = 0; i < player.hand.group.size(); i++) {
            AbstractCard card = player.hand.group.get(i);
            if (card == null || card.cardID == null || card.cardID.isEmpty()) continue;
            int slot = i + 1;
            int cost = (card.cost == -1 || card.cost == -2)
                    ? card.cost
                    : (card.freeToPlayOnce ? 0 : card.costForTurn);
            String uuid = card.uuid.toString();
            boolean targeted = card.target == AbstractCard.CardTarget.ENEMY
                    || card.target == AbstractCard.CardTarget.SELF_AND_ENEMY;
            if (targeted) {
                for (int j = 0; j < alive.size(); j++) {
                    AbstractMonster m = alive.get(j);
                    if (!card.canUse(player, m)) continue;
                    String aid = "a" + (nextId++);
                    int rawIdx = rawIndices.get(j);
                    Binding b = new Binding(aid, "PLAY_CARD", slot, j + 1, -1, -1, card.name,
                            card, uuid, card.cardID, cost, m, rawIdx, null, -1);
                    map.put(aid, b);
                    wire.add(wireCombat(aid, "PLAY_CARD", slot, j + 1, card.name, uuid,
                            "m:" + rawIdx + ":" + System.identityHashCode(m)));
                }
            } else if (card.canUse(player, null)) {
                String aid = "a" + (nextId++);
                Binding b = new Binding(aid, "PLAY_CARD", slot, 0, -1, -1, card.name,
                        card, uuid, card.cardID, cost, null, -1, null, -1);
                map.put(aid, b);
                wire.add(wireCombat(aid, "PLAY_CARD", slot, 0, card.name, uuid, ""));
            }
        }

        for (int i = 0; i < player.potions.size(); i++) {
            AbstractPotion p = player.potions.get(i);
            if (p == null || p instanceof PotionSlot || !p.canUse()) continue;
            String pref = "p:" + i + ":" + System.identityHashCode(p);
            if (p.targetRequired) {
                for (int j = 0; j < alive.size(); j++) {
                    AbstractMonster m = alive.get(j);
                    String aid = "a" + (nextId++);
                    int rawIdx = rawIndices.get(j);
                    Binding b = new Binding(aid, "USE_POTION", i + 1, j + 1, -1, -1, p.name,
                            null, "", "", 0, m, rawIdx, p, i);
                    map.put(aid, b);
                    wire.add(wireCombat(aid, "USE_POTION", i + 1, j + 1, p.name, pref,
                            "m:" + rawIdx + ":" + System.identityHashCode(m)));
                }
            } else {
                String aid = "a" + (nextId++);
                Binding b = new Binding(aid, "USE_POTION", i + 1, 0, -1, -1, p.name,
                        null, "", "", 0, null, -1, p, i);
                map.put(aid, b);
                wire.add(wireCombat(aid, "USE_POTION", i + 1, 0, p.name, pref, ""));
            }
        }

        String endId = "end-turn";
        Binding end = new Binding(endId, "END_TURN", 0, 0, -1, -1, "结束回合",
                null, "", "", 0, null, -1, null, -1);
        map.put(endId, end);
        JsonObject endWire = new JsonObject();
        endWire.addProperty("action_id", endId);
        endWire.addProperty("kind", "END_TURN");
        endWire.addProperty("label", "结束回合");
        wire.add(endWire);
        return new ActionCatalog(decisionId, "combat", map, wire);
    }

    static ActionCatalog buildChoice(String decisionId, JsonObject state, AbstractRoom room) {
        String scene = state.has("scene") ? state.get("scene").getAsString() : "choice";
        Map<String, Binding> map = new LinkedHashMap<>();
        JsonArray wire = new JsonArray();
        int nextId = 1;

        if ("map".equals(scene) && state.has("starts")) {
            List<? extends List<MapRoomNode>> rows = AbstractDungeon.map;
            MapRoomNode current = AbstractDungeon.currMapNode;
            boolean initial = !AbstractDungeon.firstRoomChosen;
            int startY = initial ? 0 : (current != null ? current.y + 1 : 0);
            for (JsonElement el : state.getAsJsonArray("starts")) {
                int col = el.getAsInt();
                MapRoomNode targetNode = null;
                if (rows != null && startY >= 0 && startY < rows.size()) {
                    for (MapRoomNode n : rows.get(startY)) {
                        if (n != null && n.x == col && n.room != null && n.hasEdges()) {
                            targetNode = n;
                            break;
                        }
                    }
                }
                String aid = "r" + (nextId++);
                Binding b = new Binding(aid, "CHOOSE_ROUTE", "map", 0, 0, -1, col,
                        "列 " + (col + 1), null, "", "", 0, null, -1, null, -1,
                        null, null, null, null, null, null, targetNode, null);
                map.put(aid, b);
                JsonObject obj = new JsonObject();
                obj.addProperty("action_id", aid);
                obj.addProperty("kind", "CHOOSE_ROUTE");
                obj.addProperty("column", col);
                obj.addProperty("label", b.label);
                wire.add(obj);
            }
            return new ActionCatalog(decisionId, scene, map, wire);
        }

        if (!state.has("options")) return new ActionCatalog(decisionId, scene, map, wire);
        JsonArray options = state.getAsJsonArray("options");
        List<Binding> liveTargets = resolveLiveChoiceBindings(scene, options, room);
        for (int i = 0; i < options.size(); i++) {
            JsonObject opt = options.get(i).getAsJsonObject();
            boolean enabled = !opt.has("enabled") || opt.get("enabled").getAsBoolean();
            if (!enabled) continue;
            String label = opt.has("label") ? opt.get("label").getAsString() : ("选项 " + (i + 1));
            String aid = "o" + (nextId++);
            Binding proto = i < liveTargets.size() ? liveTargets.get(i) : null;
            Binding b = proto != null
                    ? new Binding(aid, "CHOOSE_OPTION", proto.subKind, 0, 0, i, -1, label,
                            proto.card, proto.cardUuid, proto.cardId, 0, null, -1, null, -1,
                            proto.rewardItem, proto.storeRelic, proto.storePotion,
                            proto.bossRelic, proto.campfireOption, proto.dialogButton,
                            proto.mapNode, proto.chest)
                    : new Binding(aid, "CHOOSE_OPTION", opt.has("kind") ? opt.get("kind").getAsString() : "",
                            0, 0, i, -1, label, null, "", "", 0, null, -1, null, -1,
                            null, null, null, null, null, null, null, null);
            map.put(aid, b);
            JsonObject obj = new JsonObject();
            obj.addProperty("action_id", aid);
            obj.addProperty("kind", "CHOOSE_OPTION");
            obj.addProperty("option_index", i);
            obj.addProperty("label", label);
            wire.add(obj);
        }
        return new ActionCatalog(decisionId, scene, map, wire);
    }

    private static List<Binding> resolveLiveChoiceBindings(String scene, JsonArray options, AbstractRoom room) {
        List<Binding> list = new ArrayList<>();
        try {
            if ("combat_reward".equals(scene) && AbstractDungeon.combatRewardScreen != null) {
                CombatRewardScreen scr = AbstractDungeon.combatRewardScreen;
                for (RewardItem item : scr.rewards) {
                    if (item == null || item.isDone || item.ignoreReward) continue;
                    if (item.type == RewardItem.RewardType.CARD && Choices.isCardRewardHandled(item)) continue;
                    list.add(choiceProto("reward_item", null, item, null, null, null, null, null, null));
                }
                if (Choices.isProceedVisible()) {
                    list.add(choiceProto("proceed", null, null, null, null, null, null, null, null));
                }
            } else if ("card_reward".equals(scene) && AbstractDungeon.cardRewardScreen != null) {
                CardRewardScreen scr = AbstractDungeon.cardRewardScreen;
                for (AbstractCard c : scr.rewardGroup) {
                    list.add(choiceProto("card_reward", c, null, null, null, null, null, null, null));
                }
                for (int i = list.size(); i < options.size(); i++) {
                    String k = options.get(i).getAsJsonObject().get("kind").getAsString();
                    list.add(choiceProto(k, null, null, null, null, null, null, null, null));
                }
            } else if ("boss_relic".equals(scene) && AbstractDungeon.bossRelicScreen != null) {
                BossRelicSelectScreen scr = AbstractDungeon.bossRelicScreen;
                for (AbstractRelic r : scr.relics) {
                    if (r != null) {
                        list.add(choiceProto("boss_relic", null, null, null, null, r, null, null, null));
                    }
                }
                list.add(choiceProto("boss_skip", null, null, null, null, null, null, null, null));
            } else if ("chest".equals(scene)) {
                AbstractChest chest = (room instanceof TreasureRoom)
                        ? ((TreasureRoom) room).chest
                        : (room instanceof TreasureRoomBoss ? ((TreasureRoomBoss) room).chest : null);
                if (chest != null && !chest.isOpen) {
                    list.add(choiceProto("chest_open", null, null, null, null, null, null, null, chest));
                } else {
                    list.add(choiceProto("proceed", null, null, null, null, null, null, null, null));
                }
            } else if ("proceed".equals(scene)) {
                for (int i = 0; i < options.size(); i++) {
                    String k = options.get(i).getAsJsonObject().get("kind").getAsString();
                    list.add(choiceProto(k, null, null, null, null, null, null, null, null));
                }
            } else if ("campfire".equals(scene) && room instanceof RestRoom && ((RestRoom) room).campfireUI != null) {
                List<AbstractCampfireOption> btns = Choices.read(CampfireUI.class, ((RestRoom) room).campfireUI, "buttons");
                for (AbstractCampfireOption opt : btns) {
                    list.add(choiceProto("campfire", null, null, null, null, null, opt, null, null));
                }
            } else if (("neow".equals(scene) || "event".equals(scene)) && room != null && room.event != null) {
                List<LargeDialogOptionButton> btns = (!(room.event instanceof AbstractImageEvent))
                        ? RoomEventDialog.optionList : room.event.imageEventText.optionList;
                if (btns != null) {
                    for (LargeDialogOptionButton b : btns) {
                        list.add(choiceProto("dialog", null, null, null, null, null, null, b, null));
                    }
                }
            } else if ("shop".equals(scene) && AbstractDungeon.shopScreen != null) {
                ShopScreen shop = AbstractDungeon.shopScreen;
                for (List<AbstractCard> grp : java.util.Arrays.asList(shop.coloredCards, shop.colorlessCards)) {
                    for (AbstractCard c : grp) {
                        if (c != null && c.price >= 0) {
                            list.add(choiceProto("shop_card", c, null, null, null, null, null, null, null));
                        }
                    }
                }
                List<StoreRelic> relics = Choices.read(ShopScreen.class, shop, "relics");
                for (StoreRelic sr : relics) {
                    if (sr != null && !sr.isPurchased && sr.relic != null && sr.price >= 0) {
                        list.add(choiceProto("shop_relic", null, null, sr, null, null, null, null, null));
                    }
                }
                List<StorePotion> potions = Choices.read(ShopScreen.class, shop, "potions");
                for (StorePotion sp : potions) {
                    if (sp != null && !sp.isPurchased && sp.potion != null && sp.price >= 0) {
                        list.add(choiceProto("shop_potion", null, null, null, sp, null, null, null, null));
                    }
                }
                if (shop.purgeAvailable) {
                    list.add(choiceProto("shop_purge", null, null, null, null, null, null, null, null));
                }
                list.add(choiceProto("shop_leave", null, null, null, null, null, null, null, null));
            } else if (("upgrade".equals(scene) || "remove".equals(scene) || "transform".equals(scene))
                    && AbstractDungeon.gridSelectScreen != null
                    && AbstractDungeon.gridSelectScreen.targetGroup != null) {
                GridCardSelectScreen scr = AbstractDungeon.gridSelectScreen;
                for (AbstractCard c : scr.targetGroup.group) {
                    if (c == null || c.cardID == null || c.cardID.isEmpty()) continue;
                    if (scr.selectedCards.contains(c)) continue;
                    list.add(choiceProto("grid_card", c, null, null, null, null, null, null, null));
                }
            }
        } catch (ReflectiveOperationException | RuntimeException ignored) {
            // Return whatever live bindings were resolved cleanly.
        }
        return list;
    }

    private static Binding choiceProto(String subKind, AbstractCard c, RewardItem ri,
                                       StoreRelic sr, StorePotion sp, AbstractRelic br,
                                       AbstractCampfireOption cf, LargeDialogOptionButton dlg,
                                       AbstractChest ch) {
        return new Binding("", "CHOOSE_OPTION", subKind, 0, 0, -1, -1, "",
                c, c != null ? c.uuid.toString() : "", c != null ? c.cardID : "", 0,
                null, -1, null, -1, ri, sr, sp, br, cf, dlg, null, ch);
    }

    /**
     * Pure headless catalog builder for automated Probe verification of duplicate
     * card UUIDs, dead-enemy raw-index offsets, and hand reorder identity.
     */
    static ActionCatalog buildFromSnapshotForTest(String decisionId, JsonObject state, int[] rawEnemyIndices) {
        Map<String, Binding> map = new LinkedHashMap<>();
        JsonArray wire = new JsonArray();
        int nextId = 1;
        JsonArray enemies = state.getAsJsonArray("enemies");
        JsonArray hand = state.getAsJsonArray("hand");
        for (int i = 0; i < hand.size(); i++) {
            JsonObject card = hand.get(i).getAsJsonObject();
            String id = card.get("id").getAsString();
            String uuid = card.has("uuid") ? card.get("uuid").getAsString() : ("u-" + i);
            String name = card.has("name") ? card.get("name").getAsString() : id;
            int cost = card.get("cost").getAsInt();
            boolean targeted = !"Defend_R".equals(id) && !"Flex".equals(id) && !"Inflame".equals(id);
            if (targeted) {
                for (int j = 0; j < enemies.size(); j++) {
                    String aid = "a" + (nextId++);
                    int rawIdx = rawEnemyIndices != null && j < rawEnemyIndices.length ? rawEnemyIndices[j] : j;
                    Binding b = new Binding(aid, "PLAY_CARD", i + 1, j + 1, -1, -1, name,
                            null, uuid, id, cost, null, rawIdx, null, -1);
                    map.put(aid, b);
                    wire.add(wireCombat(aid, "PLAY_CARD", i + 1, j + 1, name, uuid, "m:" + rawIdx));
                }
            } else {
                String aid = "a" + (nextId++);
                Binding b = new Binding(aid, "PLAY_CARD", i + 1, 0, -1, -1, name,
                        null, uuid, id, cost, null, -1, null, -1);
                map.put(aid, b);
                wire.add(wireCombat(aid, "PLAY_CARD", i + 1, 0, name, uuid, ""));
            }
        }
        Binding end = new Binding("end-turn", "END_TURN", 0, 0, -1, -1, "结束回合",
                null, "", "", 0, null, -1, null, -1);
        map.put("end-turn", end);
        JsonObject endWire = new JsonObject();
        endWire.addProperty("action_id", "end-turn");
        endWire.addProperty("kind", "END_TURN");
        endWire.addProperty("label", "结束回合");
        wire.add(endWire);
        return new ActionCatalog(decisionId, "combat", map, wire);
    }

    private static JsonObject wireCombat(String aid, String kind, int slot, int target,
                                         String label, String sourceRef, String targetRef) {
        JsonObject obj = new JsonObject();
        obj.addProperty("action_id", aid);
        obj.addProperty("kind", kind);
        obj.addProperty("slot", slot);
        if (target > 0) obj.addProperty("target", target);
        obj.addProperty("label", label);
        if (sourceRef != null && !sourceRef.isEmpty()) obj.addProperty("source_ref", sourceRef);
        if (targetRef != null && !targetRef.isEmpty()) obj.addProperty("target_ref", targetRef);
        return obj;
    }
}
