package spirepilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.actions.GameActionManager;
import com.megacrit.cardcrawl.cards.CardQueueItem;
import com.megacrit.cardcrawl.characters.AbstractPlayer;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;

/**
 * Single-step verified game action executor (F9 / dry-run).
 * Enforces strict idempotency (at most 1 action per decision_id@strategy_rev),
 * live object validation, and zero synthetic mouse coordinates.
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

    boolean isDryRun() {
        return dryRun;
    }

    void setDryRun(boolean dryRun) {
        this.dryRun = dryRun;
    }

    void toggleDryRun() {
        this.dryRun = !this.dryRun;
        this.lastNotice = dryRun ? "已切换演练模式（仅记录不执行）" : "已切换单步执行模式（F9 生效）";
    }

    String lastNotice() {
        return lastNotice;
    }

    void resetForInvalidation() {
        // Keep consumedKey so a duplicate response for an already executed decision is never re-run.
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
        boolean supported = "PLAY_CARD".equals(binding.kind) || "END_TURN".equals(binding.kind);
        if (!supported && allowExtendedKinds) {
            supported = "USE_POTION".equals(binding.kind)
                    || "CHOOSE_OPTION".equals(binding.kind)
                    || "CHOOSE_ROUTE".equals(binding.kind);
        }
        if (!supported) {
            return new CheckResult(false, "rejected", "unsupported_kind:" + binding.kind, key, binding, top);
        }
        return new CheckResult(true, "ok", "verified", key, binding, top);
    }

    /**
     * Headless dry-run entry point used by automated Probe verification and dry-run testing.
     */
    CheckResult executeDryRun(BridgeClient bridge, String run, int version,
                              ActionCatalog catalog, JsonObject response,
                              int expectedStrategyRev, boolean liveReady, String actor) {
        CheckResult check = validate(catalog, response, expectedStrategyRev, liveReady, false);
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

    /**
     * Execute one verified combat step on the game main thread.
     * Always clears stale recommendation immediately after submission.
     */
    CheckResult executeLiveCombatStep(BridgeClient bridge, HudRenderer hud, String run, int version,
                                      ActionCatalog catalog, JsonObject response,
                                      int expectedStrategyRev, boolean liveReady, String actor) {
        if (dryRun) {
            CheckResult dry = executeDryRun(
                    bridge, run, version, catalog, response, expectedStrategyRev, liveReady, actor);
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

        // Lock this decision BEFORE dispatching to game APIs to prevent any re-entry double execution.
        consumedKey = check.decisionKey;
        ActionCatalog.Binding b = check.binding;
        if ("PLAY_CARD".equals(b.kind)) {
            b.card.unhover();
            if (b.monster != null && player.hasPower("Surrounded")) {
                player.flipHorizontal = b.monster.drawX < player.drawX;
            }
            manager.cardQueue.add(new CardQueueItem(b.card, b.monster));
        } else if ("END_TURN".equals(b.kind)) {
            AbstractDungeon.overlayMenu.endTurnButton.disable(true);
        } else {
            return new CheckResult(false, "rejected", "unsupported_kind", check.decisionKey, b, check.topRanked);
        }

        pendingDecisionId = decisionId;
        pendingActionId = b.actionId;
        pendingStrategyRev = expectedStrategyRev;
        pendingVersion = version;
        pendingActor = actor;
        lastNotice = "已执行: " + b.label;
        if (hud != null) {
            hud.clear("已提交动作，等待结算…");
        }
        if (bridge != null) {
            bridge.reportAction(run, version, decisionId, expectedStrategyRev,
                    b.actionId, actor, "submitted", null, b.label);
        }
        return new CheckResult(true, "submitted", b.label, check.decisionKey, b, check.topRanked);
    }

    private static String str(JsonObject obj, String key) {
        return obj.has(key) && !obj.get(key).isJsonNull() ? obj.get(key).getAsString() : "";
    }
}
