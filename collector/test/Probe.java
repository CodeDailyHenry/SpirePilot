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
            {"events.AbstractEvent", "screenNum"},
            {"events.exordium.GoldenWing", "screen"},
            {"events.exordium.GoldenIdolEvent", "screenNum"},
            {"events.exordium.LivingWall", "screen"},
            {"events.exordium.ShiningLight", "screen"},
            {"events.exordium.ScrapOoze", "screenNum", "dmg", "relicObtainChance"},
            {"events.exordium.Sssserpent", "screen"},
            {"events.exordium.GoopPuddle", "screen"},
            {"ui.buttons.EndTurnButton", "hb"},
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
        if (!Modifier.isPublic(gameClass("actions.GameActionManager").getField("cardQueue").getModifiers())) {
            throw new AssertionError("cardQueue");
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
                // Wait briefly for action_events to flush over TCP.
                Thread.sleep(250);
                System.out.println("EXECUTOR_OK");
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
