package spirepilot;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.text.SimpleDateFormat;
import java.util.Date;

/**
 * Lightweight local diagnostic logger writing to %LOCALAPPDATA%\SpirePilot\mod.log.
 * Never throws or blocks game logic.
 */
final class DebugLog {
    private static final long MAX_LOG_BYTES = 512_000L;
    private static final Object LOCK = new Object();
    private static Path logPath;
    private static boolean initialized = false;

    private DebugLog() {}

    static void log(String message) {
        if (Boolean.getBoolean("spirepilot.noFileLog")) return;
        synchronized (LOCK) {
            try {
                Path path = resolvePath();
                if (path == null) return;
                if (!initialized) {
                    initialized = true;
                    Files.createDirectories(path.getParent());
                    if (Files.exists(path) && Files.size(path) > MAX_LOG_BYTES) {
                        Files.write(path, new byte[0], StandardOpenOption.TRUNCATE_EXISTING);
                    }
                }
                String stamp = new SimpleDateFormat("HH:mm:ss.SSS").format(new Date());
                String line = stamp + " " + message + "\r\n";
                Files.write(path, line.getBytes(StandardCharsets.UTF_8),
                        StandardOpenOption.CREATE, StandardOpenOption.APPEND);
            } catch (IOException | RuntimeException ignored) {
                // Never interfere with the game.
            }
        }
    }

    private static Path resolvePath() {
        if (logPath != null) return logPath;
        String base = System.getenv("LOCALAPPDATA");
        if (base == null || base.isEmpty()) base = System.getProperty("user.home");
        if (base == null || base.isEmpty()) return null;
        logPath = Paths.get(base, "SpirePilot", "mod.log");
        return logPath;
    }
}
