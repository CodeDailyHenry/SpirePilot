package spirepilot;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;

/** Exercise the real publisher without launching or patching the game. */
public final class Probe {
    public static void main(String[] args) throws Exception {
        String json = new String(Files.readAllBytes(Paths.get(args[0])), StandardCharsets.UTF_8);
        JsonObject state = new JsonParser().parse(json).getAsJsonObject();
        Publisher sender = new Publisher();
        for (String phase : new String[] {"ready", "ready", "busy", "ready"}) {
            sender.publish(phase, phase.equals("ready") ? state : null, System.currentTimeMillis());
            Thread.sleep(500);
        }
    }
}
