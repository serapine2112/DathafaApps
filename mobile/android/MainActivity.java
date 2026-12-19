package id.dathafa.apps;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.print.PrintManager;
import android.provider.MediaStore;
import android.util.Base64;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.CookieManager;
import android.webkit.WebResourceError;
import android.app.AlertDialog;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Arrays;
import java.util.Collections;

public final class MainActivity extends Activity {
    private static final String HOST = "dathafaapps.pythonanywhere.com";
    private static final String HOME = "https://" + HOST + "/app-v3";
    private static final int CHOOSE = 101, CAPTURE = 102, CAMERA_STILL = 103, CAMERA_LIVE = 104;
    private static final int GRANTS = Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
    private WebView web;
    private boolean errorShowing;
    private ValueCallback<Uri[]> pendingFile;
    private Uri snapshot;
    private PermissionRequest pendingVideo;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        PhotoProvider.clean(this);
        getWindow().setDecorFitsSystemWindows(false);
        FrameLayout container = new FrameLayout(this);
        container.setBackgroundColor(0xfff5f8f6);
        container.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets safe = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime() |
                WindowInsets.Type.displayCutout());
            view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            return WindowInsets.CONSUMED;
        });
        web = new WebView(this);
        web.setBackgroundColor(0xfff5f8f6);
        web.setScrollBarStyle(View.SCROLLBARS_INSIDE_OVERLAY);
        container.addView(web, FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT);
        setContentView(container);
        int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS |
            WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
        getWindow().getInsetsController().setSystemBarsAppearance(light, light);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setSupportMultipleWindows(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
        web.setWebViewClient(new LocalClient());
        web.setWebChromeClient(new CameraClient());
        web.addJavascriptInterface(new NativeActions(), "DathafaAndroid");
        if (Build.VERSION.SDK_INT >= 33) registerBack();
        CookieManager.getInstance().removeSessionCookies(removed -> {
            if (!isDestroyed()) web.loadUrl(HOME);
        });
    }

    @android.annotation.TargetApi(33)
    private void registerBack() {
        getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
            android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::navigateBack);
    }

    private void navigateBack() {
        web.evaluateJavascript("(function(){var d=document.querySelector('dialog[open]');" +
            "if(d){if(d.dispatchEvent(new Event('cancel',{cancelable:true})))d.close('cancel');return true;}" +
            "var r=document.getElementById('report'),s=document.getElementById('screen');" +
            "if(r&&s&&!s.hidden&&!r.hidden){document.getElementById('edit').click();return true;}" +
            "return false;})()", handled -> {
                if ("true".equals(handled) || isDestroyed()) return;
                if (web.canGoBack()) web.goBack();
                else moveTaskToBack(true);
            });
    }
    @Override public void onBackPressed() { navigateBack(); }

    private static boolean local(Uri url) {
        return "https".equals(url.getScheme()) && HOST.equals(url.getAuthority());
    }

    private void retry(String message) {
        if (isDestroyed() || isFinishing() || errorShowing) return;
        errorShowing = true;
        AlertDialog alert = new AlertDialog.Builder(this)
            .setTitle("DathafaApps")
            .setMessage(message)
            .setCancelable(false)
            .setPositiveButton("Coba lagi", (dialog, which) -> web.loadUrl(HOME))
            .setNegativeButton("Tutup", (dialog, which) -> finish()).create();
        alert.setOnDismissListener(d -> errorShowing = false);
        alert.show();
    }

    private final class LocalClient extends WebViewClient {
        @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame()) retry("Tidak dapat membuka aplikasi. Periksa sambungan internet.");
        }
        @Override public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
            if (request.isForMainFrame()) retry("Server belum siap. Minta admin memperbarui DathafaApps ke versi akun.");
        }
        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            String path = url.getPath();
            if (local(url) && path != null && ("/app-v3".equals(path) ||
                    (!request.isForMainFrame() && (path.startsWith("/api/") || path.startsWith("/static/") ||
                    path.equals("/sw.js") || path.equals("/index.html") || path.equals("/manifest.webmanifest") ||
                    path.equals("/contoh/ayam.jpg"))))) return null;
            return new WebResourceResponse("text/plain", "UTF-8", 403, "Forbidden",
                Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
        }

        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (local(url) && "/app-v3".equals(url.getPath())) return false;
            if (request.isForMainFrame() && "https".equals(url.getScheme()) && url.getHost() != null) {
                try { startActivity(new Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE)); }
                catch (RuntimeException ex) { toast("Browser tidak tersedia untuk membuka jurnal."); }
            }
            return true;
        }
    }

    private boolean hasCamera() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    private final class CameraClient extends WebChromeClient {
        @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                                    FileChooserParams params) {
            if (pendingFile != null) completeFile(null);
            pendingFile = callback;
            if (params.isCaptureEnabled()) {
                if (hasCamera()) launchCamera();
                else requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA_STILL);
            } else {
                Intent choose = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
                try { startActivityForResult(choose, CHOOSE); }
                catch (RuntimeException ex) {
                    toast("Galeri tidak tersedia.");
                    completeFile(null);
                }
            }
            return true;
        }

        @Override public void onPermissionRequest(PermissionRequest request) {
            if (!local(request.getOrigin()) || pendingVideo != null ||
                !Arrays.asList(request.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) {
                request.deny();
                return;
            }
            if (hasCamera()) request.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            else {
                pendingVideo = request;
                requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA_LIVE);
            }
        }

        @Override public void onPermissionRequestCanceled(PermissionRequest request) {
            if (pendingVideo == request) pendingVideo = null;
        }
    }

    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(code, permissions, results);
        if (code == CAMERA_STILL && pendingFile != null) {
            if (hasCamera()) launchCamera();
            else {
                toast("Izin kamera ditolak. Pilih foto dari galeri.");
                completeFile(null);
            }
        } else if (code == CAMERA_LIVE && pendingVideo != null) {
            if (hasCamera()) pendingVideo.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            else pendingVideo.deny();
            pendingVideo = null;
        }
    }

    private void launchCamera() {
        try {
            snapshot = PhotoProvider.create(this);
            Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                .putExtra(MediaStore.EXTRA_OUTPUT, snapshot).addFlags(GRANTS);
            intent.setClipData(ClipData.newRawUri("Foto", snapshot));
            startActivityForResult(intent, CAPTURE);
        } catch (IOException | RuntimeException ex) {
            completeFile(null);
            toast("Kamera tidak tersedia. Pilih foto dari galeri.");
        }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code != CHOOSE && code != CAPTURE) return;
        Uri selected = null;
        if (result == RESULT_OK) {
            if (code == CAPTURE && snapshot != null && PhotoProvider.resolve(this, snapshot).length() > 0) {
                selected = snapshot;
            } else if (code == CHOOSE && data != null && data.getData() != null) {
                Uri uri = data.getData();
                try {
                    String type = "content".equals(uri.getScheme()) ? getContentResolver().getType(uri) : null;
                    if (type != null && type.startsWith("image/")) selected = uri;
                } catch (RuntimeException denied) {  }
            }
            if (selected == null) toast("Foto tidak dapat dibuka.");
        }
        completeFile(selected);
    }

    private void completeFile(Uri selected) {
        if (snapshot != null) {
            revokeUriPermission(snapshot, GRANTS);
            if (selected == null) PhotoProvider.resolve(this, snapshot).delete();
            snapshot = null;
        }
        ValueCallback<Uri[]> callback = pendingFile;
        pendingFile = null;
        if (callback != null) callback.onReceiveValue(selected == null ? null : new Uri[]{selected});
    }

    private void toast(String message) {
        runOnUiThread(() -> Toast.makeText(this, message, Toast.LENGTH_LONG).show());
    }

    public final class NativeActions {
        @JavascriptInterface public boolean save(String filename, String base64) {
            if (filename == null || base64 == null || base64.isEmpty() || base64.length() > 64 * 1024 * 1024
                || !filename.matches("[a-zA-Z0-9][a-zA-Z0-9._() -]{0,145}\\.(xls|txt|json)")) {
                toast("Nama atau ukuran berkas tidak valid.");
                return false;
            }
            String type = filename.endsWith(".xls") ? "application/vnd.ms-excel"
                : filename.endsWith(".json") ? "application/json" : "text/plain";
            Uri file = null;
            try {
                byte[] content = Base64.decode(base64, Base64.DEFAULT);
                ContentValues values = new ContentValues();
                values.put(MediaStore.MediaColumns.DISPLAY_NAME, filename);
                values.put(MediaStore.MediaColumns.MIME_TYPE, type);
                values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/DathafaApps");
                values.put(MediaStore.MediaColumns.IS_PENDING, 1);
                file = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                if (file == null) throw new IOException();
                try (OutputStream stream = getContentResolver().openOutputStream(file)) {
                    if (stream == null) throw new IOException();
                    stream.write(content);
                }
                values.clear();
                values.put(MediaStore.MediaColumns.IS_PENDING, 0);
                if (getContentResolver().update(file, values, null, null) != 1) throw new IOException();
                toast("Tersimpan di Download/DathafaApps.");
                return true;
            } catch (IOException | RuntimeException ex) {
                if (file != null) {
                    try { getContentResolver().delete(file, null, null); }
                    catch (RuntimeException ignored) { }
                }
                toast("Unduhan gagal. Periksa ruang penyimpanan.");
                return false;
            }
        }

        @JavascriptInterface public void share(String text) {
            if (text == null || text.length() > 100000) return;
            runOnUiThread(() -> {
                Intent intent = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text);
                try { startActivity(Intent.createChooser(intent, "Bagikan laporan")); }
                catch (RuntimeException ex) { toast("Aplikasi berbagi tidak tersedia."); }
            });
        }

        @JavascriptInterface public void printReport() {
            runOnUiThread(() -> {
                PrintManager manager = getSystemService(PrintManager.class);
                if (manager == null) { toast("Pencetakan tidak didukung perangkat."); return; }
                String name = "DathafaApps - Laporan";
                try { manager.print(name, web.createPrintDocumentAdapter(name), null); }
                catch (RuntimeException ex) { toast("Tidak dapat mencetak laporan."); }
            });
        }
    }

    @Override protected void onPause() {
        web.evaluateJavascript("if(typeof stopCamera==='function'&&document.querySelector('video')?.srcObject)stopCamera();", null);
        CookieManager.getInstance().flush();
        web.onPause();
        super.onPause();
    }
    @Override protected void onResume() {
        super.onResume();
        web.onResume();
    }
    @Override protected void onDestroy() {
        if (pendingFile != null) completeFile(null);
        if (pendingVideo != null) pendingVideo.deny();
        web.removeJavascriptInterface("DathafaAndroid");
        web.destroy();
        super.onDestroy();
    }
}
