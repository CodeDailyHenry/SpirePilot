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
