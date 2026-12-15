package io.github.ananduep93.dropbridge;

import java.net.*;
import java.util.regex.*;

final class Pair {
    private static final Pattern URL = Pattern.compile("http://([0-9]{1,3}(?:\\.[0-9]{1,3}){3}):([0-9]{1,5})/#([a-zA-Z0-9_-]{32})");
    final String origin, token;
    final URL upload;
    private Pair(String origin, String token) throws MalformedURLException {
        this.origin = origin;
        this.token = token;
        this.upload = new URL(origin + "/upload");
    }
    static Pair parse(String input) throws IllegalArgumentException {
        Matcher m = URL.matcher(input.trim());
        String error = "Scan or paste the pairing link shown on the Windows receiver.";
        if (!m.matches()) throw new IllegalArgumentException(error);
        String[] parts = m.group(1).split("\\.");
        int[] ip = new int[4];
        for (int i = 0; i < 4; i++) {
            ip[i] = Integer.parseInt(parts[i]);
            if (ip[i] > 255 || !parts[i].equals(Integer.toString(ip[i]))) throw new IllegalArgumentException(error);
        }
        if (!(ip[0] == 10 || ip[0] == 172 && ip[1] >= 16 && ip[1] <= 31 || ip[0] == 192 && ip[1] == 168)) {
            throw new IllegalArgumentException("DropBridge only pairs with private Wi-Fi addresses.");
        }
        int port = Integer.parseInt(m.group(2));
        if (port < 1 || port > 65535) throw new IllegalArgumentException(error);
        try { return new Pair("http://" + m.group(1) + ":" + port, m.group(3)); }
        catch (MalformedURLException e) { throw new IllegalArgumentException(error); }
    }
}
