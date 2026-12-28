package spirepilot;

import basemod.BaseMod;
import basemod.interfaces.PostUpdateSubscriber;
import com.badlogic.gdx.Gdx;
import com.badlogic.gdx.Input;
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
import com.megacrit.cardcrawl.orbs.AbstractOrb;
import com.megacrit.cardcrawl.orbs.EmptyOrbSlot;
import com.megacrit.cardcrawl.potions.AbstractPotion;
import com.megacrit.cardcrawl.potions.PotionSlot;
import com.megacrit.cardcrawl.powers.AbstractPower;
import com.megacrit.cardcrawl.powers.CombustPower;
import com.megacrit.cardcrawl.powers.PanachePower;
import com.megacrit.cardcrawl.powers.TheBombPower;
import com.megacrit.cardcrawl.relics.AbstractRelic;
import com.megacrit.cardcrawl.rooms.AbstractRoom;
import com.megacrit.cardcrawl.ui.panels.EnergyPanel;
import java.lang.reflect.Field;
import java.util.UUID;

@SpireInitializer
public final class Collector implements PostUpdateSubscriber {
    private final Publisher publisher = new Publisher();
    private final BridgeClient bridge = new BridgeClient();
    private final HudRenderer hud = new HudRenderer();
    private final ActionExecutor executor = new ActionExecutor();
    private final AutoDriver autoDriver = new AutoDriver();
    private JsonObject observed;
    private long lastSample;
    private int playerIdentity;
    private String run;
    private int bridgeVersion;
    private String lastBridgePhase = "";
    private JsonObject lastBridgeState;
    private ActionCatalog currentCatalog;
    private int lastBridgeEpoch;
    private int lastBridgeStrategyRev = -1;
    private Field multi, count, combustCost, panacheDamage, bombDamage;
    private boolean loggedError;

    public static void initialize() {
        DebugLog.log("INIT SpirePilot Mod v0.7.0");
        Collector collector = new Collector();
        BaseMod.subscribe(collector);
        BaseMod.subscribe(collector.hud);
    }

    @Override
    public void receivePostUpdate() {
        long now = System.currentTimeMillis();
        if (Gdx.input != null) {
            if (Gdx.input.isKeyJustPressed(Input.Keys.F6)) {
                cycleStrategy();
            }
            if (Gdx.input.isKeyJustPressed(Input.Keys.F8)) {
                hud.toggleVisible();
                DebugLog.log("HOTKEY F8 hudVisible=" + hud.isVisible());
            }
            if (Gdx.input.isKeyJustPressed(Input.Keys.F7)) {
                executor.toggleDryRun();
                if (executor.isDryRun() && autoDriver.isEnabled()) {
                    autoDriver.stop("已切入 F7 演练模式，自动运行已暂停", "dry_run_active");
                }
                hud.setNotice(executor.lastNotice());
                updateModeLabel();
            }
            if (Gdx.input.isKeyJustPressed(Input.Keys.F10)) {
                boolean inCombat = isCombatActive();
                DebugLog.log("HOTKEY F10 inCombat=" + inCombat + " dryRun=" + executor.isDryRun());
                autoDriver.toggle(now, inCombat, executor.isDryRun());
                hud.setNotice(autoDriver.isEnabled() ? "F10 单场战斗自动运行中" : autoDriver.stopReason());
                updateModeLabel();
            }
            if (Gdx.input.isKeyJustPressed(Input.Keys.F11)) {
                DebugLog.log("HOTKEY F11 act=" + AbstractDungeon.actNum + " dryRun=" + executor.isDryRun());
                autoDriver.toggleFullRun(now, AbstractDungeon.actNum, executor.isDryRun());
                hud.setNotice(autoDriver.isFullRunMode() ? "F11 一键自动爬塔运行中" : autoDriver.stopReason());
                updateModeLabel();
            }
            if (autoDriver.isEnabled()) {
                String manual = autoDriver.detectManualInputReason();
                if (manual != null) {
                    autoDriver.onManualInput(manual);
                    hud.setNotice(autoDriver.stopReason());
                    updateModeLabel();
                }
            }
        }
        try {
            if (AbstractDungeon.player != null
                    && (AbstractDungeon.player.isDead || AbstractDungeon.player.isDying)) {
                autoDriver.onPlayerDied();
                updateModeLabel();
            }
            if (autoDriver.isFullRunMode()) {
                autoDriver.onActChanged(AbstractDungeon.actNum);
            }
            boolean inCombat = isCombatActive();
            if (!inCombat && autoDriver.isEnabled()) {
                autoDriver.onCombatEnded();
                executor.clearPlannedHandChoice();
                if (!autoDriver.isEnabled() && !autoDriver.stopReason().isEmpty()) {
                    hud.setNotice(autoDriver.stopReason());
                }
                updateModeLabel();
            }
            if (autoDriver.isEnabled() && AbstractDungeon.player != null
                    && AbstractDungeon.player.isDraggingCard) {
                autoDriver.onManualInput("draggingCard");
                hud.setNotice(autoDriver.stopReason());
                updateModeLabel();
            }
            if (autoDriver.isEnabled() && !bridge.isConnected()) {
                autoDriver.onDisconnected();
                hud.setNotice(autoDriver.stopReason());
                updateModeLabel();
            }
            // Handle in-combat popup screens (HandCardSelect / GridCardSelect / Discovery CardReward)
            // while F10/F11 is active so special cards like Hologram, Seek, Scry, Survivor never stall.
            if (inCombat && AbstractDungeon.isScreenUp && autoDriver.isEnabled()) {
                if (AbstractDungeon.screen == AbstractDungeon.CurrentScreen.HAND_SELECT) {
                    autoDriver.stepHandSelect(executor, bridge, run, bridgeVersion, now);
                    hud.setNotice(autoDriver.isEnabled() ? executor.lastNotice() : autoDriver.stopReason());
                    updateModeLabel();
                } else if (AbstractDungeon.screen == AbstractDungeon.CurrentScreen.GRID) {
                    autoDriver.stepCombatGrid(executor, bridge, run, bridgeVersion, now);
                    hud.setNotice(autoDriver.isEnabled() ? executor.lastNotice() : autoDriver.stopReason());
                    updateModeLabel();
                } else if (AbstractDungeon.screen == AbstractDungeon.CurrentScreen.CARD_REWARD) {
                    autoDriver.stepCombatCardReward(executor, bridge, run, bridgeVersion, now);
                    hud.setNotice(autoDriver.isEnabled() ? executor.lastNotice() : autoDriver.stopReason());
                    updateModeLabel();
                }
            }
            // Handle non-combat GridCardSelectScreen confirmation or non-standard grid screens (e.g. Duplicator/Bonfire/Bottle).
            if (!inCombat && AbstractDungeon.isScreenUp
                    && AbstractDungeon.screen == AbstractDungeon.CurrentScreen.GRID
                    && AbstractDungeon.gridSelectScreen != null
                    && autoDriver.isFullRunMode()) {
                if (AbstractDungeon.gridSelectScreen.confirmScreenUp) {
                    autoDriver.stepGridConfirm(executor, bridge, run, bridgeVersion, now);
                    updateModeLabel();
                } else if (!AbstractDungeon.gridSelectScreen.forUpgrade
                        && !AbstractDungeon.gridSelectScreen.forPurge
                        && !AbstractDungeon.gridSelectScreen.forTransform) {
                    autoDriver.stepFallbackNonCombatGrid(executor, bridge, run, bridgeVersion, now);
                    hud.setNotice(autoDriver.isFullRunMode() ? executor.lastNotice() : autoDriver.stopReason());
                    updateModeLabel();
                }
            }

            String phase = phase();
            boolean choice = phase.equals("choice");
            if (!choice && !phase.equals("ready")) {
                observed = null;
                publisher.publish(phase, null, now);
                syncBridgeInvalid(phase);
                if ("busy".equals(phase) || "screen".equals(phase) || "idle".equals(phase)) {
                    autoDriver.onBusyTransition(now);
                }
                if (autoDriver.checkTimeout(now)) {
                    hud.setNotice(autoDriver.stopReason());
                    updateModeLabel();
                }
                return;
            }
            // Refresh HUD with latest matching decision even between sample ticks.
            refreshHud(!choice);
            String runId = lastBridgeState != null && lastBridgeState.has("run")
                    ? lastBridgeState.get("run").getAsString() : run;
            boolean ready = currentCatalog != null && lastBridgeState != null;
            if (!choice) {
                if (Gdx.input != null && Gdx.input.isKeyJustPressed(Input.Keys.F9)) {
                    DebugLog.log("HOTKEY F9 combat ready=" + ready + " dryRun=" + executor.isDryRun());
                    executor.executeLiveCombatStep(
                            bridge, hud, runId, bridgeVersion, currentCatalog,
                            bridge.latestResponse(), bridge.strategyRev(), ready, "f9");
                    hud.setNotice(executor.lastNotice());
                } else if (autoDriver.isEnabled()) {
                    autoDriver.stepCombat(
                            executor, bridge, hud, runId, bridgeVersion, currentCatalog,
                            bridge.latestResponse(), bridge.strategyRev(), ready, false, now);
                    hud.setNotice(autoDriver.isEnabled() ? executor.lastNotice() : autoDriver.stopReason());
                    updateModeLabel();
                }
            } else {
                if (Gdx.input != null && Gdx.input.isKeyJustPressed(Input.Keys.F9)) {
                    DebugLog.log("HOTKEY F9 choice ready=" + ready + " dryRun=" + executor.isDryRun());
                    executor.executeLiveChoiceStep(
                            bridge, hud, runId, bridgeVersion, currentCatalog,
                            bridge.latestResponse(), bridge.strategyRev(), ready, "f9");
                    hud.setNotice(executor.lastNotice());
                } else if (autoDriver.isFullRunMode()) {
                    autoDriver.stepChoice(
                            executor, bridge, hud, runId, bridgeVersion, currentCatalog,
                            bridge.latestResponse(), bridge.strategyRev(), ready, now);
                    hud.setNotice(autoDriver.isFullRunMode() ? executor.lastNotice() : autoDriver.stopReason());
                    updateModeLabel();
                }
            }
            if (now >= lastSample && now - lastSample < (choice ? 90 : 45)) return;
            lastSample = now;
            JsonObject state = choice ? Choices.capture(AbstractDungeon.getCurrRoom()) : snapshot();
            if (state == null) {
                observed = null;
                publisher.publish("screen", null, now);
                syncBridgeInvalid("screen");
                return;
            }
            describeRun(state);
            // A changed hand, target or energy cancels advice before confirmation.
            if (!state.equals(observed)) {
                publisher.publish("busy", null, now);
                syncBridgeInvalid("busy");
                observed = state;
            } else {
                publisher.publish("ready", state, now);
                syncBridgeReady(state, choice);
                refreshHud(!choice);
            }
        } catch (ReflectiveOperationException | RuntimeException | LinkageError failure) {
            observed = null;
            publisher.publish("error", null, now);
            syncBridgeInvalid("error");
            if (!loggedError) {
                System.err.println("[SpirePilot] Capture paused: " + failure);
                loggedError = true;
            }
        }
    }

    private void syncBridgeInvalid(String phase) {
        currentCatalog = null;
        executor.resetForInvalidation();
        hud.clear("idle".equals(phase) ? "" : ("busy".equals(phase) ? "结算中…" : ""));
        if (lastBridgeState != null || !phase.equals(lastBridgePhase)) {
            bridgeVersion++;
            lastBridgePhase = phase;
            lastBridgeState = null;
            bridge.invalidate(bridgeVersion, phase);
        }
    }

    private void syncBridgeReady(JsonObject state, boolean choice) {
        int epoch = bridge.connectionEpoch();
        int rev = bridge.strategyRev();
        boolean reconnected = bridge.isConnected() && epoch != lastBridgeEpoch;
        boolean strategyChanged = bridge.isConnected() && rev != lastBridgeStrategyRev;
        if (!state.equals(lastBridgeState) || reconnected || strategyChanged) {
            if (!state.equals(lastBridgeState)) {
                bridgeVersion++;
            }
            lastBridgePhase = "ready";
            lastBridgeState = state;
            lastBridgeEpoch = epoch;
            lastBridgeStrategyRev = rev;
            String scene = state.has("scene") ? state.get("scene").getAsString() : "combat";
            String decisionId = scene + "-" + bridgeVersion;
            String runId = state.has("run") ? state.get("run").getAsString() : run;
            currentCatalog = choice
                    ? ActionCatalog.buildChoice(decisionId, state, AbstractDungeon.getCurrRoom())
                    : ActionCatalog.buildCombat(decisionId);
            executor.onNewStableVersion(bridge, runId, bridgeVersion);
            autoDriver.noteProgress(bridgeVersion, System.currentTimeMillis());
            DebugLog.log("DECISION_REQ id=" + decisionId + " act=" + AbstractDungeon.actNum
                    + " floor=" + AbstractDungeon.floorNum + " rev=" + rev
                    + " actions=" + currentCatalog.size());
            bridge.requestDecision(runId, bridgeVersion, decisionId, state, currentCatalog.toWire());
        }
    }

    private static String[] focusesForChar(String charName) {
        if ("THE_SILENT".equals(charName)) return new String[]{"poison", "shiv", "discard"};
        if ("DEFECT".equals(charName)) return new String[]{"frost", "lightning", "claw"};
        if ("WATCHER".equals(charName)) return new String[]{"stance", "mantra", "retain"};
        return new String[]{"strength", "exhaust", "block"};
    }

    private static String focusLabel(String focus) {
        if (focus == null) return "";
        switch (focus) {
            case "strength": return "力量";
            case "exhaust": return "烧牌";
            case "block": return "盾战";
            case "poison": return "中毒";
            case "shiv": return "小刀";
            case "discard": return "弃牌";
            case "frost": return "冰霜集中";
            case "lightning": return "雷电能力";
            case "claw": return "零费爪击";
            case "stance": return "姿态切换";
            case "mantra": return "神格真言";
            case "retain": return "保留预见";
            default: return focus;
        }
    }

    private static String strategyText(String mode, String focus) {
        if ("prefer".equals(mode) && focus != null) return "偏好 · " + focusLabel(focus);
        if ("lock".equals(mode) && focus != null) return "锁定 · " + focusLabel(focus);
        return "智能构筑";
    }

    private void cycleStrategy() {
        if (!CardCrawlGame.isInARun() || AbstractDungeon.player == null) return;
        String charName = AbstractDungeon.player.chosenClass.name();
        String[] focuses = focusesForChar(charName);
        String curMode = bridge.strategyMode();
        String curFocus = bridge.strategyFocus();
        String nextMode = "auto";
        String nextFocus = null;
        if ("auto".equals(curMode) || curFocus == null) {
            nextMode = "prefer";
            nextFocus = focuses[0];
        } else {
            int idx = -1;
            for (int i = 0; i < focuses.length; i++) {
                if (focuses[i].equals(curFocus)) {
                    idx = i;
                    break;
                }
            }
            if (idx < 0) {
                nextMode = "prefer";
                nextFocus = focuses[0];
            } else if ("prefer".equals(curMode)) {
                nextMode = "lock";
                nextFocus = focuses[idx];
            } else if (idx + 1 < focuses.length) {
                nextMode = "prefer";
                nextFocus = focuses[idx + 1];
            } else {
                nextMode = "auto";
                nextFocus = null;
            }
        }
        String label = strategyText(nextMode, nextFocus);
        DebugLog.log("HOTKEY F6 strategy=" + nextMode + ":" + nextFocus + " (" + label + ")");
        hud.setStrategyLabel(label);
        hud.setNotice("已切换策略：" + label);
        bridge.setStrategy(nextMode, nextFocus);
    }

    private boolean isCombatActive() {
        if (!CardCrawlGame.isInARun() || AbstractDungeon.player == null) return false;
        AbstractRoom room = AbstractDungeon.getCurrRoom();
        return room != null && room.phase == AbstractRoom.RoomPhase.COMBAT && !room.isBattleOver;
    }

    private void updateModeLabel() {
        hud.setDryRun(executor.isDryRun());
        hud.setStrategyLabel(strategyText(bridge.strategyMode(), bridge.strategyFocus()));
        if (autoDriver.isFullRunMode()) {
            hud.setModeLabel("爬塔(F11)");
        } else if (autoDriver.isEnabled()) {
            hud.setModeLabel("战斗(F10)");
        } else if (executor.isDryRun()) {
            hud.setModeLabel("演练(F7)");
        } else {
            hud.setModeLabel("只读提示");
        }
    }

    private void refreshHud(boolean combatReady) {
        updateModeLabel();
        if (!bridge.isConnected()) {
            hud.clear("未连接本地决策服务");
            return;
        }
        JsonObject resp = bridge.latestResponse();
        if (currentCatalog == null || resp == null) {
            String stop = autoDriver.stopReason();
            hud.clear(!stop.isEmpty() ? stop : (currentCatalog == null ? "" : "计算中…"));
            return;
        }
        hud.update(currentCatalog, resp, combatReady);
    }

    private String phase() {
        if (!CardCrawlGame.isInARun() || AbstractDungeon.currMapNode == null
                || AbstractDungeon.player == null) return "idle";
        AbstractRoom room = AbstractDungeon.getCurrRoom();
        if (room == null) return "idle";
        if (AbstractDungeon.isFadingIn || AbstractDungeon.isFadingOut) return "busy";
        if (Settings.isDailyRun || Settings.isTrial || Settings.isEndless) return "mode";
        AbstractPlayer player = AbstractDungeon.player;
        if (player.isDead || player.isDying) return "busy";
        if ((room.phase != AbstractRoom.RoomPhase.COMBAT || room.isBattleOver)
                && Choices.applicable(room)) return "choice";
        if (AbstractDungeon.isScreenUp) return "screen";
        if (room.phase != AbstractRoom.RoomPhase.COMBAT || room.isBattleOver) return "idle";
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
        // Wait for all living monsters to finish initializing their intent on combat start.
        for (AbstractMonster m : room.monsters.monsters) {
            if (m == null || m.isDeadOrEscaped() || m.isDying) continue;
            if (m.intent == null || m.intent == AbstractMonster.Intent.DEBUG
                    || m.intent == AbstractMonster.Intent.NONE) {
                return "busy";
            }
        }
        return "ready";
    }

    private JsonObject creature(AbstractCreature actor) {
        JsonObject obj = new JsonObject();
        obj.addProperty("hp", actor.currentHealth);
        obj.addProperty("max_hp", actor.maxHealth);
        obj.addProperty("block", actor.currentBlock);
        JsonObject powers = new JsonObject();
        for (AbstractPower power : actor.powers) {
            if (power == null || power.ID == null || power.ID.isEmpty()) continue;
            powers.addProperty(power.ID, power.amount);
        }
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

    private void describeRun(JsonObject obj) {
        AbstractPlayer player = AbstractDungeon.player;
        if (run == null || playerIdentity != System.identityHashCode(player)) {
            run = UUID.randomUUID().toString();
            playerIdentity = System.identityHashCode(player);
        }
        obj.addProperty("run", run);
        obj.addProperty("character", player.chosenClass.name());
        obj.addProperty("act", AbstractDungeon.actNum);
        obj.addProperty("floor", AbstractDungeon.floorNum);
        obj.addProperty("ascension", AbstractDungeon.ascensionLevel);
        JsonArray relics = new JsonArray();
        for (AbstractRelic relic : player.relics) {
            if (relic == null || relic.relicId == null || relic.relicId.isEmpty()) continue;
            JsonObject item = new JsonObject();
            item.addProperty("id", relic.relicId);
            item.addProperty("counter", relic.counter);
            relics.add(item);
        }
        obj.add("relics", relics);
        JsonArray keys = new JsonArray();
        if (Settings.hasRubyKey) keys.add("ruby");
        if (Settings.hasEmeraldKey) keys.add("emerald");
        if (Settings.hasSapphireKey) keys.add("sapphire");
        obj.add("keys", keys);
    }

    private JsonObject snapshot() throws ReflectiveOperationException {
        AbstractPlayer player = AbstractDungeon.player;
        JsonObject obj = new JsonObject();
        obj.addProperty("turn", GameActionManager.turn);
        JsonObject self = creature(player);
        self.addProperty("energy", EnergyPanel.totalCount);
        // The Combust, Panache, and The Bomb tooltips expose their internal HP loss / damage values.
        JsonArray bombs = new JsonArray();
        for (AbstractPower power : player.powers) {
            if (power instanceof CombustPower) {
                if (combustCost == null) {
                    combustCost = CombustPower.class.getDeclaredField("hpLoss");
                    combustCost.setAccessible(true);
                }
                self.addProperty("combust_cost", combustCost.getInt(power));
            } else if (power instanceof PanachePower) {
                if (panacheDamage == null) {
                    panacheDamage = PanachePower.class.getDeclaredField("damage");
                    panacheDamage.setAccessible(true);
                }
                self.addProperty("panache_damage", panacheDamage.getInt(power));
            } else if (power instanceof TheBombPower) {
                if (bombDamage == null) {
                    bombDamage = TheBombPower.class.getDeclaredField("damage");
                    bombDamage.setAccessible(true);
                }
                JsonObject b = new JsonObject();
                b.addProperty("turns", power.amount);
                b.addProperty("damage", bombDamage.getInt(power));
                bombs.add(b);
            }
        }
        if (bombs.size() > 0) {
            self.add("the_bombs", bombs);
        }
        obj.add("player", self);

        // Only totals from inspectable piles. Never expose draw order or a top card.
        obj.addProperty("draw_count", player.drawPile.size());
        obj.addProperty("discard_count", player.discardPile.size());
        int retrievable = 0;
        for (AbstractCard card : player.exhaustPile.group) {
            if (!"Exhume".equals(card.cardID)) retrievable++;
        }
        obj.addProperty("exhume_count", retrievable);
        obj.addProperty("strike_count", com.megacrit.cardcrawl.cards.red.PerfectedStrike.countCards());
        obj.addProperty("cards_played", AbstractDungeon.actionManager.cardsPlayedThisTurn.size());
        int attacksPlayed = 0;
        for (AbstractCard played : AbstractDungeon.actionManager.cardsPlayedThisTurn) {
            if (played.type == AbstractCard.CardType.ATTACK) attacksPlayed++;
        }
        obj.addProperty("attacks_played", attacksPlayed);
        obj.addProperty("discarded_this_turn", GameActionManager.totalDiscardedThisTurn);
        if (player.maxOrbs > 0 || (player.orbs != null && !player.orbs.isEmpty())) {
            obj.addProperty("orb_slots", player.maxOrbs);
            JsonArray orbs = new JsonArray();
            if (player.orbs != null) {
                for (AbstractOrb orb : player.orbs) {
                    if (orb == null || orb instanceof EmptyOrbSlot
                            || orb.ID == null || orb.ID.isEmpty() || "Empty".equals(orb.ID)) {
                        continue;
                    }
                    JsonObject o = new JsonObject();
                    o.addProperty("id", orb.ID);
                    o.addProperty("evoke", Math.max(0, orb.evokeAmount));
                    o.addProperty("passive", Math.max(0, orb.passiveAmount));
                    orbs.add(o);
                }
            }
            obj.add("orbs", orbs);
        }
        if (AbstractDungeon.actionManager.orbsChanneledThisCombat != null) {
            int frostChanneled = 0;
            int lightningChanneled = 0;
            for (AbstractOrb orb : AbstractDungeon.actionManager.orbsChanneledThisCombat) {
                if (orb == null) continue;
                if ("Frost".equals(orb.ID)) frostChanneled++;
                else if ("Lightning".equals(orb.ID)) lightningChanneled++;
            }
            if (frostChanneled > 0) obj.addProperty("frost_channeled", frostChanneled);
            if (lightningChanneled > 0) obj.addProperty("lightning_channeled", lightningChanneled);
        }
        if (player.stance != null && player.stance.ID != null && !"Neutral".equals(player.stance.ID)) {
            obj.addProperty("stance", player.stance.ID);
        }
        if (AbstractDungeon.actionManager.mantraGained > 0) {
            obj.addProperty("mantra_gained", AbstractDungeon.actionManager.mantraGained);
        }
        if (AbstractDungeon.actionManager.cardsPlayedThisCombat != null
                && !AbstractDungeon.actionManager.cardsPlayedThisCombat.isEmpty()) {
            AbstractCard last = AbstractDungeon.actionManager.cardsPlayedThisCombat.get(
                    AbstractDungeon.actionManager.cardsPlayedThisCombat.size() - 1);
            if (last != null && last.type != null) {
                obj.addProperty("last_card_type", last.type.name().toLowerCase());
            }
        }

        JsonArray potions = new JsonArray();
        for (int i = 0; i < player.potions.size(); i++) {
            AbstractPotion potion = player.potions.get(i);
            if (potion == null || potion instanceof PotionSlot
                    || potion.ID == null || potion.ID.isEmpty() || "Potion Slot".equals(potion.ID)) {
                continue;
            }
            JsonObject item = new JsonObject();
            item.addProperty("slot", i);
            item.addProperty("id", potion.ID);
            item.addProperty("name", (potion.name != null && !potion.name.isEmpty()) ? potion.name : potion.ID);
            item.addProperty("potency", potion.getPotency());
            item.addProperty("usable", potion.canUse());
            item.addProperty("target_required", potion.targetRequired);
            potions.add(item);
        }
        obj.add("potions", potions);

        JsonArray hand = new JsonArray();
        for (AbstractCard card : player.hand.group) {
            if (card == null || card.cardID == null || card.cardID.isEmpty()) continue;
            JsonObject item = new JsonObject();
            item.addProperty("id", card.cardID);
            item.addProperty("uuid", card.uuid.toString());
            item.addProperty("name", (card.name != null && !card.name.isEmpty()) ? card.name : card.cardID);
            int cardCost = (card.cost == -1 || card.cost == -2)
                    ? card.cost
                    : (card.freeToPlayOnce ? 0 : card.costForTurn);
            item.addProperty("cost", cardCost);
            item.addProperty("upgrades", card.timesUpgraded);
            item.addProperty("base_damage", card.baseDamage);
            item.addProperty("base_block", card.baseBlock);
            if ("Expunger".equals(card.cardID)) {
                item.addProperty("base_magic", card.magicNumber);
            }
            hand.add(item);
        }
        obj.add("hand", hand);
        JsonArray enemies = new JsonArray();
        for (AbstractMonster monster : AbstractDungeon.getMonsters().monsters) {
            if (monster == null || monster.isDeadOrEscaped() || monster.isDying
                    || monster.id == null || monster.id.isEmpty()) continue;
            JsonObject enemy = creature(monster);
            enemy.addProperty("id", monster.id);
            enemy.addProperty("name", (monster.name != null && !monster.name.isEmpty()) ? monster.name : monster.id);
            String intent = monster.intent.name();
            boolean attack = intent.startsWith("ATTACK");
            enemy.addProperty("intent", intent);
            enemy.addProperty("damage", attack ? monster.getIntentDmg() : 0);
            enemy.addProperty("hits", attack ? hits(monster) : 0);
            // Only use the active visible attack. Hidden intent exits in phase().
            if (attack) {
                int base = monster.getIntentBaseDmg();
                AbstractPower strength = monster.getPower("Strength");
                if (base >= 0) enemy.addProperty("attack_base",
                    Math.max(0, base + (strength == null ? 0 : strength.amount)));
            }
            enemies.add(enemy);
        }
        obj.add("enemies", enemies);
        return obj;
    }
}
