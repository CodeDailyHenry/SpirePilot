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
import com.megacrit.cardcrawl.relics.AbstractRelic;
import com.megacrit.cardcrawl.rewards.RewardItem;
import com.megacrit.cardcrawl.screens.CardRewardScreen;
import com.megacrit.cardcrawl.screens.select.BossRelicSelectScreen;
import com.megacrit.cardcrawl.screens.select.GridCardSelectScreen;
import com.megacrit.cardcrawl.screens.select.HandCardSelectScreen;
import com.megacrit.cardcrawl.shop.ShopScreen;
import com.megacrit.cardcrawl.ui.buttons.ProceedButton;
import com.megacrit.cardcrawl.ui.buttons.SingingBowlButton;
import com.megacrit.cardcrawl.ui.buttons.SkipCardButton;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * Single-step verified game action executor (F9 / F10 / F11 / dry-run).
 * Enforces strict idempotency (at most 1 action per decision_id@strategy_rev),
 * live object validation, potion destruction, combat HandCardSelectScreen,
 * Act I non-combat screens (reward, card reward, boss relic, chest, shop,
 * campfire, event, grid confirm, map route, proceed), and zero synthetic coordinates.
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
    private Method shopPurchaseCardMethod;
    private Method shopPurchasePurgeMethod;
    private Method bossObtainMethod;
    private Method bossSkipMethod;

    boolean isDryRun() {
        return dryRun;
    }

    void setDryRun(boolean dryRun) {
        this.dryRun = dryRun;
    }

    void toggleDryRun() {
        this.dryRun = !this.dryRun;
        this.lastNotice = dryRun ? "已切换演练模式（仅记录不执行）" : "已切换执行模式（F9/F10/F11）";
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
            bridge.reportAction(run, pendingVersion, pendingDecisionId, pendingStrategyRev,
                    pendingActionId, pendingActor, "observed", newVersion, "局面已推进至新版本");
            pendingDecisionId = "";
            pendingActionId = "";
            pendingActor = "";
        }
    }

    CheckResult validate(ActionCatalog catalog, JsonObject response, int expectedStrategyRev,
                         boolean liveReady, boolean allowExtendedKinds) {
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
        if (key.equals(consumedKey)) {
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
        CheckResult check = validate(catalog, response, expectedStrategyRev, liveReady, allowChoice);
        String decisionId = catalog != null ? catalog.decisionId() : "";
        if (!check.allowed) {
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        check.binding != null ? check.binding.actionId : "",
                        actor, "rejected", null, check.reason);
            }
            return check;
        }
        consumedKey = check.decisionKey;
        lastNotice = "演练记录: " + check.binding.label;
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
            CheckResult dry = executeDryRun(
                    bridge, run, version, catalog, response, expectedStrategyRev, liveReady, actor, false);
            if (hud != null && dry.allowed) {
                hud.clear("演练记录: " + dry.binding.label);
            }
            return dry;
        }
        CheckResult check = validate(catalog, response, expectedStrategyRev, liveReady, false);
        String decisionId = catalog != null ? catalog.decisionId() : "";
        if (!check.allowed) {
            lastNotice = "拒绝执行: " + check.reason;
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

    /**
     * Execute one verified non-combat decision (combat_reward, card_reward, boss_relic,
     * chest, proceed, shop, campfire, event/neow, grid card selection, map route).
     */
    CheckResult executeLiveChoiceStep(BridgeClient bridge, HudRenderer hud, String run, int version,
                                      ActionCatalog catalog, JsonObject response,
                                      int expectedStrategyRev, boolean liveReady, String actor) {
        if (dryRun) {
            CheckResult dry = executeDryRun(
                    bridge, run, version, catalog, response, expectedStrategyRev, liveReady, actor, true);
            if (hud != null && dry.allowed) {
                hud.clear("演练记录: " + dry.binding.label);
            }
            return dry;
        }
        CheckResult check = validate(catalog, response, expectedStrategyRev, liveReady, true);
        String decisionId = catalog != null ? catalog.decisionId() : "";
        if (!check.allowed) {
            lastNotice = "拒绝执行: " + check.reason;
            if (bridge != null) {
                bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                        check.binding != null ? check.binding.actionId : "",
                        actor, "rejected", null, check.reason);
            }
            return check;
        }
        ActionCatalog.Binding b = check.binding;
        if (!b.isStillValid()) {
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
                return new CheckResult(false, "rejected", "choice_dispatch_failed",
                        check.decisionKey, b, check.topRanked);
            }
        } catch (ReflectiveOperationException | RuntimeException err) {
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
            if (AbstractDungeon.dungeonMapScreen == null || AbstractDungeon.dungeonMapScreen.clicked) {
                return false;
            }
            b.mapNode.hb.clicked = true;
            return true;
        }
        String sub = b.subKind;
        if ("reward_item".equals(sub) && b.rewardItem != null) {
            if (b.rewardItem.type == RewardItem.RewardType.CARD) {
                Choices.markCardRewardHandled(b.rewardItem);
            }
            b.rewardItem.hb.clicked = true;
            return true;
        }
        if ("card_reward".equals(sub) && b.card != null) {
            b.card.hb.clicked = true;
            return true;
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
                return true;
            }
            return false;
        }
        if ("boss_relic".equals(sub) && b.bossRelic != null && AbstractDungeon.bossRelicScreen != null) {
            if (bossObtainMethod == null) {
                bossObtainMethod = BossRelicSelectScreen.class.getDeclaredMethod("relicObtainLogic", AbstractRelic.class);
                bossObtainMethod.setAccessible(true);
            }
            bossObtainMethod.invoke(AbstractDungeon.bossRelicScreen, b.bossRelic);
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
            AbstractDungeon.shopScreen.open();
            return true;
        }
        if ("proceed".equals(sub)) {
            return clickProceedButton();
        }
        if ("campfire".equals(sub) && b.campfireOption != null) {
            b.campfireOption.useOption();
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
            AbstractDungeon.overlayMenu.cancelButton.hb.clicked = true;
            return true;
        }
        if ("grid_card".equals(sub) && b.card != null) {
            b.card.hb.clicked = true;
            return true;
        }
        return false;
    }

    /**
     * Confirm GridCardSelectScreen once the preview confirmScreenUp is showing.
     */
    boolean stepGridConfirm(BridgeClient bridge, String run, int version, String actor) {
        if (dryRun) return false;
        GridCardSelectScreen scr = AbstractDungeon.gridSelectScreen;
        if (scr == null || !scr.confirmScreenUp || scr.confirmButton == null
                || scr.confirmButton.isDisabled || scr.confirmButton.hb == null) {
            return false;
        }
        scr.confirmButton.hb.clicked = true;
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
        lastNotice = "已执行: " + b.label;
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
        if (screen == null || player == null) return "unsupported";

        if (screen.selectedCards.size() >= screen.numCardsToSelect) {
            if (screen.button != null && !screen.button.isDisabled && screen.button.hb != null) {
                screen.button.hb.clicked = true;
                clearPlannedHandChoice();
                if (bridge != null) {
                    bridge.reportAction(run, version, pendingDecisionId, pendingStrategyRev,
                            "hand-select-confirm", actor, "submitted", null, "确认战斗选牌");
                }
                return "done";
            }
            return "waiting";
        }

        if (screen.numCardsToSelect != 1 || plannedHandCard == null
                || System.currentTimeMillis() > plannedHandExpiryMs) {
            return "unsupported";
        }
        AbstractCard matched = null;
        for (AbstractCard c : player.hand.group) {
            if (c == plannedHandCard && plannedHandUuid.equals(c.uuid.toString())) {
                matched = c;
                break;
            }
        }
        if (matched == null) return "unsupported";

        try {
            if (handSelectMethod == null) {
                handSelectMethod = HandCardSelectScreen.class.getDeclaredMethod("selectHoveredCard");
                handSelectMethod.setAccessible(true);
            }
            screen.hoveredCard = matched;
            handSelectMethod.invoke(screen);
            return "done";
        } catch (ReflectiveOperationException | RuntimeException err) {
            return "unsupported";
        }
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
