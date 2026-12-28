package spirepilot;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.UUID;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Asynchronous loopback TCP v2 bidirectional bridge client.
 * Never blocks the game's render/update thread; optionally spawns a local
 * packaged backend process and cleans up ONLY the process it started itself.
 */
final class BridgeClient {
    static final int DEFAULT_PORT = 47322;
    static final int PROTOCOL_VERSION = 2;
    private static final int MAX_FRAME_BYTES = 512_000;

    private final int port;
    private final String session = UUID.randomUUID().toString().replace("-", "").substring(0, 12);
    private final LinkedBlockingQueue<JsonObject> outbox = new LinkedBlockingQueue<>(64);
    private final AtomicReference<JsonObject> latestResponse = new AtomicReference<>();
    private final AtomicReference<String> expectedDecisionId = new AtomicReference<>("");
    private final AtomicBoolean connected = new AtomicBoolean(false);
    private final AtomicBoolean running = new AtomicBoolean(true);
    private final AtomicBoolean spawnAttempted = new AtomicBoolean(false);
    private final java.util.concurrent.atomic.AtomicInteger connectionEpoch =
            new java.util.concurrent.atomic.AtomicInteger(0);
    private volatile int strategyRev = 0;
    private volatile String strategyMode = "auto";
    private volatile String strategyFocus = null;
    private volatile Process managedProcess;
    private volatile Socket socket;

    BridgeClient() {
        this(resolvePort());
    }

    BridgeClient(int port) {
        this.port = port;
        Thread worker = new Thread(this::loop, "spirepilot-bridge");
        worker.setDaemon(true);
        worker.start();
        Runtime.getRuntime().addShutdownHook(new Thread(this::close, "spirepilot-bridge-shutdown"));
    }

    private static int resolvePort() {
        String custom = System.getProperty("spirepilot.bridgePort");
        if (custom != null && !custom.isEmpty()) {
            try {
                int parsed = Integer.parseInt(custom);
                if (parsed >= 1 && parsed <= 65535) return parsed;
            } catch (NumberFormatException ignored) {
                // Fall back to default port.
            }
        }
        return DEFAULT_PORT;
    }

    String sessionId() {
        return session;
    }

    boolean isConnected() {
        return connected.get();
    }

    int connectionEpoch() {
        return connectionEpoch.get();
    }

    int strategyRev() {
        return strategyRev;
    }

    String strategyMode() {
        return strategyMode;
    }

    String strategyFocus() {
        return strategyFocus;
    }

    JsonObject latestResponse() {
        return latestResponse.get();
    }

    void requestDecision(String run, int version, String decisionId, JsonObject state, JsonArray legalActions) {
        expectedDecisionId.set(decisionId == null ? "" : decisionId);
        latestResponse.set(null);
        JsonObject msg = new JsonObject();
        msg.addProperty("type", "decision_request");
        msg.addProperty("session", session);
        if (run != null) msg.addProperty("run", run);
        msg.addProperty("version", version);
        msg.addProperty("decision_id", decisionId);
        msg.addProperty("strategy_rev", strategyRev);
        msg.add("state", state);
        if (legalActions != null) msg.add("legal_actions", legalActions);
        enqueue(msg);
    }

    void invalidate(int version, String phase) {
        expectedDecisionId.set("");
        latestResponse.set(null);
        JsonObject msg = new JsonObject();
        msg.addProperty("type", "invalidate");
        msg.addProperty("session", session);
        msg.addProperty("version", version);
        msg.addProperty("phase", phase);
        enqueue(msg);
    }

    void setStrategy(String mode, String focus) {
        expectedDecisionId.set("");
        latestResponse.set(null);
        JsonObject msg = new JsonObject();
        msg.addProperty("type", "set_strategy");
        msg.addProperty("mode", mode);
        if (focus != null) msg.addProperty("focus", focus);
        enqueue(msg);
    }

    void reportAction(String run, int version, String decisionId, int rev,
                      String actionId, String actor, String status,
                      Integer nextVersion, String reason) {
        JsonObject msg = new JsonObject();
        msg.addProperty("type", "action_event");
        msg.addProperty("session", session);
        if (run != null) msg.addProperty("run", run);
        msg.addProperty("version", version);
        msg.addProperty("decision_id", decisionId);
        msg.addProperty("strategy_rev", rev);
        msg.addProperty("action_id", actionId);
        msg.addProperty("actor", actor);
        msg.addProperty("status", status);
        if (nextVersion != null) msg.addProperty("next_version", nextVersion);
        if (reason != null) msg.addProperty("reason", reason);
        msg.addProperty("recorded_ms", System.currentTimeMillis());
        enqueue(msg);
    }

    private void enqueue(JsonObject msg) {
        if (!outbox.offer(msg)) {
            outbox.poll();
            outbox.offer(msg);
        }
    }

    private void loop() {
        long backoffMs = 300;
        while (running.get()) {
            try (Socket s = new Socket()) {
                s.connect(new InetSocketAddress("127.0.0.1", port), 800);
                s.setTcpNoDelay(true);
                s.setSoTimeout(200);
                this.socket = s;
                DataOutputStream out = new DataOutputStream(new BufferedOutputStream(s.getOutputStream()));
                DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream()));

                JsonObject hello = new JsonObject();
                hello.addProperty("type", "hello");
                hello.addProperty("protocol", PROTOCOL_VERSION);
                hello.addProperty("session", session);
                hello.addProperty("client", "spirepilot-mod");
                writeFrame(out, hello);

                s.setSoTimeout(2000);
                JsonObject ack = readFrame(in);
                if (ack == null || !"hello_ack".equals(str(ack, "type"))
                        || ack.get("protocol").getAsInt() != PROTOCOL_VERSION) {
                    continue;
                }
                s.setSoTimeout(100);
                outbox.clear();
                strategyRev = 0;
                strategyMode = "auto";
                strategyFocus = null;
                connected.set(true);
                connectionEpoch.incrementAndGet();
                backoffMs = 300;
                DebugLog.log("TCP CONNECTED port=" + port + " session=" + session);

                Thread writer = new Thread(() -> writeLoop(out), "spirepilot-bridge-tx");
                writer.setDaemon(true);
                writer.start();

                while (running.get() && !s.isClosed()) {
                    try {
                        JsonObject msg = readFrame(in);
                        if (msg == null) break;
                        handleIncoming(msg);
                    } catch (java.net.SocketTimeoutException ignored) {
                        // Continue polling running flag.
                    }
                }
                writer.interrupt();
            } catch (IOException | RuntimeException ignored) {
                if (running.get()) maybeSpawnManagedBackend();
            } finally {
                connected.set(false);
                latestResponse.set(null);
                socket = null;
            }
            try {
                Thread.sleep(backoffMs);
            } catch (InterruptedException ignored) {
                break;
            }
            backoffMs = Math.min(3000, backoffMs * 2);
        }
    }

    private void writeLoop(DataOutputStream out) {
        while (running.get() && connected.get()) {
            try {
                JsonObject msg = outbox.poll(150, TimeUnit.MILLISECONDS);
                if (msg != null) writeFrame(out, msg);
            } catch (InterruptedException e) {
                break;
            } catch (IOException e) {
                connected.set(false);
                break;
            }
        }
    }

    private void handleIncoming(JsonObject msg) {
        String type = str(msg, "type");
        if ("strategy_ack".equals(type) && msg.has("strategy_rev")) {
            strategyRev = msg.get("strategy_rev").getAsInt();
            strategyMode = msg.has("mode") && !msg.get("mode").isJsonNull()
                    ? msg.get("mode").getAsString() : "auto";
            strategyFocus = msg.has("focus") && !msg.get("focus").isJsonNull()
                    ? msg.get("focus").getAsString() : null;
            latestResponse.set(null);
            DebugLog.log("STRATEGY_ACK rev=" + strategyRev + " mode=" + strategyMode + " focus=" + strategyFocus);
            return;
        }
        if ("decision_stale".equals(type) && msg.has("strategy_rev")) {
            strategyRev = msg.get("strategy_rev").getAsInt();
            if (msg.has("mode") && !msg.get("mode").isJsonNull()) {
                strategyMode = msg.get("mode").getAsString();
            }
            if (msg.has("focus")) {
                strategyFocus = msg.get("focus").isJsonNull() ? null : msg.get("focus").getAsString();
            }
            latestResponse.set(null);
            return;
        }
        if ("decision_response".equals(type)) {
            String id = str(msg, "decision_id");
            int rev = msg.has("strategy_rev") ? msg.get("strategy_rev").getAsInt() : -1;
            if (id.equals(expectedDecisionId.get()) && rev == strategyRev) {
                latestResponse.set(msg);
                DebugLog.log("DECISION_RESP id=" + id + " status=" + str(msg, "status")
                        + " cov=" + str(msg, "coverage"));
            } else {
                DebugLog.log("DECISION_DROPPED id=" + id + " expected=" + expectedDecisionId.get()
                        + " rev=" + rev + " expectedRev=" + strategyRev);
            }
        }
    }

    private void maybeSpawnManagedBackend() {
        if (Boolean.getBoolean("spirepilot.noAutoSpawn")) return;
        if (!spawnAttempted.compareAndSet(false, true)) return;
        String exe = resolveBackendExecutable();
        if (exe == null || exe.isEmpty()) return;
        File file = new File(exe);
        if (!file.isFile()) return;
        try {
            ProcessBuilder pb = new ProcessBuilder(exe, "--serve", "--serve-port", String.valueOf(port));
            pb.redirectErrorStream(true);
            managedProcess = pb.start();
        } catch (IOException ignored) {
            // Manual server launch remains supported.
        }
    }

    private static String resolveBackendExecutable() {
        String prop = System.getProperty("spirepilot.serverExe");
        if (prop != null && !prop.isEmpty()) return prop;
        String env = System.getenv("SPIREPILOT_SERVER");
        if (env != null && !env.isEmpty()) return env;
        String localAppData = System.getenv("LOCALAPPDATA");
        if (localAppData != null && !localAppData.isEmpty()) {
            Path marker = Paths.get(localAppData, "SpirePilot", "server.path");
            if (Files.isRegularFile(marker)) {
                try {
                    return new String(Files.readAllBytes(marker), StandardCharsets.UTF_8).trim();
                } catch (IOException ignored) {
                    return null;
                }
            }
        }
        return null;
    }

    static void writeFrame(DataOutputStream out, JsonObject obj) throws IOException {
        byte[] bytes = obj.toString().getBytes(StandardCharsets.UTF_8);
        if (bytes.length > MAX_FRAME_BYTES) throw new IOException("Frame too large");
        out.writeInt(bytes.length);
        out.write(bytes);
        out.flush();
    }

    static JsonObject readFrame(DataInputStream in) throws IOException {
        int len = in.readInt();
        if (len <= 0 || len > MAX_FRAME_BYTES) throw new IOException("Invalid length: " + len);
        byte[] bytes = new byte[len];
        in.readFully(bytes);
        JsonElement el = new JsonParser().parse(new String(bytes, StandardCharsets.UTF_8));
        return el.isJsonObject() ? el.getAsJsonObject() : null;
    }

    private static String str(JsonObject obj, String key) {
        return obj.has(key) && !obj.get(key).isJsonNull() ? obj.get(key).getAsString() : "";
    }

    void close() {
        running.set(false);
        connected.set(false);
        Socket s = socket;
        if (s != null) {
            try {
                s.close();
            } catch (IOException ignored) {
                // Ignore close error.
            }
        }
        Process p = managedProcess;
        managedProcess = null;
        if (p != null && p.isAlive()) {
            p.destroy();
        }
    }
}
