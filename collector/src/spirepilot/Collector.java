package spirepilot;

import basemod.BaseMod;
import basemod.interfaces.PostUpdateSubscriber;
import com.evacipated.cardcrawl.modthespire.lib.SpireInitializer;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.actions.GameActionManager;
import com.megacrit.cardcrawl.cards.AbstractCard;
import com.megacrit.cardcrawl.characters.AbstractPlayer;
import com.megacrit.cardcrawl.core.AbstractCreature;
import com.megacrit.cardcrawl.core.CardCrawlGame;
import com.megacrit.cardcrawl.core.Settings;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;
import com.megacrit.cardcrawl.monsters.AbstractMonster;
import com.megacrit.cardcrawl.powers.AbstractPower;
import com.megacrit.cardcrawl.relics.AbstractRelic;
import com.megacrit.cardcrawl.rooms.AbstractRoom;
import com.megacrit.cardcrawl.ui.panels.EnergyPanel;
import java.lang.reflect.Field;
import java.util.UUID;

@SpireInitializer
public final class Collector implements PostUpdateSubscriber {
    private final Publisher publisher = new Publisher();
    private JsonObject observed;
    private long lastSample;
    private int playerIdentity;
    private String run;
    private Field multi, count;
    private boolean loggedError;

    public static void initialize() {
        BaseMod.subscribe(new Collector());
    }

    @Override
    public void receivePostUpdate() {
        long now = System.currentTimeMillis();
        try {
            String phase = phase();
            if (!phase.equals("ready")) {
                observed = null;
                publisher.publish(phase, null, now);
                return;
            }
            if (now >= lastSample && now - lastSample < 45) return;
            lastSample = now;
            JsonObject state = snapshot();
            // A changed hand, target or energy cancels advice before confirmation.
            if (!state.equals(observed)) {
                publisher.publish("busy", null, now);
                observed = state;
            } else {
                publisher.publish("ready", state, now);
            }
        } catch (ReflectiveOperationException | RuntimeException | LinkageError failure) {
            observed = null;
            publisher.publish("error", null, now);
            if (!loggedError) {
                System.err.println("[SpirePilot] Capture paused: " + failure);
                loggedError = true;
            }
        }
    }

    private String phase() {
        if (!CardCrawlGame.isInARun() || AbstractDungeon.currMapNode == null
                || AbstractDungeon.player == null) return "idle";
        AbstractRoom room = AbstractDungeon.getCurrRoom();
        if (room == null || room.phase != AbstractRoom.RoomPhase.COMBAT
                || room.isBattleOver) return "idle";
        if (AbstractDungeon.isScreenUp) return "screen";
        if (AbstractDungeon.isFadingIn || AbstractDungeon.isFadingOut) return "busy";
        if (Settings.isDailyRun || Settings.isTrial || Settings.isEndless) return "mode";
        AbstractPlayer player = AbstractDungeon.player;
        GameActionManager manager = AbstractDungeon.actionManager;
        if (manager == null || room.monsters == null || player.isDead || player.isDying
                || player.isEndingTurn || player.endTurnQueued || player.isDraggingCard
                || player.cardInUse != null || !player.limbo.group.isEmpty()
                || AbstractDungeon.overlayMenu == null || !AbstractDungeon.overlayMenu.endTurnButton.enabled
                || manager.phase != GameActionManager.Phase.WAITING_ON_USER
                || manager.turnHasEnded || manager.currentAction != null || manager.hasControl
                || !manager.actions.isEmpty() || !manager.preTurnActions.isEmpty()
                || !manager.cardQueue.isEmpty() || !manager.monsterQueue.isEmpty()
                || AbstractDungeon.turnPhaseEffectActive || GameActionManager.turn < 1) return "busy";
        if (player.hasRelic("Runic Dome")) return "hidden";
        return "ready";
    }

    private JsonObject creature(AbstractCreature actor) {
        JsonObject obj = new JsonObject();
        obj.addProperty("hp", actor.currentHealth);
        obj.addProperty("max_hp", actor.maxHealth);
        obj.addProperty("block", actor.currentBlock);
        JsonObject powers = new JsonObject();
        for (AbstractPower power : actor.powers) powers.addProperty(power.ID, power.amount);
        obj.add("powers", powers);
        return obj;
    }

    private int hits(AbstractMonster monster) throws ReflectiveOperationException {
        // The public API exposes damage per strike, but not the displayed multiplier.
        if (multi == null || count == null) {
            Field flag = AbstractMonster.class.getDeclaredField("isMultiDmg");
            Field times = AbstractMonster.class.getDeclaredField("intentMultiAmt");
            flag.setAccessible(true);
            times.setAccessible(true);
            multi = flag;
            count = times;
        }
        return multi.getBoolean(monster) ? count.getInt(monster) : 1;
    }

    private JsonObject snapshot() throws ReflectiveOperationException {
        AbstractPlayer player = AbstractDungeon.player;
        if (run == null || playerIdentity != System.identityHashCode(player)) {
            run = UUID.randomUUID().toString();
            playerIdentity = System.identityHashCode(player);
        }
        JsonObject obj = new JsonObject();
        obj.addProperty("run", run);
        obj.addProperty("character", player.chosenClass.name());
        obj.addProperty("act", AbstractDungeon.actNum);
        obj.addProperty("floor", AbstractDungeon.floorNum);
        obj.addProperty("ascension", AbstractDungeon.ascensionLevel);
        obj.addProperty("turn", GameActionManager.turn);
        JsonObject self = creature(player);
        self.addProperty("energy", EnergyPanel.totalCount);
        obj.add("player", self);

        JsonArray hand = new JsonArray();
        for (AbstractCard card : player.hand.group) {
            JsonObject item = new JsonObject();
            item.addProperty("id", card.cardID);
            item.addProperty("uuid", card.uuid.toString());
            item.addProperty("name", card.name);
            item.addProperty("cost", card.freeToPlayOnce ? 0 : card.costForTurn);
            item.addProperty("upgrades", card.timesUpgraded);
            item.addProperty("base_damage", card.baseDamage);
            item.addProperty("base_block", card.baseBlock);
            hand.add(item);
        }
        obj.add("hand", hand);
        JsonArray relics = new JsonArray();
        for (AbstractRelic relic : player.relics) {
            JsonObject item = new JsonObject();
            item.addProperty("id", relic.relicId);
            item.addProperty("counter", relic.counter);
            relics.add(item);
        }
        obj.add("relics", relics);

        JsonArray enemies = new JsonArray();
        for (AbstractMonster monster : AbstractDungeon.getMonsters().monsters) {
            if (monster.isDeadOrEscaped() || monster.isDying) continue;
            JsonObject enemy = creature(monster);
            enemy.addProperty("id", monster.id);
            enemy.addProperty("name", monster.name);
            String intent = monster.intent.name();
            boolean attack = intent.startsWith("ATTACK");
            enemy.addProperty("intent", intent);
            enemy.addProperty("damage", attack ? monster.getIntentDmg() : 0);
            enemy.addProperty("hits", attack ? hits(monster) : 0);
            enemies.add(enemy);
        }
        obj.add("enemies", enemies);
        return obj;
    }
}
