package spirepilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.actions.GameActionManager;
import com.megacrit.cardcrawl.cards.AbstractCard;
import com.megacrit.cardcrawl.cards.CardQueueItem;
import com.megacrit.cardcrawl.characters.AbstractPlayer;
import com.megacrit.cardcrawl.core.CardCrawlGame;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;
import com.megacrit.cardcrawl.helpers.Hitbox;
import com.megacrit.cardcrawl.map.MapEdge;
import com.megacrit.cardcrawl.map.MapRoomNode;
import com.megacrit.cardcrawl.relics.AbstractRelic;
import com.megacrit.cardcrawl.rewards.RewardItem;
import com.megacrit.cardcrawl.rooms.EventRoom;
import com.megacrit.cardcrawl.rooms.MonsterRoomBoss;
import com.megacrit.cardcrawl.rooms.RestRoom;
import com.megacrit.cardcrawl.screens.CardRewardScreen;
import com.megacrit.cardcrawl.screens.select.BossRelicSelectScreen;
import com.megacrit.cardcrawl.screens.select.GridCardSelectScreen;
import com.megacrit.cardcrawl.screens.select.HandCardSelectScreen;
import com.megacrit.cardcrawl.shop.ShopScreen;
import com.megacrit.cardcrawl.ui.buttons.ProceedButton;
import com.megacrit.cardcrawl.ui.buttons.SingingBowlButton;
import com.megacrit.cardcrawl.ui.buttons.SkipCardButton;
import com.megacrit.cardcrawl.ui.panels.EnergyPanel;
import com.megacrit.cardcrawl.vfx.cardManip.ExhaustCardEffect;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Locale;

/**
 * Single-step verified game action executor (F9 / F10 / F11 / dry-run).
 * Enforces strict idempotency (at most 1 live action per decision_id@strategy_rev),
 * live object validation, bytecode-verified vanilla StS entry points (zero mouse hover
 * dependency and zero synthetic coordinates), and full diagnostic logging.
 */
final class ActionExecutor {
    static final class CheckResult {
        final boolean allowed;
        final String status;
        final String reason;
        final String decisionKey;
        final ActionCatalog.Binding binding;
        final JsonObject topRanked;

        CheckResult(boolean allowed, String status, String reason, String decisionKey,
                    ActionCatalog.Binding binding, JsonObject topRanked) {
            this.allowed = allowed;
            this.status = status;
            this.reason = reason;
            this.decisionKey = decisionKey;
            this.binding = binding;
            this.topRanked = topRanked;
        }
    }

    private boolean dryRun = Boolean.getBoolean("spirepilot.dryRun");
    private String consumedKey = "";
    private String dryRunConsumedKey = "";
    private String pendingDecisionId = "";
    private String pendingActionId = "";
    private int pendingStrategyRev = 0;
    private int pendingVersion = 0;
    private String pendingActor = "";
    private String lastNotice = "";

    private AbstractCard plannedHandCard;
    private String plannedHandUuid = "";
    private long plannedHandExpiryMs = 0L;
    private Method handSelectMethod;
    private Field proceedHbField;
    private Field mapAnimWaitField;
    private Method mapNodeSoundMethod;
    private Method cardAcquireMethod;
    private Method cardTakeRewardMethod;
    private Method shopPurchaseCardMethod;
    private Method shopPurchasePurgeMethod;
    private Method bossSkipMethod;

    boolean isDryRun() {
        return dryRun;
    }

    void setDryRun(boolean dryRun) {
        this.dryRun = dryRun;
        this.consumedKey = "";
        this.dryRunConsumedKey = "";
    }

    void toggleDryRun() {
        this.dryRun = !this.dryRun;
        // Never let a previous dry-run record block subsequent live execution on the same screen.
        this.consumedKey = "";
        this.dryRunConsumedKey = "";
        this.lastNotice = dryRun
                ? "已开启 F7 演练模式（仅记录，不触发操作）"
                : "已关闭 F7 演练，恢复执行（F9/F10/F11）";
        DebugLog.log("HOTKEY F7 toggleDryRun -> dryRun=" + dryRun);
    }

    String lastNotice() {
        return lastNotice;
    }

    boolean hasPendingUnobserved() {
        return !pendingDecisionId.isEmpty();
    }

    void clearPlannedHandChoice() {
        plannedHandCard = null;
        plannedHandUuid = "";
        plannedHandExpiryMs = 0L;
    }

    void resetForInvalidation() {
        // Keep consumedKey so duplicate packets never double-execute.
    }

    void onNewStableVersion(BridgeClient bridge, String run, int newVersion) {
        if (!pendingDecisionId.isEmpty() && newVersion > pendingVersion) {
            DebugLog.log("OBSERVED decision=" + pendingDecisionId
                    + " action=" + pendingActionId + " next_v=" + newVersion);
            bridge.reportAction(run, pendingVersion, pendingDecisionId, pendingStrategyRev,
                    pendingActionId, pendingActor, "observed", newVersion, "局面已推进至新版本");
            pendingDecisionId = "";
            pendingActionId = "";
            pendingActor = "";
        }
    }

    CheckResult validate(ActionCatalog catalog, JsonObject response, int expectedStrategyRev,
                         boolean liveReady, boolean allowExtendedKinds) {
        return validateInternal(catalog, response, expectedStrategyRev, liveReady, allowExtendedKinds, consumedKey);
    }

    private CheckResult validateInternal(ActionCatalog catalog, JsonObject response, int expectedStrategyRev,
                                         boolean liveReady, boolean allowExtendedKinds, String lockKey) {
        if (!liveReady) {
            return new CheckResult(false, "rejected", "not_ready", "", null, null);
        }
        if (catalog == null || response == null) {
            return new CheckResult(false, "rejected", "no_decision", "", null, null);
        }
        if (!"ok".equals(str(response, "status"))) {
            return new CheckResult(false, "rejected", "decision_not_ok", "", null, null);
        }
        String respDecisionId = str(response, "decision_id");
        if (respDecisionId.isEmpty() || !respDecisionId.equals(catalog.decisionId())) {
            return new CheckResult(false, "rejected", "stale_decision", "", null, null);
        }
        int respRev = response.has("strategy_rev") ? response.get("strategy_rev").getAsInt() : -1;
        if (respRev != expectedStrategyRev) {
            return new CheckResult(false, "rejected", "stale_strategy", "", null, null);
        }
        String key = respDecisionId + "@" + respRev;
        if (key.equals(lockKey)) {
            return new CheckResult(false, "rejected", "duplicate_decision", key, null, null);
        }
        if (!response.has("ranked") || !response.get("ranked").isJsonArray()) {
            return new CheckResult(false, "rejected", "empty_ranked", key, null, null);
        }
        JsonArray ranked = response.getAsJsonArray("ranked");
        if (ranked.size() == 0) {
            return new CheckResult(false, "rejected", "empty_ranked", key, null, null);
        }
        JsonObject top = ranked.get(0).getAsJsonObject();
        boolean executable = top.has("executable") && top.get("executable").getAsBoolean();
        if (!executable) {
            return new CheckResult(false, "rejected", "not_executable", key, null, top);
        }
        String actionId = str(top, "action_id");
        ActionCatalog.Binding binding = catalog.get(actionId);
        if (binding == null) {
            return new CheckResult(false, "rejected", "missing_binding", key, null, top);
        }
        boolean supported = "PLAY_CARD".equals(binding.kind)
                || "END_TURN".equals(binding.kind)
                || "USE_POTION".equals(binding.kind);
        if (!supported && allowExtendedKinds) {
            supported = "CHOOSE_OPTION".equals(binding.kind)
                    || "CHOOSE_ROUTE".equals(binding.kind);
        }
        if (!supported) {
            return new CheckResult(false, "rejected", "unsupported_kind:" + binding.kind, key, binding, top);
        }
        return new CheckResult(true, "ok", "verified", key, binding, top);
    }

    CheckResult executeDryRun(BridgeClient bridge, String run, int version,
                              ActionCatalog catalog, JsonObject response,
                              int expectedStrategyRev, boolean liveReady, String actor) {
        return executeDryRun(bridge, run, version, catalog, response, expectedStrategyRev, liveReady, actor, false);
    }

    CheckResult executeDryRun(BridgeClient bridge, String run, int version,
                              ActionCatalog catalog, JsonObject response,
                              int expectedStrategyRev, boolean liveReady, String actor,
                              boolean allowChoice) {
        CheckResult check = validateInternal(
                catalog, response, expectedStrategyRev, liveReady, allowChoice, dryRunConsumedKey);
        String decisionId = catalog != null ? catalog.decisionId() : "";
        if (!check.allowed) {
            lastNotice = "演练跳过: " + check.reason;
            DebugLog.log("DRY_RUN REJECTED actor=" + actor + " decision=" + decisionId + " reason=" + check.reason);
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        check.binding != null ? check.binding.actionId : "",
                        actor, "rejected", null, check.reason);
            }
            return check;
        }
        dryRunConsumedKey = check.decisionKey;
        lastNotice = "演练仅记录: " + check.binding.label + "（未操作游戏）";
        DebugLog.log("DRY_RUN RECORDED actor=" + actor + " key=" + check.decisionKey
                + " kind=" + check.binding.kind + " sub=" + check.binding.subKind
                + " label=" + check.binding.label);
        System.out.println("[SpirePilot][DryRun] " + check.decisionKey
                + " -> " + check.binding.kind + " (" + check.binding.label + ")");
        if (bridge != null) {
            bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                    check.binding.actionId, actor, "dry_run", null,
                    "演练模式仅记录: " + check.binding.label);
        }
        return new CheckResult(true, "dry_run", "dry_run_recorded",
                check.decisionKey, check.binding, check.topRanked);
    }

    CheckResult executeLiveCombatStep(BridgeClient bridge, HudRenderer hud, String run, int version,
                                      ActionCatalog catalog, JsonObject response,
                                      int expectedStrategyRev, boolean liveReady, String actor) {
        if (dryRun) {
            return executeDryRun(
                    bridge, run, version, catalog, response, expectedStrategyRev, liveReady, actor, false);
        }
        CheckResult check = validate(catalog, response, expectedStrategyRev, liveReady, false);
        String decisionId = catalog != null ? catalog.decisionId() : "";
        if (!check.allowed) {
            lastNotice = "拒绝执行: " + check.reason;
            DebugLog.log("COMBAT REJECTED actor=" + actor + " decision=" + decisionId + " reason=" + check.reason);
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        check.binding != null ? check.binding.actionId : "",
                        actor, "rejected", null, check.reason);
            }
            return check;
        }
        AbstractPlayer player = AbstractDungeon.player;
        GameActionManager manager = AbstractDungeon.actionManager;
        if (player == null || manager == null || AbstractDungeon.isScreenUp
                || player.isDraggingCard || player.cardInUse != null
                || !manager.cardQueue.isEmpty()
                || manager.phase != GameActionManager.Phase.WAITING_ON_USER
                || !check.binding.isStillValid()) {
            lastNotice = "实时校验未通过，已暂停执行";
            DebugLog.log("COMBAT LIVE_GUARD_FAILED actor=" + actor + " decision=" + decisionId
                    + " action=" + check.binding.actionId);
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        check.binding.actionId, actor, "rejected", null, "live_guard_failed");
            }
            return new CheckResult(false, "rejected", "live_guard_failed",
                    check.decisionKey, check.binding, check.topRanked);
        }

        consumedKey = check.decisionKey;
        ActionCatalog.Binding b = check.binding;
        clearPlannedHandChoice();

        if ("PLAY_CARD".equals(b.kind)) {
            capturePlannedHandChoice(player, b.card, check.topRanked);
            b.card.unhover();
            if (b.monster != null && player.hasPower("Surrounded")) {
                player.flipHorizontal = b.monster.drawX < player.drawX;
            }
            manager.cardQueue.add(new CardQueueItem(b.card, b.monster));
        } else if ("USE_POTION".equals(b.kind)) {
            if (b.monster != null && player.hasPower("Surrounded")) {
                player.flipHorizontal = b.monster.drawX < player.drawX;
            }
            CardCrawlGame.metricData.potions_floor_usage.add(AbstractDungeon.floorNum);
            b.potion.use(b.monster);
            for (AbstractRelic relic : player.relics) {
                relic.onUsePotion();
            }
            CardCrawlGame.sound.play("POTION_1");
            AbstractDungeon.topPanel.destroyPotion(b.potionSlot);
        } else if ("END_TURN".equals(b.kind)) {
            AbstractDungeon.overlayMenu.endTurnButton.disable(true);
        } else {
            return new CheckResult(false, "rejected", "unsupported_kind", check.decisionKey, b, check.topRanked);
        }

        return recordSubmitted(bridge, hud, run, version, decisionId, expectedStrategyRev, actor, check);
    }

    CheckResult executeLiveChoiceStep(BridgeClient bridge, HudRenderer hud, String run, int version,
                                      ActionCatalog catalog, JsonObject response,
                                      int expectedStrategyRev, boolean liveReady, String actor) {
        if (dryRun) {
            return executeDryRun(
                    bridge, run, version, catalog, response, expectedStrategyRev, liveReady, actor, true);
        }
        CheckResult check = validate(catalog, response, expectedStrategyRev, liveReady, true);
        String decisionId = catalog != null ? catalog.decisionId() : "";
        if (!check.allowed) {
            lastNotice = "拒绝执行: " + check.reason;
            DebugLog.log("CHOICE REJECTED actor=" + actor + " decision=" + decisionId + " reason=" + check.reason);
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        check.binding != null ? check.binding.actionId : "",
                        actor, "rejected", null, check.reason);
            }
            return check;
        }
        ActionCatalog.Binding b = check.binding;
        if (!b.isStillValid()) {
            lastNotice = "非战斗实时校验未通过";
            DebugLog.log("CHOICE LIVE_GUARD_FAILED actor=" + actor + " decision=" + decisionId
                    + " kind=" + b.kind + " sub=" + b.subKind);
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        b.actionId, actor, "rejected", null, "live_choice_guard_failed");
            }
            return new CheckResult(false, "rejected", "live_choice_guard_failed",
                    check.decisionKey, b, check.topRanked);
        }

        consumedKey = check.decisionKey;
        try {
            if (!dispatchChoiceBinding(b)) {
                lastNotice = "动作派发失败: " + b.subKind;
                DebugLog.log("CHOICE DISPATCH_FALSE actor=" + actor + " decision=" + decisionId
                        + " kind=" + b.kind + " sub=" + b.subKind);
                return new CheckResult(false, "rejected", "choice_dispatch_failed",
                        check.decisionKey, b, check.topRanked);
            }
        } catch (ReflectiveOperationException | RuntimeException err) {
            lastNotice = "派发异常: " + err.getClass().getSimpleName();
            DebugLog.log("CHOICE DISPATCH_ERROR actor=" + actor + " decision=" + decisionId
                    + " sub=" + b.subKind + " err=" + err);
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        b.actionId, actor, "rejected", null, "dispatch_error:" + err.getMessage());
            }
            return new CheckResult(false, "rejected", "dispatch_error",
                    check.decisionKey, b, check.topRanked);
        }
        return recordSubmitted(bridge, hud, run, version, decisionId, expectedStrategyRev, actor, check);
    }

    private boolean dispatchChoiceBinding(ActionCatalog.Binding b) throws ReflectiveOperationException {
        if ("CHOOSE_ROUTE".equals(b.kind) && b.mapNode != null) {
            return triggerMapNode(b.mapNode);
        }
        String sub = b.subKind;
        if ("enter_boss".equals(sub)) {
            return triggerBossNode();
        }
        if ("reward_item".equals(sub) && b.rewardItem != null) {
            if (b.rewardItem.type == RewardItem.RewardType.CARD) {
                Choices.markCardRewardHandled(b.rewardItem);
            }
            b.rewardItem.hb.clicked = true;
            return true;
        }
        if ("card_reward".equals(sub) && b.card != null && AbstractDungeon.cardRewardScreen != null) {
            return triggerCardRewardPick(AbstractDungeon.cardRewardScreen, b.card);
        }
        if ("skip".equals(sub) && AbstractDungeon.cardRewardScreen != null) {
            SkipCardButton skip = Choices.read(CardRewardScreen.class, AbstractDungeon.cardRewardScreen, "skipButton");
            if (skip != null && skip.hb != null) {
                skip.hb.clicked = true;
                return true;
            }
            return false;
        }
        if ("bowl".equals(sub) && AbstractDungeon.cardRewardScreen != null) {
            SingingBowlButton bowl = Choices.read(CardRewardScreen.class, AbstractDungeon.cardRewardScreen, "bowlButton");
            if (bowl != null && !bowl.isHidden()) {
                bowl.onClick();
                AbstractDungeon.cardRewardScreen.closeFromBowlButton();
                AbstractDungeon.closeCurrentScreen();
                bowl.hide();
                return true;
            }
            return false;
        }
        if ("boss_relic".equals(sub) && b.bossRelic != null && AbstractDungeon.bossRelicScreen != null) {
            b.bossRelic.bossObtainLogic();
            return true;
        }
        if ("boss_skip".equals(sub) && AbstractDungeon.bossRelicScreen != null) {
            if (bossSkipMethod == null) {
                bossSkipMethod = BossRelicSelectScreen.class.getDeclaredMethod("relicSkipLogic");
                bossSkipMethod.setAccessible(true);
            }
            bossSkipMethod.invoke(AbstractDungeon.bossRelicScreen);
            return true;
        }
        if ("chest_open".equals(sub) && b.chest != null) {
            b.chest.open(false);
            return true;
        }
        if ("open_shop".equals(sub) && AbstractDungeon.shopScreen != null) {
            Choices.markShopVisited();
            AbstractDungeon.shopScreen.open();
            return true;
        }
        if ("proceed".equals(sub)) {
            return clickProceedButton();
        }
        if ("campfire".equals(sub) && b.campfireOption != null) {
            b.campfireOption.useOption();
            if (AbstractDungeon.getCurrRoom() instanceof RestRoom) {
                RestRoom rest = (RestRoom) AbstractDungeon.getCurrRoom();
                if (rest.campfireUI != null) {
                    rest.campfireUI.somethingSelected = true;
                }
            }
            return true;
        }
        if ("dialog".equals(sub) && b.dialogButton != null) {
            b.dialogButton.pressed = true;
            return true;
        }
        if ("shop_card".equals(sub) && b.card != null && AbstractDungeon.shopScreen != null) {
            if (shopPurchaseCardMethod == null) {
                shopPurchaseCardMethod = ShopScreen.class.getDeclaredMethod("purchaseCard", AbstractCard.class);
                shopPurchaseCardMethod.setAccessible(true);
            }
            shopPurchaseCardMethod.invoke(AbstractDungeon.shopScreen, b.card);
            return true;
        }
        if ("shop_relic".equals(sub) && b.storeRelic != null) {
            b.storeRelic.purchaseRelic();
            return true;
        }
        if ("shop_potion".equals(sub) && b.storePotion != null) {
            b.storePotion.purchasePotion();
            return true;
        }
        if ("shop_purge".equals(sub) && AbstractDungeon.shopScreen != null) {
            if (shopPurchasePurgeMethod == null) {
                shopPurchasePurgeMethod = ShopScreen.class.getDeclaredMethod("purchasePurge");
                shopPurchasePurgeMethod.setAccessible(true);
            }
            shopPurchasePurgeMethod.invoke(AbstractDungeon.shopScreen);
            return true;
        }
        if ("shop_leave".equals(sub) && AbstractDungeon.overlayMenu != null
                && AbstractDungeon.overlayMenu.cancelButton != null) {
            Choices.markShopVisited();
            AbstractDungeon.overlayMenu.cancelButton.hb.clicked = true;
            return true;
        }
        if ("grid_card".equals(sub) && b.card != null && AbstractDungeon.gridSelectScreen != null) {
            return triggerGridCardPick(AbstractDungeon.gridSelectScreen, b.card);
        }
        return false;
    }

    /**
     * Exact bytecode-verified MapRoomNode transition without mouse hover.
     * Setting animWaitTimer triggers MapRoomNode.update()'s native room entry path.
     */
    private boolean triggerMapNode(MapRoomNode node) throws ReflectiveOperationException {
        if (AbstractDungeon.dungeonMapScreen == null || AbstractDungeon.dungeonMapScreen.clicked) {
            return false;
        }
        if (mapAnimWaitField == null) {
            mapAnimWaitField = MapRoomNode.class.getDeclaredField("animWaitTimer");
            mapAnimWaitField.setAccessible(true);
        }
        float curTimer = mapAnimWaitField.getFloat(node);
        if (curTimer > 0f) return false;
        if (mapNodeSoundMethod == null) {
            mapNodeSoundMethod = MapRoomNode.class.getDeclaredMethod("playNodeSelectedSound");
            mapNodeSoundMethod.setAccessible(true);
        }
        mapNodeSoundMethod.invoke(node);
        // Consume a Winged Boots charge when flying to a non-connected next-row node.
        MapRoomNode cur = AbstractDungeon.currMapNode;
        if (AbstractDungeon.firstRoomChosen && cur != null && !cur.isConnectedTo(node)
                && AbstractDungeon.player != null && AbstractDungeon.player.hasRelic("WingedGreaves")) {
            AbstractRelic wings = AbstractDungeon.player.getRelic("WingedGreaves");
            if (wings != null && wings.counter > 0) {
                wings.counter--;
                if (wings.counter <= 0) {
                    wings.setCounter(-2);
                }
            }
        }
        AbstractDungeon.dungeonMapScreen.clicked = false;
        AbstractDungeon.dungeonMapScreen.clickTimer = 0f;
        AbstractDungeon.dungeonMapScreen.dismissable = true;
        if (!AbstractDungeon.firstRoomChosen) {
            AbstractDungeon.firstRoomChosen = true;
        }
        if (node.room instanceof EventRoom) {
            CardCrawlGame.mysteryMachine++;
        }
        mapAnimWaitField.setFloat(node, 0.25f);
        return true;
    }

    /**
     * Exact bytecode-verified DungeonMap Boss node entry when currMapNode is at row y == 14.
     */
    private boolean triggerBossNode() {
        MapRoomNode cur = AbstractDungeon.getCurrMapNode();
        if (cur != null) {
            cur.taken = true;
            for (MapEdge edge : cur.getEdges()) {
                if (edge != null) edge.markAsTaken();
            }
        }
        CardCrawlGame.music.fadeOutTempBGM();
        MapRoomNode bossNode = new MapRoomNode(-1, 15);
        bossNode.room = new MonsterRoomBoss();
        AbstractDungeon.nextRoom = bossNode;
        AbstractDungeon.nextRoomTransitionStart();
        return true;
    }

    /**
     * Exact bytecode-verified CardRewardScreen card acquisition without requiring mouse hover.
     */
    private boolean triggerCardRewardPick(CardRewardScreen scr, AbstractCard card)
            throws ReflectiveOperationException {
        SkipCardButton skip = Choices.read(CardRewardScreen.class, scr, "skipButton");
        if (skip != null) skip.hide();
        SingingBowlButton bowl = Choices.read(CardRewardScreen.class, scr, "bowlButton");
        if (bowl != null) bowl.hide();
        if (cardAcquireMethod == null) {
            cardAcquireMethod = CardRewardScreen.class.getDeclaredMethod("acquireCard", AbstractCard.class);
            cardAcquireMethod.setAccessible(true);
        }
        if (cardTakeRewardMethod == null) {
            cardTakeRewardMethod = CardRewardScreen.class.getDeclaredMethod("takeReward");
            cardTakeRewardMethod.setAccessible(true);
        }
        cardAcquireMethod.invoke(scr, card);
        cardTakeRewardMethod.invoke(scr);
        AbstractDungeon.closeCurrentScreen();
        return true;
    }

    /**
     * Exact bytecode-verified GridCardSelectScreen selection without requiring mouse hover.
     */
    private boolean triggerGridCardPick(GridCardSelectScreen scr, AbstractCard card)
            throws ReflectiveOperationException {
        int numCards = Choices.read(GridCardSelectScreen.class, scr, "numCards");
        if (!scr.selectedCards.contains(card)) {
            scr.selectedCards.add(card);
        }
        if (scr.selectedCards.size() >= Math.max(1, numCards)) {
            if (AbstractDungeon.overlayMenu != null && AbstractDungeon.overlayMenu.cancelButton != null) {
                AbstractDungeon.overlayMenu.cancelButton.hide();
            }
            scr.confirmScreenUp = false;
            AbstractDungeon.closeCurrentScreen();
        }
        return true;
    }

    boolean stepGridConfirm(BridgeClient bridge, String run, int version, String actor) {
        if (dryRun) return false;
        GridCardSelectScreen scr = AbstractDungeon.gridSelectScreen;
        if (scr == null || !scr.confirmScreenUp || scr.confirmButton == null
                || scr.confirmButton.isDisabled || scr.confirmButton.hb == null) {
            return false;
        }
        scr.confirmButton.hb.clicked = true;
        DebugLog.log("GRID_CONFIRM actor=" + actor + " v=" + version);
        if (bridge != null) {
            bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                    "grid-confirm", actor, "submitted", null, "确认网格选牌");
        }
        return true;
    }

    private boolean clickProceedButton() throws ReflectiveOperationException {
        if (AbstractDungeon.overlayMenu == null || AbstractDungeon.overlayMenu.proceedButton == null) {
            return false;
        }
        if (proceedHbField == null) {
            proceedHbField = ProceedButton.class.getDeclaredField("hb");
            proceedHbField.setAccessible(true);
        }
        Hitbox hb = (Hitbox) proceedHbField.get(AbstractDungeon.overlayMenu.proceedButton);
        if (hb == null) return false;
        hb.clicked = true;
        return true;
    }

    private CheckResult recordSubmitted(BridgeClient bridge, HudRenderer hud, String run, int version,
                                        String decisionId, int rev, String actor, CheckResult check) {
        ActionCatalog.Binding b = check.binding;
        pendingDecisionId = decisionId;
        pendingActionId = b.actionId;
        pendingStrategyRev = rev;
        pendingVersion = version;
        pendingActor = actor;
        lastNotice = "已执行(" + actor.toUpperCase() + "): " + b.label;
        DebugLog.log("SUBMITTED actor=" + actor + " key=" + check.decisionKey
                + " kind=" + b.kind + " sub=" + b.subKind + " label=" + b.label);
        if (hud != null) {
            hud.clear("已提交动作，等待结算…");
        }
        if (bridge != null) {
            bridge.reportAction(run, version, decisionId, rev,
                    b.actionId, actor, "submitted", null, b.label);
        }
        return new CheckResult(true, "submitted", b.label, check.decisionKey, b, check.topRanked);
    }

    String stepCombatHandSelect(BridgeClient bridge, String run, int version, String actor) {
        if (dryRun) return "unsupported";
        HandCardSelectScreen screen = AbstractDungeon.handCardSelectScreen;
        AbstractPlayer player = AbstractDungeon.player;
        if (screen == null || player == null || player.hand == null) return "unsupported";

        boolean anyNum = false;
        boolean forUpgrade = false;
        boolean forTransform = false;
        try {
            anyNum = (boolean) Choices.read(HandCardSelectScreen.class, screen, "anyNumber");
            forUpgrade = (boolean) Choices.read(HandCardSelectScreen.class, screen, "forUpgrade");
            forTransform = (boolean) Choices.read(HandCardSelectScreen.class, screen, "forTransform");
        } catch (ReflectiveOperationException ignored) {
            // Use defaults.
        }
        int needed = Math.max(0, screen.numCardsToSelect);
        boolean optionalPick = anyNum || screen.canPickZero;
        boolean canConfirmNow = screen.selectedCards.size() >= needed
                || (optionalPick && screen.button != null && !screen.button.isDisabled);

        if (screen.selectedCards.size() >= needed && needed > 0) {
            if (screen.button != null && !screen.button.isDisabled && screen.button.hb != null) {
                screen.button.hb.clicked = true;
                clearPlannedHandChoice();
                DebugLog.log("HAND_SELECT confirm actor=" + actor + " v=" + version);
                if (bridge != null) {
                    bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                            "hand-select-confirm", actor, "submitted", null, "确认战斗选牌");
                }
                return "done";
            }
            return "waiting";
        }

        AbstractCard matched = null;
        if (screen.numCardsToSelect == 1 && plannedHandCard != null
                && System.currentTimeMillis() <= plannedHandExpiryMs) {
            for (AbstractCard c : player.hand.group) {
                if (c == plannedHandCard && plannedHandUuid.equals(c.uuid.toString())) {
                    matched = c;
                    break;
                }
            }
        }
        if (matched == null) {
            String reasonLower = screen.selectionReason == null
                    ? "" : screen.selectionReason.toLowerCase(Locale.ROOT);
            boolean positivePick = forUpgrade
                    || (!forTransform && isPositiveSelectionHint(reasonLower));
            boolean isDiscardHint = reasonLower.contains("弃") || reasonLower.contains("discard");
            matched = pickBestHandSelectCard(player, positivePick, isDiscardHint, optionalPick);
        }
        if (matched == null) {
            if (canConfirmNow && screen.button != null && screen.button.hb != null) {
                screen.button.hb.clicked = true;
                clearPlannedHandChoice();
                DebugLog.log("HAND_SELECT confirm-optional actor=" + actor + " v=" + version);
                if (bridge != null) {
                    bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                            "hand-select-confirm", actor, "submitted", null, "确认战斗选牌");
                }
                return "done";
            }
            return "waiting";
        }

        try {
            if (handSelectMethod == null) {
                handSelectMethod = HandCardSelectScreen.class.getDeclaredMethod("selectHoveredCard");
                handSelectMethod.setAccessible(true);
            }
            screen.hoveredCard = matched;
            handSelectMethod.invoke(screen);
            lastNotice = "自动选择手牌: " + matched.name;
            DebugLog.log("HAND_SELECT picked=" + matched.name + " actor=" + actor);
            return "done";
        } catch (ReflectiveOperationException | RuntimeException err) {
            DebugLog.log("HAND_SELECT error=" + err);
            return "unsupported";
        }
    }

    String stepCombatGridSelect(BridgeClient bridge, String run, int version, String actor) {
        if (dryRun) return "unsupported";
        GridCardSelectScreen scr = AbstractDungeon.gridSelectScreen;
        if (scr == null || scr.targetGroup == null) return "waiting";
        if (scr.confirmScreenUp || scr.isJustForConfirming) {
            if (scr.confirmButton != null && !scr.confirmButton.isDisabled && scr.confirmButton.hb != null) {
                scr.confirmButton.hb.clicked = true;
                lastNotice = "确认战斗选牌";
                DebugLog.log("COMBAT_GRID confirm actor=" + actor + " v=" + version);
                return "done";
            }
            return "waiting";
        }
        try {
            int numCards = Math.max(1, (int) Choices.read(GridCardSelectScreen.class, scr, "numCards"));
            String tip = Choices.read(GridCardSelectScreen.class, scr, "tipMsg");
            String tipLower = tip == null ? "" : tip.toLowerCase(Locale.ROOT);
            boolean discardMode = scr.anyNumber || scr.forClarity
                    || tipLower.contains("弃") || tipLower.contains("discard");
            if (scr.anyNumber) {
                // Scry / optional discard: pick clear junk cards, then confirm.
                for (AbstractCard c : scr.targetGroup.group) {
                    if (c == null || scr.selectedCards.contains(c)) continue;
                    if (isJunkForScry(c)) {
                        scr.selectedCards.add(c);
                    }
                }
                if (scr.confirmButton != null && !scr.confirmButton.isDisabled && scr.confirmButton.hb != null) {
                    scr.confirmButton.hb.clicked = true;
                } else {
                    if (AbstractDungeon.overlayMenu != null && AbstractDungeon.overlayMenu.cancelButton != null) {
                        AbstractDungeon.overlayMenu.cancelButton.hide();
                    }
                    scr.confirmScreenUp = false;
                    AbstractDungeon.closeCurrentScreen();
                }
                lastNotice = "自动预见/选牌完成 (" + scr.selectedCards.size() + " 张)";
                DebugLog.log("COMBAT_GRID anyNumber picked=" + scr.selectedCards.size() + " actor=" + actor);
                if (bridge != null) {
                    bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                            "combat-grid-any", actor, "submitted", null, lastNotice);
                }
                return "done";
            }
            int targetCount = Math.min(numCards, scr.targetGroup.group.size());
            if (targetCount <= 0) {
                AbstractDungeon.closeCurrentScreen();
                return "done";
            }
            int energy = EnergyPanel.totalCount;
            while (scr.selectedCards.size() < targetCount) {
                AbstractCard best = null;
                int bestScore = Integer.MIN_VALUE;
                for (AbstractCard c : scr.targetGroup.group) {
                    if (c == null || scr.selectedCards.contains(c)) continue;
                    int score = discardMode
                            ? -scoreCombatPickCard(c, energy)
                            : scoreCombatPickCard(c, energy);
                    if (score > bestScore) {
                        bestScore = score;
                        best = c;
                    }
                }
                if (best == null) break;
                scr.selectedCards.add(best);
                lastNotice = "自动从牌堆选牌: " + best.name;
                DebugLog.log("COMBAT_GRID picked=" + best.name + " score=" + bestScore + " actor=" + actor);
            }
            if (AbstractDungeon.overlayMenu != null && AbstractDungeon.overlayMenu.cancelButton != null) {
                AbstractDungeon.overlayMenu.cancelButton.hide();
            }
            scr.confirmScreenUp = false;
            AbstractDungeon.closeCurrentScreen();
            if (bridge != null) {
                bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                        "combat-grid-pick", actor, "submitted", null, lastNotice);
            }
            return "done";
        } catch (ReflectiveOperationException | RuntimeException err) {
            DebugLog.log("COMBAT_GRID error=" + err);
            return "unsupported";
        }
    }

    String stepCombatCardReward(BridgeClient bridge, String run, int version, String actor) {
        if (dryRun) return "unsupported";
        CardRewardScreen scr = AbstractDungeon.cardRewardScreen;
        if (scr == null || scr.rewardGroup == null || scr.rewardGroup.isEmpty()) return "waiting";
        try {
            boolean codex = (boolean) Choices.read(CardRewardScreen.class, scr, "codex");
            boolean discovery = (boolean) Choices.read(CardRewardScreen.class, scr, "discovery");
            boolean chooseOne = (boolean) Choices.read(CardRewardScreen.class, scr, "chooseOne");
            int energy = EnergyPanel.totalCount;
            AbstractCard best = null;
            int bestScore = Integer.MIN_VALUE;
            for (AbstractCard c : scr.rewardGroup) {
                if (c == null) continue;
                int score = scoreCombatPickCard(c, energy);
                if (score > bestScore) {
                    bestScore = score;
                    best = c;
                }
            }
            if (best == null) return "waiting";
            SkipCardButton skip = Choices.read(CardRewardScreen.class, scr, "skipButton");
            if (skip != null) skip.hide();
            SingingBowlButton bowl = Choices.read(CardRewardScreen.class, scr, "bowlButton");
            if (bowl != null) bowl.hide();
            if (codex) {
                scr.codexCard = best;
            } else if (discovery) {
                scr.discoveryCard = best;
            } else if (chooseOne) {
                best.onChoseThisOption();
                AbstractDungeon.effectList.add(new ExhaustCardEffect(best));
            } else {
                if (cardAcquireMethod == null) {
                    cardAcquireMethod = CardRewardScreen.class.getDeclaredMethod("acquireCard", AbstractCard.class);
                    cardAcquireMethod.setAccessible(true);
                }
                cardAcquireMethod.invoke(scr, best);
            }
            if (cardTakeRewardMethod == null) {
                cardTakeRewardMethod = CardRewardScreen.class.getDeclaredMethod("takeReward");
                cardTakeRewardMethod.setAccessible(true);
            }
            cardTakeRewardMethod.invoke(scr);
            AbstractDungeon.closeCurrentScreen();
            lastNotice = "自动选择发现牌: " + best.name;
            DebugLog.log("COMBAT_DISCOVERY picked=" + best.name
                    + " mode=" + (codex ? "codex" : discovery ? "discovery" : chooseOne ? "chooseOne" : "reward")
                    + " actor=" + actor);
            if (bridge != null) {
                bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                        "combat-card-reward", actor, "submitted", null, lastNotice);
            }
            return "done";
        } catch (ReflectiveOperationException | RuntimeException err) {
            DebugLog.log("COMBAT_DISCOVERY error=" + err);
            return "unsupported";
        }
    }

    String stepFallbackNonCombatGrid(BridgeClient bridge, String run, int version, String actor) {
        if (dryRun) return "unsupported";
        GridCardSelectScreen scr = AbstractDungeon.gridSelectScreen;
        if (scr == null || scr.targetGroup == null || scr.targetGroup.group.isEmpty()) return "waiting";
        if (scr.confirmScreenUp || scr.isJustForConfirming) {
            return stepGridConfirm(bridge, run, version, actor) ? "done" : "waiting";
        }
        try {
            int numCards = Math.max(1, (int) Choices.read(GridCardSelectScreen.class, scr, "numCards"));
            String tip = Choices.read(GridCardSelectScreen.class, scr, "tipMsg");
            String tipLower = tip == null ? "" : tip.toLowerCase(Locale.ROOT);
            boolean sacrificeMode = tipLower.contains("献祭") || tipLower.contains("交出")
                    || tipLower.contains("移除") || tipLower.contains("offer")
                    || tipLower.contains("give") || tipLower.contains("purge");
            int targetCount = Math.min(numCards, scr.targetGroup.group.size());
            while (scr.selectedCards.size() < targetCount) {
                AbstractCard best = null;
                int bestScore = Integer.MIN_VALUE;
                for (AbstractCard c : scr.targetGroup.group) {
                    if (c == null || scr.selectedCards.contains(c)) continue;
                    int val = scoreCombatPickCard(c, 3);
                    int score = sacrificeMode ? -val : val;
                    if (score > bestScore) {
                        bestScore = score;
                        best = c;
                    }
                }
                if (best == null) break;
                scr.selectedCards.add(best);
                lastNotice = "自动选择牌组目标: " + best.name;
                DebugLog.log("FALLBACK_GRID picked=" + best.name + " sacrifice=" + sacrificeMode + " actor=" + actor);
            }
            if (AbstractDungeon.overlayMenu != null && AbstractDungeon.overlayMenu.cancelButton != null) {
                AbstractDungeon.overlayMenu.cancelButton.hide();
            }
            scr.confirmScreenUp = false;
            AbstractDungeon.closeCurrentScreen();
            if (bridge != null) {
                bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                        "noncombat-grid-fallback", actor, "submitted", null, lastNotice);
            }
            return "done";
        } catch (ReflectiveOperationException | RuntimeException err) {
            DebugLog.log("FALLBACK_GRID error=" + err);
            return "unsupported";
        }
    }

    private static boolean isPositiveSelectionHint(String reasonLower) {
        return reasonLower.contains("升级") || reasonLower.contains("强化")
                || reasonLower.contains("复制") || reasonLower.contains("保留")
                || reasonLower.contains("抽牌堆") || reasonLower.contains("牌堆顶")
                || reasonLower.contains("upgrade") || reasonLower.contains("copy")
                || reasonLower.contains("retain") || reasonLower.contains("top of")
                || reasonLower.contains("put on top") || reasonLower.contains("duplicate");
    }

    private static boolean isJunkForScry(AbstractCard c) {
        if (c == null) return false;
        if (c.type == AbstractCard.CardType.CURSE || c.type == AbstractCard.CardType.STATUS) return true;
        if (c.cardID != null && (c.cardID.startsWith("Strike_") || c.cardID.startsWith("Defend_"))
                && c.timesUpgraded == 0) {
            return true;
        }
        return false;
    }

    private static AbstractCard pickBestHandSelectCard(AbstractPlayer player, boolean positivePick,
                                                       boolean isDiscardHint, boolean optionalPick) {
        AbstractCard best = null;
        int bestScore = Integer.MIN_VALUE;
        int energy = EnergyPanel.totalCount;
        for (AbstractCard c : player.hand.group) {
            if (c == null) continue;
            int val = scoreCombatPickCard(c, energy);
            int score;
            if (positivePick) {
                score = val + (c.canUpgrade() ? 12 : 0);
            } else {
                score = -val;
                if (isDiscardHint && ("Reflex".equals(c.cardID) || "Tactician".equals(c.cardID))) {
                    score += 120;
                }
                if (optionalPick && val > 25) {
                    continue; // Don't discard/exhaust good playable cards when selection is optional.
                }
            }
            if (score > bestScore) {
                bestScore = score;
                best = c;
            }
        }
        return best;
    }

    private static int scoreCombatPickCard(AbstractCard c, int energy) {
        if (c == null) return -1000;
        if (c.type == AbstractCard.CardType.CURSE) return -100;
        if (c.type == AbstractCard.CardType.STATUS) {
            return "Slimed".equals(c.cardID) ? -60 : -90;
        }
        int score = 30;
        if (c.rarity == AbstractCard.CardRarity.RARE) score += 28;
        else if (c.rarity == AbstractCard.CardRarity.UNCOMMON) score += 16;
        else if (c.rarity == AbstractCard.CardRarity.COMMON) score += 6;
        else if (c.rarity == AbstractCard.CardRarity.BASIC) score -= 12;
        if (c.type == AbstractCard.CardType.POWER) score += 18;
        if (c.timesUpgraded > 0) score += 10;
        if (c.cardID != null && (c.cardID.startsWith("Strike_") || c.cardID.startsWith("Defend_"))) {
            score -= 18;
        }
        int cost = c.freeToPlayOnce ? 0 : c.costForTurn;
        if (cost >= 0 && cost <= energy) {
            score += 24;
            if (cost == 0) score += 8;
        } else if (cost == -1 && energy > 0) {
            score += 18;
        } else if (cost > energy) {
            score -= 10;
        }
        if (c.baseDamage > 0) score += Math.min(20, c.baseDamage / 2);
        if (c.baseBlock > 0) score += Math.min(18, c.baseBlock / 2);
        return score;
    }

    private void capturePlannedHandChoice(AbstractPlayer player, AbstractCard playedCard, JsonObject topRanked) {
        if (topRanked == null || !topRanked.has("preview") || !topRanked.get("preview").isJsonObject()) {
            return;
        }
        JsonObject preview = topRanked.getAsJsonObject("preview");
        if (!preview.has("choice_slot") || preview.get("choice_slot").isJsonNull()) return;
        int choiceSlot = preview.get("choice_slot").getAsInt();
        int idx = choiceSlot - 1;
        if (idx < 0 || idx >= player.hand.group.size()) return;
        AbstractCard target = player.hand.group.get(idx);
        if (target == null || target == playedCard) return;
        plannedHandCard = target;
        plannedHandUuid = target.uuid.toString();
        plannedHandExpiryMs = System.currentTimeMillis() + 8000L;
    }

    private static String str(JsonObject obj, String key) {
        return obj.has(key) && !obj.get(key).isJsonNull() ? obj.get(key).getAsString() : "";
    }
}
