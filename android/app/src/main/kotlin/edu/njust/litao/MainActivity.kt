package edu.njust.litao

import android.annotation.SuppressLint
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.net.Uri
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.SslErrorHandler
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

private const val DEFAULT_SERVER_URL = "https://115.29.229.178"
private const val OLD_SERVER_URL = "http://115.29.229.178:8080"

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var progressBar: ProgressBar
    private lateinit var topSpacer: View
    private lateinit var bottomSpacer: View
    private lateinit var updater: AppUpdater
    private var filePathCallback: ValueCallback<Array<Uri>>? = null
    private var cameraPhotoUri: Uri? = null
    private var lastBackPressedAt = 0L

    private val prefs by lazy { getSharedPreferences("litao_prefs", MODE_PRIVATE) }

    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val callback = filePathCallback
        filePathCallback = null
        val pendingCam = cameraPhotoUri
        cameraPhotoUri = null
        if (callback == null) return@registerForActivityResult

        val data = result.data
        val uris = mutableListOf<Uri>()
        if (result.resultCode == RESULT_OK) {
            val clip = data?.clipData
            if (clip != null) {
                for (i in 0 until clip.itemCount) {
                    clip.getItemAt(i)?.uri?.let { uris.add(it) }
                }
            } else if (data?.data != null) {
                data.data?.let { uris.add(it) }
            } else if (pendingCam != null) {
                uris.add(pendingCam)
            }
        }
        callback.onReceiveValue(uris.toTypedArray())
    }

    private fun updateTopSpacerColor(url: String?) {
        val color = when {
            url == null || url.contains("/home.html") -> Color.parseColor("#F2E6F7")
            url.contains("connect.html") -> Color.parseColor("#F8F6FA")
            else -> Color.WHITE
        }
        topSpacer.setBackgroundColor(color)
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowCompat.getInsetsController(window, window.decorView).apply {
            isAppearanceLightStatusBars = true
            isAppearanceLightNavigationBars = true
        }

        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.WHITE)
        }

        topSpacer = View(this).apply {
            setBackgroundColor(Color.parseColor("#F2E6F7"))
        }
        container.addView(
            topSpacer,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0)
        )

        val contentFrame = FrameLayout(this)
        webView = WebView(this)
        contentFrame.addView(
            webView,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )

        val barHeight = (3 * resources.displayMetrics.density).toInt().coerceAtLeast(4)
        progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            visibility = View.GONE
            progressTintList = ColorStateList.valueOf(Color.parseColor("#7A288A"))
            progressBackgroundTintList = ColorStateList.valueOf(Color.TRANSPARENT)
        }
        contentFrame.addView(
            progressBar,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                barHeight,
                Gravity.TOP
            )
        )
        container.addView(
            contentFrame,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)
        )

        bottomSpacer = View(this).apply {
            setBackgroundColor(Color.WHITE)
        }
        container.addView(
            bottomSpacer,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0)
        )

        ViewCompat.setOnApplyWindowInsetsListener(container) { v, windowInsets ->
            val insets = windowInsets.getInsets(
                WindowInsetsCompat.Type.systemBars() or
                    WindowInsetsCompat.Type.displayCutout() or
                    WindowInsetsCompat.Type.ime()
            )
            val topLp = topSpacer.layoutParams
            if (topLp.height != insets.top) {
                topLp.height = insets.top
                topSpacer.layoutParams = topLp
            }
            val botLp = bottomSpacer.layoutParams
            if (botLp.height != insets.bottom) {
                botLp.height = insets.bottom
                bottomSpacer.layoutParams = botLp
            }
            v.setPadding(insets.left, 0, insets.right, 0)
            WindowInsetsCompat.CONSUMED
        }

        setContentView(container)

        val cookieManager = CookieManager.getInstance()
        cookieManager.setAcceptCookie(true)
        cookieManager.setAcceptThirdPartyCookies(webView, true)

        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            allowFileAccess = true
            cacheMode = WebSettings.LOAD_DEFAULT
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            userAgentString = "$userAgentString LitaoAndroidApp/1.0"
        }

        webView.addJavascriptInterface(LitaoBridge(), "LitaoNative")

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url.toString()
                if (url.startsWith("http://") || url.startsWith("https://") || url.startsWith("file://")) {
                    return false
                }
                return try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    true
                } catch (_: Exception) {
                    true
                }
            }

            override fun doUpdateVisitedHistory(view: WebView, url: String?, isReload: Boolean) {
                super.doUpdateVisitedHistory(view, url, isReload)
                updateTopSpacerColor(url)
            }

            override fun onPageFinished(view: WebView, url: String?) {
                super.onPageFinished(view, url)
                updateTopSpacerColor(url)
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                handler.cancel()
                view.loadUrl("file:///android_asset/connect.html?err=ssl")
            }

            override fun onReceivedError(
                view: WebView,
                request: WebResourceRequest,
                error: WebResourceError
            ) {
                if (request.isForMainFrame) {
                    val url = request.url.toString()
                    if (!url.startsWith("file:///android_asset/")) {
                        view.loadUrl("file:///android_asset/connect.html?err=1")
                    }
                }
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView, newProgress: Int) {
                if (newProgress in 1..99) {
                    progressBar.visibility = View.VISIBLE
                    progressBar.progress = newProgress
                } else {
                    progressBar.visibility = View.GONE
                }
            }

            override fun onShowFileChooser(
                webView: WebView,
                filePathCallback: ValueCallback<Array<Uri>>,
                fileChooserParams: FileChooserParams
            ): Boolean {
                this@MainActivity.filePathCallback?.onReceiveValue(null)
                this@MainActivity.filePathCallback = filePathCallback
                cameraPhotoUri = null

                val galleryIntent = Intent(Intent.ACTION_GET_CONTENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "image/*"
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                }

                val extraIntents = mutableListOf<Intent>()
                try {
                    val camDir = File(cacheDir, "camera").apply { mkdirs() }
                    val photoFile = File.createTempFile("litao_cam_", ".jpg", camDir)
                    val photoUri = FileProvider.getUriForFile(
                        this@MainActivity,
                        "${packageName}.fileprovider",
                        photoFile
                    )
                    val camIntent = Intent(MediaStore.ACTION_IMAGE_CAPTURE).apply {
                        putExtra(MediaStore.EXTRA_OUTPUT, photoUri)
                        addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                    }
                    if (camIntent.resolveActivity(packageManager) != null) {
                        cameraPhotoUri = photoUri
                        extraIntents.add(camIntent)
                    }
                } catch (_: Exception) {
                    cameraPhotoUri = null
                }

                val chooser = Intent.createChooser(galleryIntent, "拍照或选择实拍图片").apply {
                    if (extraIntents.isNotEmpty()) {
                        putExtra(Intent.EXTRA_INITIAL_INTENTS, extraIntents.toTypedArray())
                    }
                }
                return try {
                    fileChooserLauncher.launch(chooser)
                    true
                } catch (_: Exception) {
                    this@MainActivity.filePathCallback = null
                    cameraPhotoUri = null
                    false
                }
            }
        }

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.canGoBack()) {
                    webView.goBack()
                } else {
                    val now = System.currentTimeMillis()
                    if (now - lastBackPressedAt < 2000) {
                        finish()
                    } else {
                        lastBackPressedAt = now
                        Toast.makeText(this@MainActivity, "再按一次退出理淘", Toast.LENGTH_SHORT).show()
                    }
                }
            }
        })

        webView.loadUrl("${getCurrentServerUrl()}/home.html")

        updater = AppUpdater(this)
        if (savedInstanceState == null) updater.check(manual = false)
    }

    override fun onResume() {
        super.onResume()
        updater.onResume()
    }

    override fun onPause() {
        super.onPause()
        CookieManager.getInstance().flush()
    }

    private fun isEmulator(): Boolean {
        val fp = Build.FINGERPRINT.lowercase()
        val model = Build.MODEL.lowercase()
        return fp.contains("generic") || fp.contains("emulator") ||
            model.contains("emulator") || model.contains("sdk_gphone") ||
            model.contains("android sdk built for")
    }

    private fun getCurrentServerUrl(): String {
        val saved = prefs.getString("server_url", null)?.trim()?.trimEnd('/')
        // 旧版保存过的明文地址也换成 HTTPS
        if (!saved.isNullOrEmpty() && saved != OLD_SERVER_URL) return saved
        return DEFAULT_SERVER_URL
    }

    inner class LitaoBridge {
        @JavascriptInterface
        fun isAndroidApp(): Boolean = true

        @JavascriptInterface
        fun getVersionCode(): Int {
            return try {
                val pkgInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    packageManager.getPackageInfo(
                        packageName,
                        android.content.pm.PackageManager.PackageInfoFlags.of(0)
                    )
                } else {
                    @Suppress("DEPRECATION")
                    packageManager.getPackageInfo(packageName, 0)
                }
                PackageInfoCompat.getLongVersionCode(pkgInfo).toInt()
            } catch (_: Exception) {
                8
            }
        }

        @JavascriptInterface
        fun getVersionName(): String {
            return try {
                val pkgInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    packageManager.getPackageInfo(
                        packageName,
                        android.content.pm.PackageManager.PackageInfoFlags.of(0)
                    )
                } else {
                    @Suppress("DEPRECATION")
                    packageManager.getPackageInfo(packageName, 0)
                }
                pkgInfo.versionName ?: "1.3.2"
            } catch (_: Exception) {
                "1.3.2"
            }
        }

        @JavascriptInterface
        fun checkUpdate() {
            runOnUiThread { updater.check(manual = true) }
        }

        @JavascriptInterface
        fun openExternalUrl(rawUrl: String) {
            val clean = rawUrl.trim()
            val target = when {
                clean.startsWith("http://") || clean.startsWith("https://") -> clean
                clean.startsWith("/") -> "${getCurrentServerUrl()}$clean"
                else -> "${getCurrentServerUrl()}/$clean"
            }
            try {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target)))
            } catch (_: Exception) {}
        }

        @JavascriptInterface
        fun getServerUrl(): String = getCurrentServerUrl()

        @JavascriptInterface
        fun setServerUrl(rawUrl: String) {
            val clean = rawUrl.trim().trimEnd('/')
            if (clean.startsWith("http://") || clean.startsWith("https://")) {
                prefs.edit().putString("server_url", clean).apply()
                runOnUiThread {
                    webView.loadUrl("$clean/home.html")
                }
            }
        }

        @JavascriptInterface
        fun openServerConfig() {
            runOnUiThread {
                webView.loadUrl("file:///android_asset/connect.html")
            }
        }

        @JavascriptInterface
        fun testServer(rawUrl: String): String {
            val clean = rawUrl.trim().trimEnd('/')
            val res = JSONObject()
            var conn: HttpURLConnection? = null
            return try {
                conn = (URL("$clean/api/health").openConnection() as HttpURLConnection).apply {
                    connectTimeout = 4000
                    readTimeout = 4000
                    requestMethod = "GET"
                }
                val code = conn.responseCode
                val body = conn.inputStream.bufferedReader().readText()
                val ok = code in 200..299 && body.contains("\"ok\":true")
                res.put("ok", ok)
                res.put("detail", if (ok) "后端服务正常 (HTTP $code)" else "异常响应 HTTP $code")
                res.toString()
            } catch (e: Exception) {
                res.put("ok", false)
                res.put("detail", e.message ?: "无法访问服务器")
                res.toString()
            } finally {
                conn?.disconnect()
            }
        }
    }
}
