package spirepilot;

import com.badlogic.gdx.Gdx;
import com.badlogic.gdx.Input;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.helpers.input.InputHelper;

/**
 * F10 single-combat auto driver.
 * Always reuses ActionExecutor one step at a time, NEVER queues multi-step sequences,
 * yields immediately on any manual input, disconnect, unsupported screen, combat end,
 * or lack-of-progress timeout, and requires explicit F10 re-activation after stopping.
 */
final class AutoDriver {
    private static final long DEFAULT_STEP_DELAY_MS = 350L;
    private static final long STUCK_TIMEOUT_MS = 8000L;
    private static final long UNCONFIRMED_ACTION_TIMEOUT_MS = 4500L;

    private final long stepDelayMs;
    private boolean enabled = false;
    private String stopReason = "";
    private long lastStepMs = 0L;
    private long lastProgressMs = 0L;
    private long lastSubmitMs = 0L;
    private int lastSeenVersion = -1;
    private boolean waitingVersionChange = false;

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

    String stopReason() {
        return stopReason;
    }

    void toggle(long nowMs, boolean inCombat) {
        if (enabled) {
            stop("玩家手动关闭 F10 自动战斗");
            return;
        }
        if (!inCombat) {
            stop("当前不在战斗中，无法开启 F10 战斗自动运行");
            return;
        }
        enabled = true;
        stopReason = "";
        lastProgressMs = nowMs;
        lastStepMs = 0L;
        lastSubmitMs = 0L;
        waitingVersionChange = false;
    }

    void stop(String reason) {
        if (enabled || (reason != null && !reason.isEmpty())) {
            enabled = false;
            stopReason = reason == null ? "" : reason;
            waitingVersionChange = false;
        }
    }

    void noteProgress(int version, long nowMs) {
        if (version != lastSeenVersion) {
            lastSeenVersion = version;
            lastProgressMs = nowMs;
            waitingVersionChange = false;
        }
    }

    boolean detectManualInput() {
        if (InputHelper.justClickedLeft || InputHelper.justClickedRight) {
            return true;
        }
        if (Gdx.input == null) return false;
        if (Gdx.input.justTouched()) {
            return true;
        }
        if (Gdx.input.isKeyJustPressed(Input.Keys.ESCAPE)
                || Gdx.input.isKeyJustPressed(Input.Keys.E)) {
            return true;
        }
        for (int k = Input.Keys.NUM_1; k <= Input.Keys.NUM_9; k++) {
            if (Gdx.input.isKeyJustPressed(k)) return true;
        }
        return false;
    }

    void onManualInput() {
        if (enabled) stop("检测到手动操作，已交还控制权");
    }

    void onCombatEnded() {
        if (enabled) stop("战斗已结束，已停在奖励页");
    }

    void onDisconnected() {
        if (enabled) stop("与本地决策服务断连，已暂停自动运行");
    }

    boolean checkTimeout(long nowMs) {
        if (!enabled) return false;
        if (waitingVersionChange && lastSubmitMs > 0L
                && nowMs - lastSubmitMs > UNCONFIRMED_ACTION_TIMEOUT_MS) {
            stop("动作未观察到局面变化，已暂停防重复");
            return true;
        }
        if (lastProgressMs > 0L && nowMs - lastProgressMs > STUCK_TIMEOUT_MS) {
            stop("长时间无进展，已自动暂停");
            return true;
        }
        return false;
    }

    boolean canDispatchStep(long nowMs) {
        if (!enabled || waitingVersionChange) return false;
        return lastStepMs == 0L || (nowMs - lastStepMs) >= stepDelayMs;
    }

    /**
     * Evaluate whether a live or headless combat decision should be executed right now.
     * Stops immediately on unsupported/no_advice/not_executable decisions.
     */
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
            stop("局面不支持自动执行: " + why);
            return new ActionExecutor.CheckResult(false, "stopped", stopReason, "", null, null);
        }
        ActionExecutor.CheckResult res = dryRunHeadless
                ? executor.executeDryRun(bridge, run, version, catalog, response, expectedStrategyRev, true, "f10")
                : executor.executeLiveCombatStep(bridge, hud, run, version, catalog, response,
                        expectedStrategyRev, true, "f10");
        if (res.allowed) {
            lastStepMs = nowMs;
            lastSubmitMs = nowMs;
            lastProgressMs = nowMs;
            waitingVersionChange = true;
            return res;
        }
        if ("not_executable".equals(res.reason) || res.reason.startsWith("unsupported_kind")) {
            stop("当前首步不可自动执行: " + res.reason);
        }
        return res;
    }

    void stepHandSelect(ActionExecutor executor, BridgeClient bridge, String run, int version, long nowMs) {
        if (!enabled) return;
        if (checkTimeout(nowMs)) return;
        if (lastStepMs > 0L && nowMs - lastStepMs < stepDelayMs) return;
        String outcome = executor.stepCombatHandSelect(bridge, run, version, "f10");
        if ("done".equals(outcome)) {
            lastStepMs = nowMs;
            lastProgressMs = nowMs;
        } else if ("unsupported".equals(outcome)) {
            stop("遇到未计划的选牌窗口，已交还控制权");
        }
    }
}
