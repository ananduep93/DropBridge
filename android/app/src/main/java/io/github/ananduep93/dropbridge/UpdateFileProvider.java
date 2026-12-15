package io.github.ananduep93.dropbridge;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;

/**
 * Hands the one downloaded update APK to Android's installer, read-only. It isn't exported:
 * the installer can read it only through the one-time permission the app grants when it opens
 * the install screen. No other file can be reached through it.
 */
public final class UpdateFileProvider extends ContentProvider {
    static Uri uri(android.content.Context c) {
        return Uri.parse("content://" + c.getPackageName() + ".update/" + Updater.FILE);
    }

    private File apk() {
        return new File(Updater.dir(getContext()), Updater.FILE);
    }

    private void check(Uri uri) throws FileNotFoundException {
        if (!("/" + Updater.FILE).equals(uri.getPath())) throw new FileNotFoundException();
    }

    @Override public boolean onCreate() { return true; }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        check(uri);
        if (!"r".equals(mode)) throw new FileNotFoundException("Read only");
        return ParcelFileDescriptor.open(apk(), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public String getType(Uri uri) { return "application/vnd.android.package-archive"; }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
        try { check(uri); } catch (FileNotFoundException e) { return null; }
        MatrixCursor cursor = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        cursor.addRow(new Object[]{"DropBridge-update.apk", apk().length()});
        return cursor;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String selection, String[] args) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) { throw new UnsupportedOperationException(); }
}
