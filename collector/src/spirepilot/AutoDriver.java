package spirepilot;

import com.badlogic.gdx.Gdx;
import com.badlogic.gdx.Input;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.helpers.input.InputHelper;

/**
 * F10 single-combat auto driver + F11 full-act auto driver.
 * Always reuses ActionExecutor one step at a time, NEVER queues multi-step sequences,
 * distinguishes genuine unconfirmed clicks (4.5s) from long enemy turns / animations (25s),
 * refuses fake auto-dryrun with a clear message, and yields immediately on manual input.
 */
final class AutoDriver {
    private static final long DEFAULT_STEP_DELAY_MS = 350L;
    private static final long BUSY_TIMEOUT_MS = 25000L;
    private static final long IDLE_STUCK_TIMEOUT_MS = 12000L;
    private static final long UNCONFIRMED_ACTION_TIMEOUT_MS = 4500L;

    private final long stepDelayMs;
    private boolean enabled = false;
    private boolean fullRunMode = false;
    private int startAct = 1;
    private String stopReason = "";
    private String outcomeCategory = "";
    private long lastStepMs = 0L;
    private long lastProgressMs = 0L;
    private long lastSubmitMs = 0L;
    private int lastSeenVersion = -1;
    private boolean waitingVersionChange = false;
    private boolean observedBusyAfterSubmit = false;

    AutoDriver() {
        this(resolveDelayMs());
    }

    AutoDriver(long stepDelayMs) {
        this.stepDelayMs = Math.max(0L, stepDelayMs);
    }

    private static long resolveDelayMs() {
        String raw = System.getProperty("spirepilot.autoDelayMs");
        if (raw != null && !raw.isEmpty()) {
            try {
                return Math.max(50L, Long.parseLong(raw));
            } catch (NumberFormatException ignored) {
                // Fall back to default.
            }
        }
        return DEFAULT_STEP_DELAY_MS;
    }

    boolean isEnabled() {
        return enabled;
    }

    boolean isFullRunMode() {
        return enabled && fullRunMode;
    }

    String stopReason() {
        return stopReason;
    }

    String outcomeCategory() {
        return outcomeCategory;
    }

    void toggle(long nowMs, boolean inCombat) {
        toggle(nowMs, inCombat, false);
    }

    void toggle(long nowMs, boolean inCombat, boolean isDryRun) {
        if (enabled && !fullRunMode) {
            stop("玩家手动关闭 F10 自动战斗", "human_takeover");
            return;
        }
        if (isDryRun) {
            stop("当前在 F7 演练模式（不会操作游戏），请先按 F7 关闭演练", "dry_run_active");
            return;
        }
        if (!inCombat) {
            stop("当前不在战斗中，无法开启 F10 战斗自动运行", "not_in_combat");
            return;
        }
        enabled = true;
        fullRunMode = false;
        stopReason = "";
        outcomeCategory = "";
        lastProgressMs = nowMs;
        lastStepMs = 0L;
        lastSubmitMs = 0L;
        waitingVersionChange = false;
        observedBusyAfterSubmit = false;
        DebugLog.log("AUTO START mode=F10");
    }

    void toggleFullRun(long nowMs, int currentAct) {
        toggleFullRun(nowMs, currentAct, false);
    }

    void toggleFullRun(long nowMs, int currentAct, boolean isDryRun) {
        if (enabled && fullRunMode) {
            stop("玩家手动关闭 F11 自动爬塔", "human_takeover");
            return;
        }
        if (isDryRun) {
            stop("当前在 F7 演练模式（不会操作游戏），请先按 F7 关闭演练", "dry_run_active");
            return;
        }
        enabled = true;
        fullRunMode = true;
        startAct = currentAct;
        stopReason = "";
        outcomeCategory = "";
        lastProgressMs = nowMs;
        lastStepMs = 0L;
        lastSubmitMs = 0L;
        waitingVersionChange = false;
        observedBusyAfterSubmit = false;
        DebugLog.log("AUTO START mode=F11 act=" + currentAct);
    }

    void stop(String reason) {
        stop(reason, "stopped");
    }

    void stop(String reason, String category) {
        if (enabled || (reason != null && !reason.isEmpty())) {
            boolean wasEnabled = enabled;
            enabled = false;
            fullRunMode = false;
            stopReason = reason == null ? "" : reason;
            outcomeCategory = category == null ? "" : category;
            waitingVersionChange = false;
            observedBusyAfterSubmit = false;
            if (wasEnabled || !stopReason.isEmpty()) {
                DebugLog.log("AUTO STOP category=" + outcomeCategory + " reason=" + stopReason);
            }
        }
    }

    void noteProgress(int version, long nowMs) {
        if (version != lastSeenVersion) {
            lastSeenVersion = version;
            lastProgressMs = nowMs;
            waitingVersionChange = false;
            observedBusyAfterSubmit = false;
        }
    }

    void onBusyTransition(long nowMs) {
        if (enabled && waitingVersionChange && !observedBusyAfterSubmit) {
            observedBusyAfterSubmit = true;
            lastProgressMs = nowMs;
            DebugLog.log("AUTO BUSY_OBSERVED action accepted by game");
        }
    }

    String detectManualInputReason() {
        if (InputHelper.justClickedLeft) return "leftClick";
        if (InputHelper.justClickedRight) return "rightClick";
        if (Gdx.input == null) return null;
        if (Gdx.input.justTouched()) return "justTouched";
        if (Gdx.input.isKeyJustPressed(Input.Keys.ESCAPE)) return "ESC";
        if (Gdx.input.isKeyJustPressed(Input.Keys.E)) return "E";
        for (int k = Input.Keys.NUM_1; k <= Input.Keys.NUM_9; k++) {
            if (Gdx.input.isKeyJustPressed(k)) return "NUM_" + (k - Input.Keys.NUM_0);
        }
        return null;
    }

    boolean detectManualInput() {
        return detectManualInputReason() != null;
    }

    void onManualInput() {
        onManualInput("");
    }

    void onManualInput(String source) {
        if (enabled) {
            DebugLog.log("MANUAL_INPUT source=" + source);
            stop("检测到手动操作，已交还控制权", "human_takeover");
        }
    }

    void onCombatEnded() {
        if (enabled && !fullRunMode) {
            stop("战斗已结束，已停在奖励页", "combat_ended");
        }
    }

    void onPlayerDied() {
        if (enabled) stop("角色已阵亡，自动流程停止", "died");
    }

    void onActChanged(int currentAct) {
        if (enabled && fullRunMode && currentAct > startAct) {
            DebugLog.log("AUTO ACT_ADVANCED " + startAct + " -> " + currentAct);
            startAct = currentAct;
            lastProgressMs = System.currentTimeMillis();
        }
    }

    void onDisconnected() {
        if (enabled) stop("与本地决策服务断连，已暂停自动运行", "disconnected");
    }

    boolean checkTimeout(long nowMs) {
        if (!enabled) return false;
        if (waitingVersionChange && !observedBusyAfterSubmit && lastSubmitMs > 0L
                && nowMs - lastSubmitMs > UNCONFIRMED_ACTION_TIMEOUT_MS) {
            stop("动作未观察到局面变化，已暂停防重复", "no_progress");
            return true;
        }
        long limit = observedBusyAfterSubmit ? BUSY_TIMEOUT_MS : IDLE_STUCK_TIMEOUT_MS;
        if (lastProgressMs > 0L && nowMs - lastProgressMs > limit) {
            stop("长时间无进展，已自动暂停", "no_progress");
            return true;
        }
        return false;
    }

    boolean canDispatchStep(long nowMs) {
        if (!enabled || waitingVersionChange) return false;
        return lastStepMs == 0L || (nowMs - lastStepMs) >= stepDelayMs;
    }

    ActionExecutor.CheckResult stepCombat(ActionExecutor executor, BridgeClient bridge, HudRenderer hud,
                                          String run, int version, ActionCatalog catalog,
                                          JsonObject response, int expectedStrategyRev,
                                          boolean liveReady, boolean dryRunHeadless, long nowMs) {
        if (!enabled) {
            return new ActionExecutor.CheckResult(false, "idle", "auto_disabled", "", null, null);
        }
        if (checkTimeout(nowMs)) {
            return new ActionExecutor.CheckResult(false, "stopped", stopReason, "", null, null);
        }
        if (!liveReady || catalog == null || response == null) {
            return new ActionExecutor.CheckResult(false, "waiting", "waiting_decision", "", null, null);
        }
        if (!canDispatchStep(nowMs)) {
            return new ActionExecutor.CheckResult(false, "waiting", "pacing_delay", "", null, null);
        }
        String status = response.has("status") ? response.get("status").getAsString() : "";
        if ("unsupported".equals(status) || "no_advice".equals(status)) {
            String why = response.has("reason") ? response.get("reason").getAsString() : status;
            stop("局面不支持自动执行: " + why, "unsupported");
            return new ActionExecutor.CheckResult(false, "stopped", stopReason, "", null, null);
        }
        String actor = fullRunMode ? "f11" : "f10";
        ActionExecutor.CheckResult res = dryRunHeadless
                ? executor.executeDryRun(bridge, run, version, catalog, response, expectedStrategyRev, true, actor)
                : executor.executeLiveCombatStep(bridge, hud, run, version, catalog, response,
                        expectedStrategyRev, true, actor);
        if (res.allowed) {
            lastStepMs = nowMs;
            lastSubmitMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = true;
            observedBusyAfterSubmit = false;
            return res;
        }
        if ("not_executable".equals(res.reason) || res.reason.startsWith("unsupported_kind")) {
            stop("当前首步不可自动执行: " + res.reason, "unsupported");
        }
        return res;
    }

    ActionExecutor.CheckResult stepChoice(ActionExecutor executor, BridgeClient bridge, HudRenderer hud,
                                          String run, int version, ActionCatalog catalog,
                                          JsonObject response, int expectedStrategyRev,
                                          boolean liveReady, long nowMs) {
        if (!isFullRunMode()) {
            return new ActionExecutor.CheckResult(false, "idle", "full_run_disabled", "", null, null);
        }
        if (checkTimeout(nowMs)) {
            return new ActionExecutor.CheckResult(false, "stopped", stopReason, "", null, null);
        }
        if (!liveReady || catalog == null || response == null) {
            return new ActionExecutor.CheckResult(false, "waiting", "waiting_decision", "", null, null);
        }
        if (!canDispatchStep(nowMs)) {
            return new ActionExecutor.CheckResult(false, "waiting", "pacing_delay", "", null, null);
        }
        String status = response.has("status") ? response.get("status").getAsString() : "";
        if ("unsupported".equals(status) || "no_advice".equals(status)) {
            String why = response.has("reason") ? response.get("reason").getAsString() : status;
            stop("非战斗界面暂不支持自动执行: " + why, "unsupported");
            return new ActionExecutor.CheckResult(false, "stopped", stopReason, "", null, null);
        }
        ActionExecutor.CheckResult res = executor.executeLiveChoiceStep(
                bridge, hud, run, version, catalog, response, expectedStrategyRev, true, "f11");
        if (res.allowed) {
            lastStepMs = nowMs;
            lastSubmitMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = true;
            observedBusyAfterSubmit = false;
            return res;
        }
        if ("not_executable".equals(res.reason) || res.reason.startsWith("unsupported_kind")
                || "choice_dispatch_failed".equals(res.reason) || "dispatch_error".equals(res.reason)) {
            stop("非战斗选择暂停: " + res.reason, "unsupported");
        }
        return res;
    }

    void stepHandSelect(ActionExecutor executor, BridgeClient bridge, String run, int version, long nowMs) {
        if (!enabled) return;
        if (checkTimeout(nowMs)) return;
        if (lastStepMs > 0L && nowMs - lastStepMs < stepDelayMs) return;
        String outcome = executor.stepCombatHandSelect(bridge, run, version, fullRunMode ? "f11" : "f10");
        if ("done".equals(outcome)) {
            lastStepMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = false;
            observedBusyAfterSubmit = false;
        } else if ("unsupported".equals(outcome)) {
            stop("遇到无法处理的手牌选择窗口，已交还控制权", "unsupported");
        }
    }

    void stepCombatGrid(ActionExecutor executor, BridgeClient bridge, String run, int version, long nowMs) {
        if (!enabled) return;
        if (checkTimeout(nowMs)) return;
        if (lastStepMs > 0L && nowMs - lastStepMs < stepDelayMs) return;
        String outcome = executor.stepCombatGridSelect(bridge, run, version, fullRunMode ? "f11" : "f10");
        if ("done".equals(outcome)) {
            lastStepMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = false;
            observedBusyAfterSubmit = false;
        } else if ("unsupported".equals(outcome)) {
            stop("遇到无法处理的战斗选牌窗口，已交还控制权", "unsupported");
        }
    }

    void stepCombatCardReward(ActionExecutor executor, BridgeClient bridge, String run, int version, long nowMs) {
        if (!enabled) return;
        if (checkTimeout(nowMs)) return;
        if (lastStepMs > 0L && nowMs - lastStepMs < stepDelayMs) return;
        String outcome = executor.stepCombatCardReward(bridge, run, version, fullRunMode ? "f11" : "f10");
        if ("done".equals(outcome)) {
            lastStepMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = false;
            observedBusyAfterSubmit = false;
        } else if ("unsupported".equals(outcome)) {
            stop("遇到无法处理的战斗发现窗口，已交还控制权", "unsupported");
        }
    }

    void stepGridConfirm(ActionExecutor executor, BridgeClient bridge, String run, int version, long nowMs) {
        if (!isFullRunMode()) return;
        if (checkTimeout(nowMs)) return;
        if (lastStepMs > 0L && nowMs - lastStepMs < stepDelayMs) return;
        if (executor.stepGridConfirm(bridge, run, version, "f11")) {
            lastStepMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = false;
            observedBusyAfterSubmit = false;
        }
    }

    void stepFallbackNonCombatGrid(ActionExecutor executor, BridgeClient bridge, String run, int version, long nowMs) {
        if (!isFullRunMode()) return;
        if (checkTimeout(nowMs)) return;
        if (lastStepMs > 0L && nowMs - lastStepMs < stepDelayMs) return;
        String outcome = executor.stepFallbackNonCombatGrid(bridge, run, version, "f11");
        if ("done".equals(outcome)) {
            lastStepMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = false;
            observedBusyAfterSubmit = false;
        }
    }
}
