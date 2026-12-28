package spirepilot;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.megacrit.cardcrawl.rooms.AbstractRoom.RoomPhase;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;

/** Exercise the real publisher without launching or patching the game. */
public final class Probe {
    // Verify private field names without starting the renderer or constructing a run.
    private static Class<?> gameClass(String name) throws ClassNotFoundException {
        return Class.forName("com.megacrit.cardcrawl." + name, false, Probe.class.getClassLoader());
    }

    private static void checkApi() throws ReflectiveOperationException {
        String[][] fields = {
            {"events.RoomEventDialog", "show"},
            {"events.GenericEventDialog", "show"},
            {"neow.NeowEvent", "rewards"},
            {"screens.CardRewardScreen", "skipButton", "bowlButton"},
            {"ui.buttons.SkipCardButton", "isHidden"},
            {"rooms.CampfireUI", "buttons"},
            {"ui.campfire.AbstractCampfireOption", "label"},
            {"shop.ShopScreen", "relics", "potions"},
            {"monsters.AbstractMonster", "isMultiDmg", "intentMultiAmt"},
            {"powers.CombustPower", "hpLoss"},
            {"powers.PanachePower", "damage"},
            {"powers.TheBombPower", "damage"},
            {"events.AbstractEvent", "screenNum"},
            {"events.exordium.GoldenWing", "screen"},
            {"events.exordium.GoldenIdolEvent", "screenNum"},
            {"events.exordium.LivingWall", "screen"},
            {"events.exordium.ShiningLight", "screen"},
            {"events.exordium.ScrapOoze", "screenNum", "dmg", "relicObtainChance"},
            {"events.exordium.Sssserpent", "screen"},
            {"events.exordium.GoopPuddle", "screen"},
            {"events.exordium.Mushrooms", "screenNum"},
            {"events.exordium.DeadAdventurer", "screen", "encounterChance"},
            {"events.shrines.AccursedBlacksmith", "screenNum"},
            {"events.shrines.Bonfire", "screen"},
            {"events.shrines.Designer", "curScreen"},
            {"events.shrines.Duplicator", "screenNum"},
            {"events.shrines.FaceTrader", "screen"},
            {"events.shrines.FountainOfCurseRemoval", "screenNum"},
            {"events.shrines.GoldShrine", "screen"},
            {"events.shrines.Lab", "screen"},
            {"events.shrines.Nloth", "screenNum"},
            {"events.shrines.PurificationShrine", "screen"},
            {"events.shrines.Transmogrifier", "screen"},
            {"events.shrines.UpgradeShrine", "screen"},
            {"events.shrines.WeMeetAgain", "screen"},
            {"events.shrines.WomanInBlue", "screen"},
            {"events.city.Addict", "screenNum"},
            {"events.city.BackToBasics", "screen"},
            {"events.city.Beggar", "screen"},
            {"events.city.Colosseum", "screen"},
            {"events.city.CursedTome", "screen"},
            {"events.city.DrugDealer", "screenNum"},
            {"events.city.Ghosts", "screenNum"},
            {"events.city.KnowingSkull", "screen"},
            {"events.city.MaskedBandits", "screen"},
            {"events.city.Nest", "screenNum"},
            {"events.city.TheJoust", "screen"},
            {"events.city.TheLibrary", "screenNum"},
            {"events.city.TheMausoleum", "screen"},
            {"events.city.Vampires", "screenNum"},
            {"events.beyond.Falling", "screen"},
            {"events.beyond.MindBloom", "screen"},
            {"events.beyond.MoaiHead", "screenNum"},
            {"events.beyond.MysteriousSphere", "screen"},
            {"events.beyond.SecretPortal", "screen"},
            {"events.beyond.SensoryStone", "screen"},
            {"events.beyond.TombRedMask", "screen"},
            {"events.beyond.WindingHalls", "screenNum"},
            {"ui.buttons.EndTurnButton", "hb"},
            {"ui.buttons.ProceedButton", "hb", "isHidden"},
            {"map.MapRoomNode", "animWaitTimer"},
            {"screens.select.GridCardSelectScreen", "numCards"},
        };
        for (String[] entry : fields) {
            Class<?> cls = gameClass(entry[0]);
            for (int i = 1; i < entry.length; i++) {
                Field field = cls.getDeclaredField(entry[i]);
                field.setAccessible(true);
                if (Modifier.isStatic(field.getModifiers()) != entry[0].equals("events.GenericEventDialog")) {
                    throw new AssertionError(field);
                }
            }
        }
        Class<?> potion = gameClass("potions.AbstractPotion");
        for (String name : new String[]{"ID", "name", "targetRequired"}) {
            if (!Modifier.isPublic(potion.getField(name).getModifiers())) {
                throw new AssertionError(name);
            }
        }
        potion.getMethod("getPotency");
        potion.getMethod("canUse");
        gameClass("potions.PotionSlot");
        if (!Modifier.isPublic(gameClass("helpers.ImageMaster").getField("WHITE_SQUARE_IMG").getModifiers())) {
            throw new AssertionError("WHITE_SQUARE_IMG");
        }
        if (!Modifier.isPublic(gameClass("helpers.FontHelper").getField("tipHeaderFont").getModifiers())
                || !Modifier.isPublic(gameClass("helpers.FontHelper").getField("tipBodyFont").getModifiers())) {
            throw new AssertionError("FontHelper tip fonts");
        }
        if (!Modifier.isPublic(gameClass("cards.AbstractCard").getField("hb").getModifiers())
                || !Modifier.isPublic(gameClass("core.AbstractCreature").getField("hb").getModifiers())
                || !Modifier.isPublic(potion.getField("hb").getModifiers())) {
            throw new AssertionError("Hitbox fields");
        }
        gameClass("cards.CardQueueItem").getConstructor(
                gameClass("cards.AbstractCard"), gameClass("monsters.AbstractMonster"));
        gameClass("ui.buttons.EndTurnButton").getMethod("disable", boolean.class);
        if (!Modifier.isPublic(gameClass("actions.GameActionManager").getField("cardQueue").getModifiers())
                || !Modifier.isPublic(gameClass("actions.GameActionManager").getField("totalDiscardedThisTurn").getModifiers())
                || !Modifier.isPublic(gameClass("actions.GameActionManager").getField("orbsChanneledThisCombat").getModifiers())
                || !Modifier.isPublic(gameClass("actions.GameActionManager").getField("mantraGained").getModifiers())
                || !Modifier.isPublic(gameClass("actions.GameActionManager").getField("cardsPlayedThisCombat").getModifiers())) {
            throw new AssertionError("GameActionManager fields");
        }
        Class<?> playerCls = gameClass("characters.AbstractPlayer");
        if (!Modifier.isPublic(playerCls.getField("maxOrbs").getModifiers())
                || !Modifier.isPublic(playerCls.getField("orbs").getModifiers())
                || !Modifier.isPublic(playerCls.getField("stance").getModifiers())) {
            throw new AssertionError("AbstractPlayer orb/stance fields");
        }
        if (!Modifier.isPublic(gameClass("stances.AbstractStance").getField("ID").getModifiers())) {
            throw new AssertionError("AbstractStance.ID");
        }
        if (!Modifier.isPublic(gameClass("cards.AbstractCard").getField("magicNumber").getModifiers())) {
            throw new AssertionError("AbstractCard.magicNumber");
        }
        Class<?> orbCls = gameClass("orbs.AbstractOrb");
        for (String name : new String[]{"ID", "evokeAmount", "passiveAmount"}) {
            if (!Modifier.isPublic(orbCls.getField(name).getModifiers())) {
                throw new AssertionError("AbstractOrb." + name);
            }
        }
        gameClass("ui.panels.TopPanel").getMethod("destroyPotion", int.class);
        gameClass("relics.AbstractRelic").getMethod("onUsePotion");
        gameClass("screens.select.HandCardSelectScreen").getDeclaredMethod("selectHoveredCard");
        gameClass("shop.ShopScreen").getDeclaredMethod("purchaseCard", gameClass("cards.AbstractCard"));
        gameClass("shop.ShopScreen").getDeclaredMethod("purchasePurge");
        gameClass("screens.select.BossRelicSelectScreen").getDeclaredMethod(
                "relicObtainLogic", gameClass("relics.AbstractRelic"));
        gameClass("screens.select.BossRelicSelectScreen").getDeclaredMethod("relicSkipLogic");
        gameClass("map.MapRoomNode").getDeclaredMethod("playNodeSelectedSound");
        gameClass("screens.CardRewardScreen").getDeclaredMethod("acquireCard", gameClass("cards.AbstractCard"));
        gameClass("screens.CardRewardScreen").getDeclaredMethod("takeReward");
        Class<?> settings = gameClass("core.Settings");
        for (String key : new String[]{"hasRubyKey", "hasEmeraldKey", "hasSapphireKey"}) {
            if (!Modifier.isPublic(settings.getField(key).getModifiers())) {
                throw new AssertionError(key);
            }
        }
        for (String type : new String[]{"NeowRewardType", "NeowRewardDrawback"}) {
            for (Field field : gameClass("neow.NeowReward$" + type).getDeclaredFields()) {
                if (field.isEnumConstant()) System.out.println(type + " " + field.getName());
            }
        }
    }

    public static void main(String[] args) throws Exception {
        if (args[0].equals("--map")) {
            for (RoomPhase phase : RoomPhase.values()) {
                if (Choices.canChooseRoute(phase, true)) throw new AssertionError("Click in progress");
                if (Choices.canChooseRoute(phase, false)) System.out.println(phase.name());
            }
            return;
        }
        if (args[0].equals("--api")) {
            checkApi();
            return;
        }
        if (args[0].equals("--tcp")) {
            int tcpPort = Integer.parseInt(System.getProperty("spirepilot.bridgePort"));
            if (tcpPort == 47322 || tcpPort < 1 || tcpPort > 65535) {
                throw new AssertionError("Unsafe test TCP port");
            }
            String json = new String(Files.readAllBytes(Paths.get(args[1])), StandardCharsets.UTF_8);
            JsonObject state = new JsonParser().parse(json).getAsJsonObject();
            // Simulate raw monster array where index 0 already died, so alive enemy 1 is raw index 1!
            int[] rawIndices = new int[]{1, 2, 3};
            ActionCatalog catalog = ActionCatalog.buildFromSnapshotForTest("combat-1", state, rawIndices);
            BridgeClient client = new BridgeClient(tcpPort);
            try {
                long deadline = System.currentTimeMillis() + 5000;
                while (!client.isConnected() && System.currentTimeMillis() < deadline) {
                    Thread.sleep(25);
                }
                if (!client.isConnected()) throw new AssertionError("Bridge failed to connect");
                client.requestDecision("probe-run", 1, "combat-1", state, catalog.toWire());
                while (client.latestResponse() == null && System.currentTimeMillis() < deadline) {
                    Thread.sleep(25);
                }
                JsonObject resp = client.latestResponse();
                if (resp == null) throw new AssertionError("No decision_response received");
                String topActionId = resp.getAsJsonArray("ranked").get(0)
                        .getAsJsonObject().get("action_id").getAsString();
                ActionCatalog.Binding binding = catalog.get(topActionId);
                if (binding == null) throw new AssertionError("Top action not found in catalog: " + topActionId);
                resp.addProperty("resolved_card_id", binding.cardId);
                resp.addProperty("resolved_card_uuid", binding.cardUuid);
                resp.addProperty("resolved_raw_monster_index", binding.rawMonsterIndex);
                System.out.write((resp.toString() + "\n").getBytes(StandardCharsets.UTF_8));
                System.out.flush();
            } finally {
                client.close();
            }
            return;
        }
        if (args[0].equals("--catalog")) {
            String json = new String(Files.readAllBytes(Paths.get(args[1])), StandardCharsets.UTF_8);
            JsonObject state = new JsonParser().parse(json).getAsJsonObject();
            // Assign distinct UUIDs to two duplicate Strike_R cards (indices 1 and 3) and swap them.
            com.google.gson.JsonArray hand = state.getAsJsonArray("hand");
            hand.get(1).getAsJsonObject().addProperty("uuid", "uuid-strike-alpha");
            hand.get(3).getAsJsonObject().addProperty("uuid", "uuid-strike-beta");
            ActionCatalog catA = ActionCatalog.buildFromSnapshotForTest("c-1", state, new int[]{1});
            com.google.gson.JsonArray swapped = new com.google.gson.JsonArray();
            swapped.add(hand.get(0));
            swapped.add(hand.get(3));
            swapped.add(hand.get(2));
            swapped.add(hand.get(1));
            swapped.add(hand.get(4));
            state.add("hand", swapped);
            ActionCatalog catB = ActionCatalog.buildFromSnapshotForTest("c-2", state, new int[]{1});
            ActionCatalog.Binding a2 = catA.get("a2");
            ActionCatalog.Binding b2 = catB.get("a2");
            if (a2 == null || b2 == null) throw new AssertionError("Missing catalog bindings");
            if (!"uuid-strike-alpha".equals(a2.cardUuid) || !"uuid-strike-beta".equals(b2.cardUuid)) {
                throw new AssertionError("Reordered duplicate cards collided: " + a2.cardUuid + " vs " + b2.cardUuid);
            }
            if (a2.rawMonsterIndex != 1 || b2.rawMonsterIndex != 1) {
                throw new AssertionError("Dead-enemy raw index offset broken");
            }
            System.out.println("CATALOG_OK " + a2.cardUuid + " " + b2.cardUuid + " raw=" + a2.rawMonsterIndex);
            return;
        }
        if (args[0].equals("--executor")) {
            int tcpPort = Integer.parseInt(System.getProperty("spirepilot.bridgePort"));
            if (tcpPort == 47322 || tcpPort < 1 || tcpPort > 65535) {
                throw new AssertionError("Unsafe test TCP port");
            }
            String json = new String(Files.readAllBytes(Paths.get(args[1])), StandardCharsets.UTF_8);
            JsonObject state = new JsonParser().parse(json).getAsJsonObject();
            ActionCatalog catalog = ActionCatalog.buildFromSnapshotForTest("combat-1", state, new int[]{1});
            BridgeClient client = new BridgeClient(tcpPort);
            try {
                long deadline = System.currentTimeMillis() + 5000;
                while (!client.isConnected() && System.currentTimeMillis() < deadline) Thread.sleep(25);
                if (!client.isConnected()) throw new AssertionError("Bridge failed to connect");
                client.requestDecision("exec-run", 1, "combat-1", state, catalog.toWire());
                while (client.latestResponse() == null && System.currentTimeMillis() < deadline) Thread.sleep(25);
                JsonObject resp = client.latestResponse();
                if (resp == null) throw new AssertionError("No response");

                ActionExecutor exec = new ActionExecutor();
                exec.setDryRun(true);
                ActionExecutor.CheckResult r1 = exec.executeDryRun(
                        client, "exec-run", 1, catalog, resp, 0, true, "f9");
                if (!r1.allowed || !"dry_run".equals(r1.status)) {
                    throw new AssertionError("First dry_run failed: " + r1.reason);
                }
                // Duplicate press / duplicate response must be rejected!
                ActionExecutor.CheckResult r2 = exec.executeDryRun(
                        client, "exec-run", 1, catalog, resp, 0, true, "f9");
                if (r2.allowed || !"duplicate_decision".equals(r2.reason)) {
                    throw new AssertionError("Duplicate was not rejected: " + r2.reason);
                }
                // Stale strategy_rev must be rejected!
                ActionExecutor.CheckResult r3 = exec.executeDryRun(
                        client, "exec-run", 1, catalog, resp, 1, true, "f9");
                if (r3.allowed || !"stale_strategy".equals(r3.reason)) {
                    throw new AssertionError("Stale strategy was not rejected: " + r3.reason);
                }
                // Non-executable response must be rejected!
                JsonObject nonExec = new JsonParser().parse(resp.toString()).getAsJsonObject();
                nonExec.addProperty("decision_id", "combat-2");
                nonExec.getAsJsonArray("ranked").get(0).getAsJsonObject().addProperty("executable", false);
                ActionCatalog cat2 = ActionCatalog.buildFromSnapshotForTest("combat-2", state, new int[]{1});
                ActionExecutor.CheckResult r4 = exec.executeDryRun(
                        client, "exec-run", 2, cat2, nonExec, 0, true, "f9");
                if (r4.allowed || !"not_executable".equals(r4.reason)) {
                    throw new AssertionError("Non-executable was not rejected: " + r4.reason);
                }
                // Toggle F7 dryRun off -> MUST clear dry-run lock so live validation succeeds on same decision!
                exec.toggleDryRun();
                if (exec.isDryRun()) throw new AssertionError("toggleDryRun did not turn off dryRun");
                ActionExecutor.CheckResult r5 = exec.validate(catalog, resp, 0, true, false);
                if (!r5.allowed) {
                    throw new AssertionError("Live validation remained blocked after exiting F7: " + r5.reason);
                }
                // AutoDriver MUST refuse to enter fake auto-dryrun when dryRun is enabled!
                AutoDriver dryGuard = new AutoDriver(200L);
                dryGuard.toggleFullRun(1000L, 1, true);
                if (dryGuard.isEnabled() || !"dry_run_active".equals(dryGuard.outcomeCategory())) {
                    throw new AssertionError("AutoDriver entered fake auto-dryrun");
                }
                // Wait briefly for action_events to flush over TCP.
                Thread.sleep(250);
                System.out.println("EXECUTOR_OK");
            } finally {
                client.close();
            }
            return;
        }
        if (args[0].equals("--auto")) {
            int tcpPort = Integer.parseInt(System.getProperty("spirepilot.bridgePort"));
            if (tcpPort == 47322 || tcpPort < 1 || tcpPort > 65535) {
                throw new AssertionError("Unsafe test TCP port");
            }
            String json = new String(Files.readAllBytes(Paths.get(args[1])), StandardCharsets.UTF_8);
            JsonObject state = new JsonParser().parse(json).getAsJsonObject();
            ActionCatalog catalog = ActionCatalog.buildFromSnapshotForTest("combat-10", state, new int[]{0, 1});
            BridgeClient client = new BridgeClient(tcpPort);
            try {
                long deadline = System.currentTimeMillis() + 5000;
                while (!client.isConnected() && System.currentTimeMillis() < deadline) Thread.sleep(25);
                if (!client.isConnected()) throw new AssertionError("Bridge failed to connect");
                client.requestDecision("auto-run", 10, "combat-10", state, catalog.toWire());
                while (client.latestResponse() == null && System.currentTimeMillis() < deadline) Thread.sleep(25);
                JsonObject resp = client.latestResponse();
                if (resp == null) throw new AssertionError("No response");

                ActionExecutor exec = new ActionExecutor();
                exec.setDryRun(true);
                AutoDriver driver = new AutoDriver(200L);
                long t = 10000L;
                driver.toggle(t, true);
                if (!driver.isEnabled()) throw new AssertionError("AutoDriver failed to enable");

                // First step executes exactly ONE action and enters waitingVersionChange (no multi-step queue!).
                ActionExecutor.CheckResult s1 = driver.stepCombat(
                        exec, client, null, "auto-run", 10, catalog, resp, 0, true, true, t);
                if (!s1.allowed || !"dry_run".equals(s1.status)) {
                    throw new AssertionError("Step 1 failed: " + s1.reason);
                }
                // Before a new snapshot version arrives, MUST wait (never fire a second step).
                ActionExecutor.CheckResult s2 = driver.stepCombat(
                        exec, client, null, "auto-run", 10, catalog, resp, 0, true, true, t + 500L);
                if (s2.allowed || !"waiting".equals(s2.status)) {
                    throw new AssertionError("Should wait for settlement before step 2: " + s2.status);
                }
                // Stuck unconfirmed timeout must halt automatically.
                if (!driver.checkTimeout(t + 6000L) || driver.isEnabled()) {
                    throw new AssertionError("Failed to stop on unconfirmed timeout");
                }
                // Re-enable and verify manual input immediately aborts and stays stopped.
                driver.toggle(t + 7000L, true);
                driver.onManualInput();
                if (driver.isEnabled() || !driver.stopReason().contains("手动")) {
                    throw new AssertionError("Manual input did not stop AutoDriver");
                }
                // Re-enable and verify combat end stops cleanly at reward screen.
                driver.toggle(t + 8000L, true);
                driver.onCombatEnded();
                if (driver.isEnabled() || !driver.stopReason().contains("奖励")) {
                    throw new AssertionError("Combat end did not stop AutoDriver");
                }
                Thread.sleep(200);
                System.out.println("AUTO_OK");
            } finally {
                client.close();
            }
            return;
        }
        String json = new String(Files.readAllBytes(Paths.get(args[0])), StandardCharsets.UTF_8);
        JsonObject state = new JsonParser().parse(json).getAsJsonObject();
        int port = Integer.parseInt(System.getProperty("spirepilot.probePort"));
        if (port == 47321 || port < 1 || port > 65535) throw new AssertionError("Unsafe test port");
        Publisher sender = new Publisher(port);
        for (String phase : new String[] {"ready", "ready", "busy", "ready"}) {
            sender.publish(phase, phase.equals("ready") ? state : null, System.currentTimeMillis());
            Thread.sleep(500);
        }
        for (int i = 1; i < args.length; i++) {
            String raw = new String(Files.readAllBytes(Paths.get(args[i])), StandardCharsets.UTF_8);
            JsonObject choice = new JsonParser().parse(raw).getAsJsonObject();
            sender.publish("ready", choice, System.currentTimeMillis());
            Thread.sleep(500);
        }
    }
}
