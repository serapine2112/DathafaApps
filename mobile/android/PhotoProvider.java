package id.dathafa.apps;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.UUID;


public final class PhotoProvider extends ContentProvider {
    private static final String AUTHORITY = "id.dathafa.apps.camera";
    private static final String NAME = "capture-[a-f0-9-]{36}\\.jpg";

    static Uri create(Context context) throws IOException {
        File file = new File(context.getCacheDir(), "capture-" + UUID.randomUUID() + ".jpg");
        if (!file.createNewFile()) throw new IOException("Gagal menyiapkan foto.");
        return new Uri.Builder().scheme("content").authority(AUTHORITY).appendPath(file.getName()).build();
    }

    static void clean(Context context) {
        File[] files = context.getCacheDir().listFiles();
        if (files != null) for (File file : files) {
            if (file.getName().matches(NAME) && file.lastModified() < System.currentTimeMillis() - 3600000L) {
                file.delete();
            }
        }
    }

    static File resolve(Context context, Uri uri) {
        String name = uri.getLastPathSegment();
        if (!AUTHORITY.equals(uri.getAuthority()) || uri.getPathSegments().size() != 1
                || name == null || !name.matches(NAME)) throw new IllegalArgumentException("URI foto tidak sah.");
        return new File(context.getCacheDir(), name);
    }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { resolve(getContext(), uri); return "image/jpeg"; }
    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File file = resolve(getContext(), uri);
        if (!file.isFile()) throw new FileNotFoundException();
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.parseMode(mode));
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
        File file = resolve(getContext(), uri);
        String[] fields = projection != null ? projection :
            new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE };
        MatrixCursor cursor = new MatrixCursor(fields);
        MatrixCursor.RowBuilder row = cursor.newRow();
        for (String key : fields) {
            if (OpenableColumns.DISPLAY_NAME.equals(key)) row.add(file.getName());
            else if (OpenableColumns.SIZE.equals(key)) row.add(file.length());
            else row.add(null);
        }
        return cursor;
    }
    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues v, String where, String[] args) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String where, String[] args) { throw new UnsupportedOperationException(); }
}
