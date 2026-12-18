package com.huanghe.patrol;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.DownloadManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.KeyEvent;
import android.view.View;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ProgressBar;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

/**
 * 黄河护哨安卓壳：以 WebView 加载巡护系统页面。
 *
 * 服务器地址不写死：首次启动填写，之后保存在本地；
 * 长按页面可重新设置，方便公网隧道地址变化后直接改地址。
 */
public class MainActivity extends AppCompatActivity {

    private static final int REQUEST_FILE = 1001;
    private static final int REQUEST_CAMERA = 1002;

    private WebView webView;
    private ProgressBar progressBar;
    private View setupPanel;
    private EditText urlInput;
    private SharedPreferences prefs;
    private ValueCallback<Uri[]> fileCallback;
    private PermissionRequest pendingPermission;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        prefs = getSharedPreferences("patrol", MODE_PRIVATE);
        webView = findViewById(R.id.web_view);
        progressBar = findViewById(R.id.progress);
        setupPanel = findViewById(R.id.setup_panel);
        urlInput = findViewById(R.id.url_input);
        Button saveButton = findViewById(R.id.save_button);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setAllowFileAccess(false);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        // 局域网 http 地址也需要能加载
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !sameServer(request.getUrl());
            }
        });

        // WebView 内的文件下载（导出 Word 工单）交给系统下载器，完成后可在通知栏打开
        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            try {
                String fileName = "巡护工单_" + System.currentTimeMillis() + ".docx";
                DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
                request.setMimeType(mimeType);
                request.addRequestHeader("User-Agent", userAgent);
                request.setNotificationVisibility(
                        DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
                );
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName);
                } else {
                    request.setDestinationInExternalFilesDir(
                            MainActivity.this, Environment.DIRECTORY_DOWNLOADS, fileName
                    );
                }
                DownloadManager manager = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
                if (manager != null) {
                    manager.enqueue(request);
                    Toast.makeText(this, "开始下载工单，完成后可在通知栏打开", Toast.LENGTH_LONG).show();
                }
            } catch (Exception exception) {
                Toast.makeText(this, "下载失败：" + exception.getMessage(), Toast.LENGTH_LONG).show();
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progressBar.setProgress(newProgress);
                progressBar.setVisibility(newProgress >= 100 ? View.GONE : View.VISIBLE);
            }

            @Override
            public boolean onShowFileChooser(
                    WebView view,
                    ValueCallback<Uri[]> callback,
                    FileChooserParams params
            ) {
                if (fileCallback != null) {
                    fileCallback.onReceiveValue(null);
                }
                fileCallback = callback;
                Intent intent = params.createIntent();
                try {
                    startActivityForResult(intent, REQUEST_FILE);
                } catch (Exception exception) {
                    fileCallback = null;
                    Toast.makeText(MainActivity.this, "无法打开文件选择器", Toast.LENGTH_SHORT).show();
                    return false;
                }
                return true;
            }

            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> {
                    if (!sameServer(request.getOrigin()) ||
                        !java.util.Arrays.asList(request.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) {
                        request.deny();
                        return;
                    }
                    if (ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.CAMERA)
                            == PackageManager.PERMISSION_GRANTED) {
                        request.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
                    } else {
                        pendingPermission = request;
                        ActivityCompat.requestPermissions(
                                MainActivity.this,
                                new String[]{Manifest.permission.CAMERA},
                                REQUEST_CAMERA
                        );
                    }
                });
            }
        });

        saveButton.setOnClickListener(v -> {
            String url = urlInput.getText().toString().trim();
            if ((!url.startsWith("https://") && !url.startsWith("http://")) || Uri.parse(url).getHost() == null) {
                Toast.makeText(this, "请输入完整地址，如 https://xxx.trycloudflare.com", Toast.LENGTH_LONG).show();
                return;
            }
            prefs.edit().putString("server_url", url).apply();
            openSystem(url);
        });

        // 长按页面重新设置地址，避免隧道域名变化后必须重装
        webView.setOnLongClickListener(v -> {
            showSetup();
            return true;
        });

        String saved = prefs.getString("server_url", "");
        String fallback = BuildConfig.DEFAULT_URL == null ? "" : BuildConfig.DEFAULT_URL.trim();
        boolean hasFallback = fallback.startsWith("http") && !fallback.contains("example.");

        if (!saved.isEmpty()) {
            openSystem(saved);
        } else if (hasFallback) {
            prefs.edit().putString("server_url", fallback).apply();
            openSystem(fallback);
        } else {
            showSetup();
        }
    }

    private boolean sameServer(Uri uri) {
        Uri configured = Uri.parse(prefs.getString("server_url", ""));
        return uri != null && uri.getHost() != null &&
            ("https".equals(uri.getScheme()) || "http".equals(uri.getScheme())) &&
            uri.getScheme().equals(configured.getScheme()) &&
            uri.getHost().equalsIgnoreCase(configured.getHost()) &&
            uri.getPort() == configured.getPort();
    }

    private void openSystem(String url) {
        setupPanel.setVisibility(View.GONE);
        webView.setVisibility(View.VISIBLE);
        webView.loadUrl(url);
    }

    private void showSetup() {
        String current = webView.getUrl();
        urlInput.setText(current != null && current.startsWith("http") ? current : "https://");
        urlInput.setSelection(urlInput.getText().length());
        setupPanel.setVisibility(View.VISIBLE);
        webView.setVisibility(View.GONE);
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK
                && webView.getVisibility() == View.VISIBLE
                && webView.canGoBack()) {
            webView.goBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQUEST_FILE) {
            if (fileCallback == null) {
                return;
            }
            Uri[] results = null;
            if (resultCode == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int count = data.getClipData().getItemCount();
                    results = new Uri[count];
                    for (int index = 0; index < count; index++) {
                        results[index] = data.getClipData().getItemAt(index).getUri();
                    }
                } else if (data.getData() != null) {
                    results = new Uri[]{data.getData()};
                }
            }
            fileCallback.onReceiveValue(results);
            fileCallback = null;
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    public void onRequestPermissionsResult(
            int requestCode,
            @NonNull String[] permissions,
            @NonNull int[] grantResults
    ) {
        if (requestCode == REQUEST_CAMERA && pendingPermission != null) {
            boolean granted = grantResults.length > 0
                    && grantResults[0] == PackageManager.PERMISSION_GRANTED;
            if (granted && sameServer(pendingPermission.getOrigin())) {
                pendingPermission.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            } else {
                pendingPermission.deny();
            }
            pendingPermission = null;
            return;
        }
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.destroy();
        }
        super.onDestroy();
    }
}