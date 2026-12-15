package io.github.ananduep93.dropbridge;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Build;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Checks the latest GitHub release of DropBridge and downloads its APK. Android never installs an
 * app silently outside the Play Store, so the user still taps Install on Android's own screen.
 * The repository is public, so no GitHub sign-in or token is needed.
 */
final class Updater {
    static final String REPO = "ananduep93/DropBridge";
    private static final String LATEST = "https://api.github.com/repos/" + REPO + "/releases/latest";
    /** Only APKs from this repository's own releases are ever downloaded. */
    private static final String ALLOWED = "https://github.com/" + REPO.toLowerCase(Locale.ROOT) + "/releases/download/";
    private static final String APK_NAME = "DropBridge-Android.apk";
    private static final long MAX_APK = 50L * 1024 * 1024;
    static final String FILE = "update.apk";

    static final class Release {
        final String tag, notes, apkUrl; final int code;
        Release(String tag, int code, String notes, String apkUrl) { this.tag = tag; this.code = code; this.notes = notes; this.apkUrl = apkUrl; }
    }

    interface Progress { void update(long done, long total); }

    private Updater() {}

    /** "v1.2.3" becomes 10203. Returns -1 for tags that aren't versions. Must match android/build.sh. */
    static int codeOf(String tag) {
        String t = tag == null ? "" : tag.trim();
        if (t.startsWith("v") || t.startsWith("V")) t = t.substring(1);
        String[] parts = t.split("\\.", -1);
        if (parts.length < 1 || parts.length > 3) return -1;
        int[] n = new int[3];
        for (int i = 0; i < parts.length; i++) {
            if (!parts[i].matches("[0-9]{1,4}")) return -1;
            n[i] = Integer.parseInt(parts[i]);
        }
        if (n[1] > 99 || n[2] > 99) return -1;
        return n[0] * 10000 + n[1] * 100 + n[2];
    }

    @SuppressWarnings("deprecation")
    static int installedCode(Context c) {
        try { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionCode; }
        catch (PackageManager.NameNotFoundException e) { return Integer.MAX_VALUE; }
    }

    static String installedName(Context c) {
        try { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName; }
        catch (PackageManager.NameNotFoundException e) { return "?"; }
    }

    /** Returns the newer release, or null when this app is up to date. Throws with a message to show. */
    static Release check(Context c) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(LATEST).openConnection();
        conn.setConnectTimeout(10000); conn.setReadTimeout(10000);
        conn.setRequestProperty("Accept", "application/vnd.github+json");
        try {
            int status = conn.getResponseCode();
            if (status == 404) throw new IOException("No release has been published yet.");
            if (status != 200) throw new IOException("GitHub didn't answer (error " + status + "). Try again later.");
            String body;
            try (InputStream in = conn.getInputStream()) { body = new String(readAll(in, 512 * 1024), StandardCharsets.UTF_8); }
            JSONObject json = new JSONObject(body);
            if (json.optBoolean("draft") || json.optBoolean("prerelease")) return null;
            String tag = json.optString("tag_name");
            int code = codeOf(tag);
            if (code <= installedCode(c)) return null;
            JSONArray assets = json.optJSONArray("assets");
            String url = null;
            for (int i = 0; assets != null && i < assets.length(); i++) {
                JSONObject a = assets.getJSONObject(i);
                String u = a.optString("browser_download_url");
                if (APK_NAME.equals(a.optString("name")) && u.toLowerCase(Locale.ROOT).startsWith(ALLOWED)) { url = u; break; }
            }
            if (url == null) throw new IOException("Version " + tag + " is still being built. Try again in a few minutes.");
            String notes = json.optString("body");
            return new Release(tag, code, notes.length() > 600 ? notes.substring(0, 600) + "…" : notes, url);
        } catch (org.json.JSONException e) {
            throw new IOException("GitHub sent an answer DropBridge couldn't read.");
        } finally { conn.disconnect(); }
    }

    /** Android 7+ installs through UpdateFileProvider. Android 6's installer can only open a file link. */
    static File dir(Context c) {
        File base = Build.VERSION.SDK_INT >= 24 ? c.getCacheDir() : c.getExternalCacheDir();
        return new File(base == null ? c.getCacheDir() : base, "updates");
    }

    /** Downloads the APK into the app's private cache and checks it before anything is installed. */
    static File download(Context c, Release r, Progress progress) throws IOException {
        File dir = dir(c);
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException("Couldn't save the update.");
        File[] old = dir.listFiles();
        if (old != null) for (File f : old) f.delete();
        File out = new File(dir, FILE);
        HttpURLConnection conn = (HttpURLConnection) new URL(r.apkUrl).openConnection();
        conn.setConnectTimeout(15000); conn.setReadTimeout(30000); conn.setInstanceFollowRedirects(true);
        try {
            if (conn.getResponseCode() != 200) throw new IOException("Download failed (" + conn.getResponseCode() + ").");
            if (!conn.getURL().getProtocol().equals("https")) throw new IOException("Download wasn't secure, so it was stopped.");
            long total = conn.getContentLength();
            long done = 0;
            try (InputStream in = conn.getInputStream(); OutputStream os = new FileOutputStream(out)) {
                byte[] buf = new byte[65536];
                for (int n; (n = in.read(buf)) != -1; ) {
                    done += n;
                    if (done > MAX_APK) throw new IOException("The download is too large to be DropBridge.");
                    os.write(buf, 0, n);
                    progress.update(done, total);
                }
            }
            if (total > 0 && done != total) throw new IOException("The download was cut off. Try again.");
            verify(c, out, r);
            return out;
        } catch (IOException e) {
            out.delete();
            throw e;
        } finally { conn.disconnect(); }
    }

    /** The APK must be DropBridge, newer than this one, and signed with the same key. */
    @SuppressWarnings("deprecation")
    private static void verify(Context c, File apk, Release r) throws IOException {
        PackageManager pm = c.getPackageManager();
        int flags = PackageManager.GET_SIGNATURES | (Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : 0);
        PackageInfo update = pm.getPackageArchiveInfo(apk.getPath(), flags);
        if (update == null || !c.getPackageName().equals(update.packageName))
            throw new IOException("The downloaded file isn't DropBridge, so it wasn't installed.");
        if (update.versionCode <= installedCode(c))
            throw new IOException("The download isn't newer than this version.");
        PackageInfo mine;
        try { mine = pm.getPackageInfo(c.getPackageName(), flags); }
        catch (PackageManager.NameNotFoundException e) { throw new IOException("Couldn't check the update."); }
        // Android itself refuses an update signed with another key. This check only gives a clearer
        // message first; some Android versions don't report an archive's signer, so it skips then.
        String[] theirs = signers(update);
        if (theirs.length > 0 && !Arrays.equals(signers(mine), theirs))
            throw new IOException("This update is signed with a different key than your app. Uninstall DropBridge, then install "
                + r.tag + " from the GitHub release page.");
    }

    @SuppressWarnings("deprecation")
    private static String[] signers(PackageInfo p) {
        Signature[] s;
        if (Build.VERSION.SDK_INT >= 28 && p.signingInfo != null) {
            s = p.signingInfo.hasMultipleSigners() ? p.signingInfo.getApkContentsSigners() : p.signingInfo.getSigningCertificateHistory();
            if (!p.signingInfo.hasMultipleSigners() && s != null && s.length > 0) s = new Signature[]{s[s.length - 1]};
        } else s = p.signatures;
        if (s == null) return new String[0];
        String[] out = new String[s.length];
        for (int i = 0; i < s.length; i++) out[i] = s[i].toCharsString();
        Arrays.sort(out);
        return out;
    }

    private static byte[] readAll(InputStream in, int limit) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] b = new byte[8192];
        for (int n; (n = in.read(b)) != -1; ) {
            if (out.size() + n > limit) throw new IOException("GitHub's answer was too large.");
            out.write(b, 0, n);
        }
        return out.toByteArray();
    }
}
