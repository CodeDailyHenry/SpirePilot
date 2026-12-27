package spirepilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.cards.AbstractCard;
import com.megacrit.cardcrawl.characters.AbstractPlayer;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;
import com.megacrit.cardcrawl.monsters.AbstractMonster;
import com.megacrit.cardcrawl.potions.AbstractPotion;
import com.megacrit.cardcrawl.potions.PotionSlot;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Immutable legal-action catalog built strictly on the game main thread.
 * Separates search slots (1-based) from live Java object identity (card UUID/ref,
 * monster object ref & raw battle array index, potion slot & ref).
 */
final class ActionCatalog {
    static final class Binding {
        final String actionId;
        final String kind;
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

        Binding(String actionId, String kind, int slot, int target, int optionIndex, int column,
                String label, AbstractCard card, String cardUuid, String cardId, int expectedCost,
                AbstractMonster monster, int rawMonsterIndex, AbstractPotion potion, int potionSlot) {
            this.actionId = actionId;
            this.kind = kind;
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
                int actualCost = card.freeToPlayOnce ? 0 : card.costForTurn;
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
            return "CHOOSE_OPTION".equals(kind) || "CHOOSE_ROUTE".equals(kind);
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
            int slot = i + 1;
            int cost = card.freeToPlayOnce ? 0 : card.costForTurn;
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

    static ActionCatalog buildChoice(String decisionId, JsonObject state) {
        String scene = state.has("scene") ? state.get("scene").getAsString() : "choice";
        Map<String, Binding> map = new LinkedHashMap<>();
        JsonArray wire = new JsonArray();
        int nextId = 1;
        if ("map".equals(scene) && state.has("starts")) {
            for (JsonElement el : state.getAsJsonArray("starts")) {
                int col = el.getAsInt();
                String aid = "r" + (nextId++);
                Binding b = new Binding(aid, "CHOOSE_ROUTE", 0, 0, -1, col, "列 " + (col + 1),
                        null, "", "", 0, null, -1, null, -1);
                map.put(aid, b);
                JsonObject obj = new JsonObject();
                obj.addProperty("action_id", aid);
                obj.addProperty("kind", "CHOOSE_ROUTE");
                obj.addProperty("column", col);
                obj.addProperty("label", b.label);
                wire.add(obj);
            }
        } else if (state.has("options")) {
            JsonArray options = state.getAsJsonArray("options");
            for (int i = 0; i < options.size(); i++) {
                JsonObject opt = options.get(i).getAsJsonObject();
                boolean enabled = !opt.has("enabled") || opt.get("enabled").getAsBoolean();
                if (!enabled) continue;
                String label = opt.has("label") ? opt.get("label").getAsString() : ("选项 " + (i + 1));
                String aid = "o" + (nextId++);
                Binding b = new Binding(aid, "CHOOSE_OPTION", 0, 0, i, -1, label,
                        null, "", "", 0, null, -1, null, -1);
                map.put(aid, b);
                JsonObject obj = new JsonObject();
                obj.addProperty("action_id", aid);
                obj.addProperty("kind", "CHOOSE_OPTION");
                obj.addProperty("option_index", i);
                obj.addProperty("label", label);
                wire.add(obj);
            }
        }
        return new ActionCatalog(decisionId, scene, map, wire);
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
