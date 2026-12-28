package spirepilot;

import basemod.interfaces.PostRenderSubscriber;
import com.badlogic.gdx.Gdx;
import com.badlogic.gdx.graphics.Color;
import com.badlogic.gdx.graphics.g2d.SpriteBatch;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.megacrit.cardcrawl.core.CardCrawlGame;
import com.megacrit.cardcrawl.core.Settings;
import com.megacrit.cardcrawl.dungeons.AbstractDungeon;
import com.megacrit.cardcrawl.helpers.FontHelper;
import com.megacrit.cardcrawl.helpers.Hitbox;
import com.megacrit.cardcrawl.helpers.ImageMaster;
import com.megacrit.cardcrawl.ui.buttons.EndTurnButton;
import java.lang.reflect.Field;

/**
 * Native in-game LibGDX overlay renderer (read-only visual guidance).
 * Never intercepts mouse clicks or modifies game hitboxes.
 * Highlights the #1 combat action on the exact verified card / monster / end-turn / potion
 * object and displays Top-3 plans + status badge in a compact side panel.
 */
final class HudRenderer implements PostRenderSubscriber {
    private static final Color PANEL_BG = new Color(0.08f, 0.09f, 0.12f, 0.84f);
    private static final Color PANEL_BORDER = new Color(0.86f, 0.72f, 0.32f, 0.78f);
    private static final Color BADGE_BG = new Color(0.11f, 0.10f, 0.08f, 0.92f);
    private static final Color GOLD = new Color(1.0f, 0.84f, 0.28f, 1.0f);
    private static final Color CYAN = new Color(0.45f, 0.88f, 0.98f, 1.0f);
    private static final Color SILVER = new Color(0.88f, 0.90f, 0.94f, 0.95f);
    private static final Color MUTED = new Color(0.68f, 0.72f, 0.78f, 0.90f);
    private static final Color WARN = new Color(1.0f, 0.62f, 0.34f, 1.0f);

    private volatile boolean visible = true;
    private volatile ActionCatalog catalog;
    private volatile JsonObject decision;
    private volatile String statusBanner = "";
    private volatile String noticeText = "";
    private volatile boolean dryRunActive = false;
    private volatile boolean combatReady = false;
    private volatile String modeLabel = "只读提示";
    private volatile String strategyLabel = "智能构筑";
    private float pulseTime = 0f;
    private Field endTurnHbField;

    void toggleVisible() {
        visible = !visible;
    }

    boolean isVisible() {
        return visible;
    }

    void setModeLabel(String label) {
        this.modeLabel = label == null ? "只读提示" : label;
    }

    void setStrategyLabel(String label) {
        this.strategyLabel = (label == null || label.isEmpty()) ? "智能构筑" : label;
    }

    void setDryRun(boolean active) {
        this.dryRunActive = active;
    }

    void setNotice(String text) {
        this.noticeText = text == null ? "" : text;
    }

    void clear(String reason) {
        this.catalog = null;
        this.decision = null;
        this.combatReady = false;
        this.statusBanner = reason == null ? "" : reason;
    }

    void update(ActionCatalog activeCatalog, JsonObject latestDecision, boolean isCombatReady) {
        this.catalog = activeCatalog;
        this.decision = latestDecision;
        this.combatReady = isCombatReady;
        this.statusBanner = "";
    }

    @Override
    public void receivePostRender(SpriteBatch sb) {
        if (!CardCrawlGame.isInARun() || AbstractDungeon.player == null) return;
        if (ImageMaster.WHITE_SQUARE_IMG == null || FontHelper.tipBodyFont == null) return;

        pulseTime += Gdx.graphics.getDeltaTime();
        Color saved = sb.getColor().cpy();
        try {
            if (!visible) {
                renderHiddenBadge(sb);
                return;
            }
            // Immediately clear in-world combat highlights on drag or popup screen.
            boolean canHighlightCombat = combatReady
                    && !AbstractDungeon.isScreenUp
                    && !AbstractDungeon.player.isDraggingCard
                    && catalog != null
                    && decision != null;

            JsonObject resp = decision;
            ActionCatalog cat = catalog;
            if (resp != null && cat != null) {
                if (!cat.decisionId().equals(str(resp, "decision_id"))) {
                    return;
                }
                if (canHighlightCombat && "ok".equals(str(resp, "status"))) {
                    renderCombatHighlight(sb, cat, resp);
                } else if (!combatReady && "ok".equals(str(resp, "status"))) {
                    renderChoiceHighlight(sb, cat, resp);
                }
                renderSidePanel(sb, resp);
            } else if (statusBanner != null && !statusBanner.isEmpty()) {
                renderStatusPill(sb, statusBanner);
            }
        } catch (RuntimeException ignored) {
            // Never crash game rendering.
        } finally {
            sb.setColor(saved);
        }
    }

    private void renderCombatHighlight(SpriteBatch sb, ActionCatalog cat, JsonObject resp) {
        if (!resp.has("ranked") || !resp.get("ranked").isJsonArray()) return;
        JsonArray ranked = resp.getAsJsonArray("ranked");
        if (ranked.size() == 0) return;

        JsonObject top = ranked.get(0).getAsJsonObject();
        String actionId = str(top, "action_id");
        ActionCatalog.Binding binding = cat.get(actionId);
        if (binding == null || !binding.isStillValid()) return;

        float pulse = 0.65f + 0.35f * (float) Math.sin(pulseTime * 5.0f);
        float border = 4.0f * Settings.scale;

        if ("PLAY_CARD".equals(binding.kind) && binding.card != null && binding.card.hb != null) {
            Color glow = new Color(1.0f, 0.84f, 0.25f, pulse);
            drawBoxOutline(sb, binding.card.hb, glow, border);
            drawTag(sb, binding.card.hb.cX, binding.card.hb.y + binding.card.hb.height + 16f * Settings.scale,
                    "★ 推荐出牌", GOLD);
            if (binding.monster != null && binding.monster.hb != null) {
                drawBoxOutline(sb, binding.monster.hb, glow, border);
                drawTag(sb, binding.monster.hb.cX,
                        binding.monster.hb.y + binding.monster.hb.height + 16f * Settings.scale,
                        "★ 推荐目标", GOLD);
            }
        } else if ("USE_POTION".equals(binding.kind) && binding.potion != null && binding.potion.hb != null) {
            Color glow = new Color(0.45f, 0.90f, 1.0f, pulse);
            drawBoxOutline(sb, binding.potion.hb, glow, border);
            drawTag(sb, binding.potion.hb.cX, binding.potion.hb.y - 24f * Settings.scale,
                    "★ 推荐药水", CYAN);
            if (binding.monster != null && binding.monster.hb != null) {
                drawBoxOutline(sb, binding.monster.hb, glow, border);
                drawTag(sb, binding.monster.hb.cX,
                        binding.monster.hb.y + binding.monster.hb.height + 16f * Settings.scale,
                        "★ 药水目标", CYAN);
            }
        } else if ("END_TURN".equals(binding.kind)) {
            Hitbox endHb = endTurnHitbox();
            if (endHb != null) {
                Color glow = new Color(1.0f, 0.84f, 0.25f, pulse);
                drawBoxOutline(sb, endHb, glow, border);
                drawTag(sb, endHb.cX, endHb.y + endHb.height + 18f * Settings.scale,
                        "★ 结束回合", GOLD);
            }
        }
    }

    private void renderChoiceHighlight(SpriteBatch sb, ActionCatalog cat, JsonObject resp) {
        if (!resp.has("ranked") || !resp.get("ranked").isJsonArray()) return;
        JsonArray ranked = resp.getAsJsonArray("ranked");
        if (ranked.size() == 0) return;
        JsonObject top = ranked.get(0).getAsJsonObject();
        ActionCatalog.Binding b = cat.get(str(top, "action_id"));
        if (b == null || !b.isStillValid()) return;
        Hitbox hb = null;
        if (b.mapNode != null) hb = b.mapNode.hb;
        else if (b.rewardItem != null) hb = b.rewardItem.hb;
        else if (b.card != null) hb = b.card.hb;
        else if (b.campfireOption != null) hb = b.campfireOption.hb;
        else if (b.dialogButton != null) hb = b.dialogButton.hb;
        else if (b.bossRelic != null) hb = b.bossRelic.hb;
        if (hb == null) return;
        float pulse = 0.65f + 0.35f * (float) Math.sin(pulseTime * 5.0f);
        drawBoxOutline(sb, hb, new Color(1.0f, 0.84f, 0.25f, pulse), 4.0f * Settings.scale);
        drawTag(sb, hb.cX, hb.y + hb.height + 16f * Settings.scale, "★ 推荐选择", GOLD);
    }

    private void renderSidePanel(SpriteBatch sb, JsonObject resp) {
        float s = Settings.scale;
        float panelW = 410f * s;
        float pad = 12f * s;
        float lineH = 23f * s;
        float x = Settings.WIDTH - panelW - 18f * s;
        float topY = Settings.HEIGHT - 120f * s;

        String coverageText = coverageBadge(resp);
        Color covColor = coverageColor(resp);
        String status = str(resp, "status");
        JsonArray ranked = resp.has("ranked") && resp.get("ranked").isJsonArray()
                ? resp.getAsJsonArray("ranked") : new JsonArray();
        int shown = Math.min(3, ranked.size());
        String reason = str(resp, "reason");
        if (reason.length() > 28) reason = reason.substring(0, 27) + "…";
        String notice = noticeText == null ? "" : noticeText;
        if (notice.length() > 26) notice = notice.substring(0, 25) + "…";

        boolean noAdvice = "unsupported".equals(status) || "no_advice".equals(status) || shown == 0;
        int bodyLines = noAdvice ? 1 : (shown + (reason.isEmpty() ? 0 : 1));
        int lines = 4 + bodyLines + (dryRunActive ? 1 : 0) + (notice.isEmpty() ? 0 : 1);
        float panelH = pad * 2f + lines * lineH + 10f * s;
        float y = topY - panelH;

        drawRect(sb, x, y, panelW, panelH, PANEL_BG);
        drawBorder(sb, x, y, panelW, panelH, dryRunActive ? WARN : PANEL_BORDER, 2f * s);

        float curY = topY - pad - 4f * s;
        FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipHeaderFont,
                "SpirePilot · " + modeLabel, x + pad, curY, dryRunActive ? WARN : GOLD);
        FontHelper.renderFontRightTopAligned(sb, FontHelper.tipBodyFont,
                coverageText, x + panelW - pad, curY, covColor);
        curY -= lineH;
        FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                "策略：" + strategyLabel + "（F6 切换）", x + pad, curY, CYAN);
        curY -= lineH;
        if (dryRunActive) {
            FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                    "演练模式已开：仅记录不操作，再按 F7 退出", x + pad, curY, WARN);
            curY -= lineH;
        }

        if (noAdvice) {
            String msg = reason.isEmpty() ? "当前局面暂不支持自动排序" : reason;
            FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                    msg, x + pad, curY, WARN);
            curY -= lineH;
        } else {
            for (int i = 0; i < shown; i++) {
                JsonObject item = ranked.get(i).getAsJsonObject();
                String step = str(item, "step_text");
                JsonObject preview = item.has("preview") && item.get("preview").isJsonObject()
                        ? item.getAsJsonObject("preview") : null;
                String detail = preview != null ? str(preview, "outcome_label") : "";
                if (detail.isEmpty() && preview != null) {
                    detail = str(preview, "recommendation");
                }
                boolean altNoPotion = preview != null && preview.has("alternative_no_potion")
                        && preview.get("alternative_no_potion").getAsBoolean();
                String prefix = (i == 0 ? "★1. " : (i + 1) + ". ");
                String tag = altNoPotion ? " [无药备选]" : "";
                String text = prefix + step + (detail.isEmpty() ? "" : " · " + detail) + tag;
                if (text.length() > 26) text = text.substring(0, 25) + "…";
                FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                        text, x + pad, curY, i == 0 ? GOLD : SILVER);
                curY -= lineH;
            }
            if (!reason.isEmpty()) {
                FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                        reason, x + pad, curY, MUTED);
                curY -= lineH;
            }
        }

        if (!notice.isEmpty()) {
            FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                    notice, x + pad, curY, CYAN);
            curY -= lineH;
        }
        FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                "F6 策略 · F7 演练 · F8 隐藏", x + pad, curY, MUTED);
        curY -= lineH;
        FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                "F9 单步 · F10 战斗 · F11 爬塔", x + pad, curY, MUTED);
    }

    private void renderHiddenBadge(SpriteBatch sb) {
        float s = Settings.scale;
        float w = 156f * s;
        float h = 28f * s;
        float x = Settings.WIDTH - w - 18f * s;
        float y = Settings.HEIGHT - 120f * s - h;
        drawRect(sb, x, y, w, h, BADGE_BG);
        drawBorder(sb, x, y, w, h, MUTED, 1.5f * s);
        FontHelper.renderFontCentered(sb, FontHelper.tipBodyFont,
                "SpirePilot (F8)", x + w / 2f, y + h / 2f, MUTED);
    }

    private void renderStatusPill(SpriteBatch sb, String text) {
        float s = Settings.scale;
        float w = 290f * s;
        float h = 32f * s;
        float x = Settings.WIDTH - w - 18f * s;
        float y = Settings.HEIGHT - 120f * s - h;
        drawRect(sb, x, y, w, h, PANEL_BG);
        drawBorder(sb, x, y, w, h, MUTED, 1.5f * s);
        FontHelper.renderFontLeftTopAligned(sb, FontHelper.tipBodyFont,
                "SpirePilot · " + text, x + 10f * s, y + h - 6f * s, MUTED);
    }

    private String coverageBadge(JsonObject resp) {
        if (resp.has("truncated") && resp.get("truncated").getAsBoolean()) return "搜索受限";
        if (resp.has("partial") && resp.get("partial").getAsBoolean()) return "局部比较";
        String cov = str(resp, "coverage");
        if ("pending".equals(cov)) return "结算后重算";
        if ("known".equals(cov)) {
            if (resp.has("complete") && resp.get("complete").getAsBoolean()) return "已穷举";
            return "已知规则";
        }
        return "仅参考";
    }

    private Color coverageColor(JsonObject resp) {
        if (resp.has("truncated") && resp.get("truncated").getAsBoolean()) return WARN;
        if (resp.has("partial") && resp.get("partial").getAsBoolean()) return WARN;
        String cov = str(resp, "coverage");
        if ("pending".equals(cov)) return CYAN;
        return GOLD;
    }

    private Hitbox endTurnHitbox() {
        if (AbstractDungeon.overlayMenu == null || AbstractDungeon.overlayMenu.endTurnButton == null) {
            return null;
        }
        try {
            if (endTurnHbField == null) {
                endTurnHbField = EndTurnButton.class.getDeclaredField("hb");
                endTurnHbField.setAccessible(true);
            }
            return (Hitbox) endTurnHbField.get(AbstractDungeon.overlayMenu.endTurnButton);
        } catch (ReflectiveOperationException ignored) {
            return null;
        }
    }

    private void drawBoxOutline(SpriteBatch sb, Hitbox hb, Color color, float thickness) {
        drawBorder(sb, hb.x - thickness, hb.y - thickness,
                hb.width + thickness * 2f, hb.height + thickness * 2f, color, thickness);
    }

    private void drawTag(SpriteBatch sb, float cx, float cy, String text, Color color) {
        float s = Settings.scale;
        float w = Math.max(96f * s, (text.length() * 14f + 20f) * s);
        float h = 26f * s;
        drawRect(sb, cx - w / 2f, cy - h / 2f, w, h, BADGE_BG);
        drawBorder(sb, cx - w / 2f, cy - h / 2f, w, h, color, 2f * s);
        FontHelper.renderFontCentered(sb, FontHelper.tipBodyFont, text, cx, cy, color);
    }

    private void drawRect(SpriteBatch sb, float x, float y, float w, float h, Color color) {
        sb.setColor(color);
        sb.draw(ImageMaster.WHITE_SQUARE_IMG, x, y, w, h);
    }

    private void drawBorder(SpriteBatch sb, float x, float y, float w, float h, Color color, float t) {
        sb.setColor(color);
        sb.draw(ImageMaster.WHITE_SQUARE_IMG, x, y, w, t);
        sb.draw(ImageMaster.WHITE_SQUARE_IMG, x, y + h - t, w, t);
        sb.draw(ImageMaster.WHITE_SQUARE_IMG, x, y, t, h);
        sb.draw(ImageMaster.WHITE_SQUARE_IMG, x + w - t, y, t, h);
    }

    private static String str(JsonObject obj, String key) {
        return obj.has(key) && !obj.get(key).isJsonNull() ? obj.get(key).getAsString() : "";
    }
}
