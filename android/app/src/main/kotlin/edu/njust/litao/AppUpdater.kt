package edu.njust.litao

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.widget.FrameLayout
import android.widget.ProgressBar
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import kotlin.concurrent.thread

/** 从 CNB 仓库 dist 分支检查、下载并安装新版本（由 deploy/publish_cnb.py 发布）。 */
class AppUpdater(private val activity: Activity) {

    private class Release(
        val versionCode: Long,
        val versionName: String,
        val minVersionCode: Long,
        val notes: String,
        val sha256: String,
        val size: Long
    )

    private class CancelledException : IOException()

    private val prefs = activity.getSharedPreferences("litao_update", Activity.MODE_PRIVATE)
    private val localVersionCode: Long =
        PackageInfoCompat.getLongVersionCode(activity.packageManager.getPackageInfo(activity.packageName, 0))

    private var isBusy = false
    private var pendingApk: File? = null

    /** manual 为 true 时（用户点了“检查更新”）会提示结果，并忽略“稍后再说”的记录。须在主线程调用。 */
    fun check(manual: Boolean) {
        if (isBusy) return
        isBusy = true
        if (manual) toast("正在检查更新…")
        thread {
            val release = try {
                fetchRelease()
            } catch (_: Exception) {
                null
            }
            onUi {
                isBusy = false
                when {
                    release == null -> if (manual) toast("检查更新失败，请稍后再试")
                    release.versionCode <= localVersionCode -> if (manual) toast("当前已是最新版本")
                    manual || isForced(release) || !isSnoozed(release) -> showUpdateDialog(release)
                }
            }
        }
    }

    /** 用户从“允许安装未知应用”设置页返回后，继续安装。 */
    fun onResume() {
        val apk = pendingApk ?: return
        pendingApk = null
        if (canInstall()) launchInstaller(apk)
    }

    private fun isForced(release: Release) = localVersionCode < release.minVersionCode

    private fun isSnoozed(release: Release) =
        prefs.getLong(KEY_SNOOZE_CODE, 0) == release.versionCode &&
            System.currentTimeMillis() - prefs.getLong(KEY_SNOOZE_AT, 0) in 0 until SNOOZE_MS

    private fun fetchRelease(): Release {
        val conn = open(MANIFEST_URL)
        try {
            val json = JSONObject(conn.inputStream.bufferedReader().readText())
            return Release(
                versionCode = json.getLong("versionCode"),
                versionName = json.getString("versionName"),
                minVersionCode = json.optLong("minVersionCode", 1),
                notes = json.optString("releaseNotes"),
                sha256 = json.getString("sha256"),
                size = json.optLong("size")
            )
        } finally {
            conn.disconnect()
        }
    }

    private fun showUpdateDialog(release: Release) {
        val builder = AlertDialog.Builder(activity)
            .setTitle("发现新版本 v${release.versionName}")
            .setMessage(release.notes)
            .setCancelable(false)
            .setPositiveButton("立即更新") { _, _ -> download(release) }
        if (!isForced(release)) {
            builder.setNegativeButton("稍后再说") { _, _ ->
                prefs.edit()
                    .putLong(KEY_SNOOZE_CODE, release.versionCode)
                    .putLong(KEY_SNOOZE_AT, System.currentTimeMillis())
                    .apply()
            }
        }
        builder.show()
    }

    private fun download(release: Release) {
        isBusy = true
        val bar = ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal).apply { max = 100 }
        val pad = (24 * activity.resources.displayMetrics.density).toInt()
        val frame = FrameLayout(activity).apply {
            setPadding(pad, pad, pad, 0)
            addView(bar)
        }
        var isCancelled = false
        val dialog = AlertDialog.Builder(activity)
            .setTitle("正在下载 v${release.versionName}")
            .setView(frame)
            .setCancelable(false)
            .setNegativeButton("取消") { _, _ -> isCancelled = true }
            .show()

        thread {
            var apk: File? = null
            var error: String? = null
            try {
                apk = downloadApk(release) { percent ->
                    if (isCancelled || activity.isDestroyed) throw CancelledException()
                    activity.runOnUiThread { bar.progress = percent }
                }
            } catch (_: CancelledException) {
            } catch (e: Exception) {
                error = e.message ?: "网络异常"
            }
            onUi {
                isBusy = false
                dialog.dismiss()
                when {
                    isCancelled -> if (isForced(release)) showUpdateDialog(release)
                    apk != null -> install(apk)
                    else -> showFailure(release, error)
                }
            }
        }
    }

    private fun showFailure(release: Release, error: String?) {
        AlertDialog.Builder(activity)
            .setTitle("更新失败")
            .setMessage(error)
            .setCancelable(false)
            .setPositiveButton("重试") { _, _ -> download(release) }
            .setNegativeButton("取消") { _, _ -> if (isForced(release)) showUpdateDialog(release) }
            .show()
    }

    private fun downloadApk(release: Release, onProgress: (Int) -> Unit): File {
        val dir = File(activity.cacheDir, "updates").apply { mkdirs() }
        val apk = File(dir, "litao.apk")
        if (apk.isFile && sha256(apk).equals(release.sha256, ignoreCase = true)) return apk

        val conn = open(APK_URL)
        try {
            val total = release.size // CNB 分块传输，响应里没有 Content-Length
            conn.inputStream.use { input ->
                apk.outputStream().use { output ->
                    val buffer = ByteArray(BUFFER_SIZE)
                    var done = 0L
                    while (true) {
                        val n = input.read(buffer)
                        if (n < 0) break
                        output.write(buffer, 0, n)
                        done += n
                        onProgress(if (total > 0) (done * 100 / total).toInt() else 0)
                    }
                }
            }
        } finally {
            conn.disconnect()
        }
        if (!sha256(apk).equals(release.sha256, ignoreCase = true)) {
            apk.delete()
            throw IOException("安装包校验不通过，请重试")
        }
        return apk
    }

    private fun canInstall() =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.O || activity.packageManager.canRequestPackageInstalls()

    private fun install(apk: File) {
        if (canInstall()) {
            launchInstaller(apk)
            return
        }
        AlertDialog.Builder(activity)
            .setTitle("需要安装权限")
            .setMessage("请在接下来的页面允许理淘安装应用，返回后会自动继续更新。")
            .setPositiveButton("去开启") { _, _ ->
                pendingApk = apk
                try {
                    activity.startActivity(
                        Intent(
                            Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:${activity.packageName}")
                        )
                    )
                } catch (_: Exception) {
                    pendingApk = null
                    toast("无法打开设置，请手动允许理淘安装应用")
                }
            }
            .setNegativeButton("取消", null)
            .show()
    }

    private fun launchInstaller(apk: File) {
        val uri = FileProvider.getUriForFile(activity, "${activity.packageName}.fileprovider", apk)
        try {
            activity.startActivity(
                Intent(Intent.ACTION_VIEW)
                    .setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            )
        } catch (_: Exception) {
            toast("无法打开系统安装程序")
        }
    }

    private fun open(url: String): HttpURLConnection {
        val conn = (URL(url).openConnection() as HttpURLConnection).apply {
            connectTimeout = TIMEOUT_MS
            readTimeout = TIMEOUT_MS
            useCaches = false
        }
        if (conn.responseCode != HttpURLConnection.HTTP_OK) {
            val code = conn.responseCode
            conn.disconnect()
            throw IOException("下载服务器返回 HTTP $code")
        }
        return conn
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buffer = ByteArray(BUFFER_SIZE)
            while (true) {
                val n = input.read(buffer)
                if (n < 0) break
                digest.update(buffer, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    private fun onUi(block: () -> Unit) = activity.runOnUiThread {
        if (!activity.isFinishing && !activity.isDestroyed) block()
    }

    private fun toast(text: String) = Toast.makeText(activity, text, Toast.LENGTH_SHORT).show()

    private companion object {
        const val DIST_URL = "https://cnb.cool/CJJJYY/Litao/-/git/raw/dist"
        const val MANIFEST_URL = "$DIST_URL/update.json"
        const val APK_URL = "$DIST_URL/litao-njust.apk"
        const val TIMEOUT_MS = 15_000
        const val BUFFER_SIZE = 64 * 1024
        const val SNOOZE_MS = 24 * 60 * 60 * 1000L
        const val KEY_SNOOZE_CODE = "snooze_code"
        const val KEY_SNOOZE_AT = "snooze_at"
    }
}
