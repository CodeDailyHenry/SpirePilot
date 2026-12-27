package spirepilot;

import com.google.gson.JsonObject;
import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;

/** The network worker sees only immutable bytes, never game objects. */
final class Publisher {
    private final String session = UUID.randomUUID().toString();
    private final ArrayBlockingQueue<byte[]> pending = new ArrayBlockingQueue<>(1);
    private long version, sequence, lastSent;
    private String lastPhase = "";
    private JsonObject lastState;
    private final int port;

    Publisher() {
        this(47321);
    }

    // The test probe uses a disposable loopback endpoint, never the live desktop.
    Publisher(int port) {
        this.port = port;
        Thread worker = new Thread(this::send, "SpirePilot-local");
        worker.setDaemon(true);
        worker.start();
    }

    void publish(String phase, JsonObject state, long now) {
        boolean changed = !phase.equals(lastPhase) || !java.util.Objects.equals(state, lastState);
        if (!changed && now >= lastSent && now - lastSent < 400) return;
        if (changed) version++;
        lastPhase = phase;
        lastState = state;
        lastSent = now;

        JsonObject envelope = new JsonObject();
        envelope.addProperty("schema", 1);
        envelope.addProperty("choices", true);
        envelope.addProperty("session", session);
        envelope.addProperty("seq", ++sequence);
        envelope.addProperty("version", version);
        envelope.addProperty("sent_ms", now);
        envelope.addProperty("phase", phase);
        if (state != null) envelope.add("state", state);
        byte[] bytes = envelope.toString().getBytes(StandardCharsets.UTF_8);
        if (bytes.length > 60000) {
            publish("error", null, now);
            return;
        }
        pending.poll();
        pending.offer(bytes);
    }

    private void send() {
        while (!Thread.currentThread().isInterrupted()) {
            try {
                InetAddress loopback = InetAddress.getByName("127.0.0.1");
                try (DatagramSocket socket = new DatagramSocket(0, loopback)) {
                    while (true) {
                        byte[] bytes = pending.take();
                        socket.send(new DatagramPacket(bytes, bytes.length, loopback, port));
                    }
                }
            } catch (IOException | SecurityException failure) {
                try {
                    Thread.sleep(1000);
                } catch (InterruptedException stop) {
                    return;
                }
            } catch (InterruptedException stop) {
                return;
            }
        }
    }
}
