package com.awasign.mobile

import android.annotation.SuppressLint
import android.app.Dialog
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.TypedValue
import android.view.Gravity
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private val ioExecutor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())
    private var pendingImportMode = "replace"
    @Volatile private var isRunning = false
    @Volatile private var lastStep = "就绪"
    @Volatile private var lastSummary = ""
    @Volatile private var lastResults = JSONArray()
    private val logs = mutableListOf<String>()
    private val captchaLock = Any()
    @Volatile private var captchaPending: JSONObject? = null
    @Volatile private var captchaLatch: CountDownLatch? = null
    @Volatile private var captchaResult: JSONObject? = null

    @SuppressLint("SetJavaScriptEnabled")
    private fun showGeetestDialog(cid: String, gt: String, challenge: String, account: String) {
        mainHandler.post {
            val dialog = Dialog(this, android.R.style.Theme_DeviceDefault_NoActionBar)
            dialog.window?.apply {
                setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                setBackgroundDrawableResource(android.R.color.transparent)
            }

            val root = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setBackgroundColor(Color.parseColor("#131314"))
                layoutParams = ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT
                )
            }

            val topBar = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setBackgroundColor(Color.parseColor("#1e1f20"))
                setPadding(dp(14), dp(12), dp(10), dp(12))
            }
            val titleTv = TextView(this).apply {
                text = "米游社 1034 安全验证（$account）"
                setTextColor(Color.parseColor("#e3e3e3"))
                textSize = 15f
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            }
            val closeBtn = Button(this).apply {
                text = "跳过取消"
                textSize = 13f
                setTextColor(Color.parseColor("#e3e3e3"))
                setBackgroundColor(Color.parseColor("#2d2f31"))
                setOnClickListener {
                    finishCaptcha(cid, null)
                    dialog.dismiss()
                }
            }
            topBar.addView(titleTv)
            topBar.addView(closeBtn)

            val gtWv = WebView(this).apply {
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    0,
                    1f
                )
                setBackgroundColor(Color.parseColor("#131314"))
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = true
                settings.mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
                webViewClient = WebViewClient()
                webChromeClient = WebChromeClient()
            }

            class GtJsBridge {
                @JavascriptInterface
                fun onSolved(ch: String, va: String, sc: String) {
                    finishCaptcha(
                        cid,
                        JSONObject()
                            .put("geetest_challenge", ch)
                            .put("geetest_validate", va)
                            .put("geetest_seccode", sc)
                    )
                    mainHandler.post { if (dialog.isShowing) dialog.dismiss() }
                }

                @JavascriptInterface
                fun onCancel() {
                    finishCaptcha(cid, null)
                    mainHandler.post { if (dialog.isShowing) dialog.dismiss() }
                }
            }

            gtWv.addJavascriptInterface(GtJsBridge(), "GtBridge")

            val safeGt = JSONObject.quote(gt)
            val safeCh = JSONObject.quote(challenge)
            val html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<style>
  body{margin:0;background:#131314;color:#e3e3e3;font-family:sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;padding:20px;box-sizing:border-box}
  .card{width:100%;max-width:360px;background:#1e1f20;border:1px solid rgba(255,255,255,.12);border-radius:16px;padding:20px;text-align:center}
  .tip{font-size:13px;color:#9ca3af;line-height:1.6;margin-bottom:16px}
  #gt-holder{min-height:52px;display:flex;align-items:center;justify-content:center}
  #status{font-size:13px;color:#8ab4f8;margin-top:12px}
</style>
</head>
<body>
  <div class="card">
    <div class="tip">请完成下方极验滑块或点选验证，通过后将自动继续完成版区打卡。</div>
    <div id="gt-holder"><span style="font-size:13px;color:#9ca3af;">正在连接极验服务...</span></div>
    <div id="status"></div>
  </div>
<script>
(function(){
  var gt = $safeGt;
  var ch = $safeCh;
  var statusEl = document.getElementById("status");
  var holder = document.getElementById("gt-holder");
  var urls = [
    "https://static.geetest.com/static/js/gt.0.4.9.js",
    "https://static.geetest.com/static/tools/gt.js"
  ];
  function loadIdx(i){
    if(i >= urls.length){
      holder.innerHTML = "<span style='color:#f87171;font-size:13px;'>无法加载极验脚本，请检查网络或关闭 VPN 后重试</span>";
      return;
    }
    var s = document.createElement("script");
    s.src = urls[i];
    s.onload = function(){
      if(typeof window.initGeetest === "function"){ startGt(); }
      else { loadIdx(i+1); }
    };
    s.onerror = function(){ loadIdx(i+1); };
    document.head.appendChild(s);
  }
  function startGt(){
    statusEl.textContent = "正在弹出验证码...";
    window.initGeetest({
      gt: gt,
      challenge: ch,
      offline: false,
      new_captcha: true,
      https: true,
      product: "bind",
      width: "100%"
    }, function(captchaObj){
      holder.innerHTML = "<button id='retry-btn' style='padding:10px 18px;border-radius:10px;border:none;background:#4285f4;color:#fff;font-size:14px;'>点击重新弹出验证</button>";
      document.getElementById("retry-btn").onclick = function(){ captchaObj.verify(); };
      captchaObj.onReady(function(){
        statusEl.textContent = "请完成验证";
        captchaObj.verify();
      });
      captchaObj.onSuccess(function(){
        var v = captchaObj.getValidate();
        statusEl.textContent = "验证通过，正在继续签到...";
        GtBridge.onSolved(v.geetest_challenge || ch, v.geetest_validate || "", v.geetest_seccode || "");
      });
      captchaObj.onClose(function(){
        statusEl.textContent = "已关闭验证窗口，可点击上方按钮重弹或右上角跳过";
      });
      captchaObj.onError(function(err){
        statusEl.style.color = "#f87171";
        statusEl.textContent = "极验加载出错：" + (err && err.msg ? err.msg : "请检查网络/VPN");
      });
    });
  }
  loadIdx(0);
})();
</script>
</body>
</html>"""

            root.addView(topBar)
            root.addView(gtWv)
            dialog.setContentView(root)
            dialog.setOnDismissListener {
                finishCaptcha(cid, null)
                gtWv.destroy()
            }
            dialog.show()
            // 使用真实 https:// 域名作为 baseUrl，彻底解决 file:// 下极验协议相对 URL 加载失败卡死问题
            gtWv.loadDataWithBaseURL("https://webstatic.mihoyo.com/", html, "text/html", "UTF-8", null)
        }
    }

    private fun finishCaptcha(cid: String, result: JSONObject?) {
        synchronized(captchaLock) {
            val pending = captchaPending
            if (pending != null && (cid.isEmpty() || pending.optString("id") == cid)) {
                captchaResult = result
                captchaLatch?.countDown()
            }
        }
    }

    private fun requestCaptcha(gt: String, challenge: String, account: String): JSONObject? {
        val cid = UUID.randomUUID().toString().replace("-", "")
        val latch = CountDownLatch(1)
        synchronized(captchaLock) {
            captchaResult = null
            captchaLatch = latch
            captchaPending = JSONObject()
                .put("id", cid)
                .put("gt", gt)
                .put("challenge", challenge)
                .put("account", account)
            lastStep = "触发 1034 风控，请完成极验验证..."
        }
        showGeetestDialog(cid, gt, challenge, account)
        try {
            latch.await(120, TimeUnit.SECONDS)
        } catch (_: InterruptedException) {}
        synchronized(captchaLock) {
            val res = captchaResult
            captchaPending = null
            captchaLatch = null
            captchaResult = null
            return res
        }
    }

    private val configFile: File get() = File(filesDir, "config.json")

    private val exportLauncher = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri: Uri? ->
        if (uri != null) {
            try {
                contentResolver.openOutputStream(uri)?.use {
                    it.write(loadConfigJson().toString(2).toByteArray(Charsets.UTF_8))
                }
                evalJs("toast('配置已导出保存')")
            } catch (e: Exception) {
                evalJs("toast('导出失败：' + ${JSONObject.quote(e.message ?: "")})")
            }
        }
    }

    private val importLauncher = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri != null) {
            try {
                val txt = contentResolver.openInputStream(uri)?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
                val res = mergeOrReplaceConfig(JSONObject(txt.removePrefix("\uFEFF")), pendingImportMode)
                evalJs("window.onNativeImportResult(${res})")
            } catch (e: Exception) {
                evalJs("toast('导入失败：' + ${JSONObject.quote(e.message ?: "")})")
            }
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        webView = WebView(this).apply {
            setBackgroundColor(0xFF131314.toInt())
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = true
            settings.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            webViewClient = WebViewClient()
            webChromeClient = WebChromeClient()
            addJavascriptInterface(NativeBridge(), "AwaAndroid")
        }
        setContentView(webView)
        webView.loadUrl("file:///android_asset/index.html")
    }

    private fun evalJs(script: String) {
        mainHandler.post { webView.evaluateJavascript(script, null) }
    }

    private fun dp(v: Int): Int = TypedValue.applyDimension(
        TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics
    ).toInt()

    private fun defaultConfig(): JSONObject = JSONObject().apply {
        put(
            "mihoyo",
            JSONObject()
                .put("enabled", true)
                .put("games", JSONArray(listOf("genshin", "starrail", "zzz", "bh3", "nxx")))
                .put("bbs_signin_enabled", true)
                .put("bbs_forums", JSONArray(listOf("genshin", "starrail", "zzz", "bh3", "nxx", "dby")))
                .put("accounts", JSONArray())
        )
        put(
            "skland",
            JSONObject()
                .put("enabled", true)
                .put("games", JSONArray(listOf("arknights", "endfield")))
                .put("score_checkin_enabled", true)
                .put("accounts", JSONArray())
        )
        put("notify", JSONObject().put("serverchan_key", "").put("pushplus_token", "").put("bark_url", "").put("webhook_url", ""))
        put("ui", JSONObject().put("language", "zh-CN").put("nickname", "旅人").put("theme", "dark").put("auto_checkin_on_start", false))
    }

    private fun loadConfigJson(): JSONObject {
        val cfg = defaultConfig()
        if (configFile.exists()) {
            try {
                val raw = JSONObject(configFile.readText(Charsets.UTF_8))
                listOf("mihoyo", "skland", "notify", "ui").forEach { sec ->
                    val srcSec = raw.optJSONObject(sec)
                    val dstSec = cfg.getJSONObject(sec)
                    if (srcSec != null) {
                        val keys = srcSec.keys()
                        while (keys.hasNext()) {
                            val k = keys.next()
                            dstSec.put(k, srcSec.get(k))
                        }
                    }
                }
            } catch (_: Exception) {}
        }
        return cfg
    }

    private fun saveConfigJson(cfg: JSONObject) {
        configFile.writeText(cfg.toString(2), Charsets.UTF_8)
    }

    private fun extractMysUid(cookie: String): String {
        val map = cookie.split(";").mapNotNull {
            val idx = it.indexOf('=')
            if (idx > 0) it.substring(0, idx).trim() to it.substring(idx + 1).trim() else null
        }.toMap()
        return listOf("account_id_v2", "account_id", "ltuid_v2", "ltuid", "stuid")
            .firstNotNullOfOrNull { map[it]?.takeIf { v -> v.isNotEmpty() } } ?: ""
    }

    private fun mergeOrReplaceConfig(incoming: JSONObject, mode: String): JSONObject {
        if (mode == "merge") {
            val cfg = loadConfigJson()
            val curMys = cfg.getJSONObject("mihoyo").getJSONArray("accounts")
            val uidMap = mutableMapOf<String, JSONObject>()
            for (i in 0 until curMys.length()) {
                val a = curMys.getJSONObject(i)
                val uid = extractMysUid(a.optString("cookie"))
                if (uid.isNotEmpty()) uidMap[uid] = a
            }
            var addMys = 0; var addSk = 0
            val inMys = incoming.optJSONObject("mihoyo")?.optJSONArray("accounts") ?: JSONArray()
            for (i in 0 until inMys.length()) {
                val a = inMys.optJSONObject(i) ?: continue
                val ck = a.optString("cookie").trim()
                if (ck.isEmpty()) continue
                val uid = extractMysUid(ck)
                if (uid.isNotEmpty() && uidMap.containsKey(uid)) {
                    uidMap[uid]?.put("cookie", ck)
                } else {
                    curMys.put(JSONObject().put("name", a.optString("name", "米游社账号")).put("cookie", ck))
                    addMys++
                }
            }
            val curSk = cfg.getJSONObject("skland").getJSONArray("accounts")
            val tokSet = mutableSetOf<String>()
            for (i in 0 until curSk.length()) tokSet.add(curSk.getJSONObject(i).optString("token").trim())
            val inSk = incoming.optJSONObject("skland")?.optJSONArray("accounts") ?: JSONArray()
            for (i in 0 until inSk.length()) {
                val a = inSk.optJSONObject(i) ?: continue
                val tok = a.optString("token").trim()
                if (tok.isNotEmpty() && tokSet.add(tok)) {
                    curSk.put(JSONObject().put("name", a.optString("name", "森空岛账号")).put("token", tok))
                    addSk++
                }
            }
            saveConfigJson(cfg)
            return JSONObject().put("ok", true).put("config", cfg).put("message", "已导入：新增米游社 $addMys 个，森空岛 $addSk 个")
        } else {
            val cfg = defaultConfig()
            listOf("mihoyo", "skland", "notify", "ui").forEach { sec ->
                val srcSec = incoming.optJSONObject(sec)
                if (srcSec != null) {
                    val dstSec = cfg.getJSONObject(sec)
                    val keys = srcSec.keys()
                    while (keys.hasNext()) { val k = keys.next(); dstSec.put(k, srcSec.get(k)) }
                }
            }
            saveConfigJson(cfg)
            return JSONObject().put("ok", true).put("config", cfg).put("message", "配置已覆盖导入")
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun showInAppLoginDialog(platform: String, remark: String) {
        mainHandler.post {
            val isMys = platform == "mihoyo"
            // 直接跳转到纯净的官方通行证登录页，跳过米游社社区首页与「下载 App」弹窗
            val startUrl = if (isMys) "https://user.mihoyo.com/" else "https://user.hypergryph.com/"

            val dialog = Dialog(this, android.R.style.Theme_DeviceDefault_NoActionBar)
            dialog.window?.apply {
                setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
                statusBarColor = Color.parseColor("#1e1f20")
                navigationBarColor = Color.parseColor("#131314")
            }

            val root = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setBackgroundColor(Color.parseColor("#131314"))
                layoutParams = ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT
                )
            }

            val topBar = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setBackgroundColor(Color.parseColor("#1e1f20"))
                setPadding(dp(12), dp(8), dp(8), dp(8))
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                )
            }

            val titleTv = TextView(this).apply {
                text = if (isMys) "米哈游通行证直登" else "鹰角通行证直登"
                setTextColor(Color.WHITE)
                textSize = 15f
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            }

            var closed = false
            var navigatedHgToken = false

            val cm = CookieManager.getInstance()
            val cfgBefore = loadConfigJson()
            val savedMysUids = mutableSetOf<String>().apply {
                val arr = cfgBefore.optJSONObject("mihoyo")?.optJSONArray("accounts") ?: JSONArray()
                for (i in 0 until arr.length()) {
                    val u = extractMysUid(arr.getJSONObject(i).optString("cookie"))
                    if (u.isNotEmpty()) add(u)
                }
            }
            val savedSkTokens = mutableSetOf<String>().apply {
                val arr = cfgBefore.optJSONObject("skland")?.optJSONArray("accounts") ?: JSONArray()
                for (i in 0 until arr.length()) {
                    val t = arr.getJSONObject(i).optString("token").trim()
                    if (t.isNotEmpty()) add(t)
                }
            }

            val loginWv = WebView(this).apply {
                setBackgroundColor(Color.WHITE)
                isFocusable = true
                isFocusableInTouchMode = true
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    0,
                    1f
                )
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = true
                settings.databaseEnabled = true
                settings.useWideViewPort = true
                settings.loadWithOverviewMode = true
                settings.setSupportZoom(true)
                settings.builtInZoomControls = true
                settings.displayZoomControls = false
                settings.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
                // 强制使用 Windows 桌面端 Chrome UA + 桌面视口，彻底以 PC 桌面端界面加载
                settings.userAgentString =
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                webChromeClient = WebChromeClient()
                webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                        val u = request?.url?.toString() ?: return false
                        // 拦截所有唤起外部 App / 应用商店 / 下载 APK 的跳转，彻底屏蔽「下载米游社 App」干扰
                        if (!u.startsWith("http://") && !u.startsWith("https://")) return true
                        if (u.endsWith(".apk", true) || u.contains("download", true) && u.contains("mihoyo", true)) return true
                        return false
                    }
                    override fun onPageFinished(view: WebView?, url: String?) {
                        super.onPageFinished(view, url)
                        view?.evaluateJavascript(
                            "(function(){var m=document.querySelector('meta[name=viewport]');" +
                            "if(!m){m=document.createElement('meta');m.name='viewport';document.head&&document.head.appendChild(m);}" +
                            "m.content='width=1180, initial-scale=0.35, maximum-scale=3.0, user-scalable=yes';})();",
                            null
                        )
                    }
                }
            }

            cm.setAcceptCookie(true)
            cm.setAcceptThirdPartyCookies(loginWv, true)

            if ((isMys && savedMysUids.isNotEmpty()) || (!isMys && savedSkTokens.isNotEmpty())) {
                cm.removeAllCookies(null)
                cm.flush()
            }

            fun collectMysCookies(): Pair<String, Map<String, String>> {
                cm.flush()
                val merged = linkedMapOf<String, String>()
                listOf(
                    "https://user.mihoyo.com",
                    "https://www.miyoushe.com",
                    "https://bbs.mihoyo.com",
                    "https://api-takumi.mihoyo.com"
                ).forEach { u ->
                    (cm.getCookie(u) ?: "").split(";").forEach { part ->
                        val idx = part.indexOf('=')
                        if (idx > 0) {
                            val k = part.substring(0, idx).trim()
                            val v = part.substring(idx + 1).trim()
                            if (k.isNotEmpty() && v.isNotEmpty()) merged[k] = v
                        }
                    }
                }
                val ck = merged.entries.joinToString("; ") { "${it.key}=${it.value}" }
                return Pair(ck, merged)
            }

            fun trySaveMys(manual: Boolean): Boolean {
                val (ck, merged) = collectMysCookies()
                val hasToken = listOf("cookie_token_v2", "cookie_token", "ltoken_v2", "ltoken").any { merged.containsKey(it) }
                val uid = extractMysUid(ck)
                if (hasToken && uid.isNotEmpty()) {
                    if (!manual && savedMysUids.contains(uid)) return false
                    val accName = if (remark.isNotEmpty()) remark else "米游社_${uid.takeLast(4)}"
                    val res = mergeOrReplaceConfig(
                        JSONObject().put("mihoyo", JSONObject().put("accounts", JSONArray().put(
                            JSONObject().put("name", accName).put("cookie", ck)
                        ))),
                        "merge"
                    )
                    closed = true
                    evalJs("window.onNativeImportResult(${res})")
                    dialog.dismiss()
                    return true
                }
                if (manual) evalJs("toast('暂未检测到完整登录凭据，请先完成登录')")
                return false
            }

            fun trySaveSkland(manual: Boolean) {
                loginWv.evaluateJavascript("document.body ? document.body.innerText : ''") { raw ->
                    try {
                        val clean = JSONObject("{\"v\":$raw}").getString("v").trim()
                        val tok = JSONObject(clean).optJSONObject("data")?.optString("content", "") ?: ""
                        if (tok.isNotEmpty()) {
                            if (!manual && savedSkTokens.contains(tok)) return@evaluateJavascript
                            val res = mergeOrReplaceConfig(
                                JSONObject().put("skland", JSONObject().put("accounts", JSONArray().put(
                                    JSONObject().put("name", remark.ifEmpty { "森空岛主号" }).put("token", tok)
                                ))),
                                "merge"
                            )
                            closed = true
                            evalJs("window.onNativeImportResult(${res})")
                            dialog.dismiss()
                        } else if (manual) {
                            evalJs("toast('未获取到森空岛 Token，请先完成登录')")
                        }
                    } catch (_: Exception) {
                        if (manual) evalJs("toast('未获取到森空岛 Token，请先完成登录')")
                    }
                }
            }

            // 自动轮询：登录成功后自动提取并关闭窗口，无需手动点按钮
            val autoPoll = object : Runnable {
                override fun run() {
                    if (closed || !dialog.isShowing) return
                    if (isMys) {
                        if (trySaveMys(manual = false)) return
                    } else {
                        val cur = loginWv.url ?: ""
                        if (cur.contains("web-api.hypergryph.com/account/info/hg")) {
                            trySaveSkland(manual = false)
                        } else if (!navigatedHgToken && cur.contains("user.hypergryph.com") && !cur.contains("login", true)) {
                            if (listOf("userinfo", "personal", "account", "home").any { cur.contains(it, true) }) {
                                navigatedHgToken = true
                                loginWv.loadUrl("https://web-api.hypergryph.com/account/info/hg")
                            }
                        }
                    }
                    mainHandler.postDelayed(this, 1300)
                }
            }

            val clearBtn = Button(this).apply {
                text = "清登录态"
                textSize = 12f
                setTextColor(Color.parseColor("#e3e3e3"))
                setBackgroundColor(Color.parseColor("#2c2e33"))
                setPadding(dp(10), dp(4), dp(10), dp(4))
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    dp(36)
                ).apply { rightMargin = dp(6) }
                setOnClickListener {
                    navigatedHgToken = false
                    cm.removeAllCookies(null)
                    cm.flush()
                    loginWv.evaluateJavascript("try{localStorage.clear();sessionStorage.clear();}catch(e){}", null)
                    loginWv.loadUrl(startUrl)
                    evalJs("toast('已清除旧登录态')")
                }
            }

            val extractBtn = Button(this).apply {
                text = "提取凭据"
                textSize = 12f
                setTextColor(Color.WHITE)
                setBackgroundColor(Color.parseColor("#3b82f6"))
                setPadding(dp(12), dp(4), dp(12), dp(4))
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    dp(36)
                ).apply { rightMargin = dp(6) }
                setOnClickListener {
                    if (isMys) {
                        trySaveMys(manual = true)
                    } else {
                        loginWv.loadUrl("https://web-api.hypergryph.com/account/info/hg")
                        mainHandler.postDelayed({ trySaveSkland(manual = true) }, 1300)
                    }
                }
            }

            val closeBtn = Button(this).apply {
                text = "✕"
                textSize = 14f
                setTextColor(Color.parseColor("#e3e3e3"))
                setBackgroundColor(Color.TRANSPARENT)
                layoutParams = LinearLayout.LayoutParams(dp(40), dp(36))
                setOnClickListener { dialog.dismiss() }
            }

            topBar.addView(titleTv)
            topBar.addView(clearBtn)
            topBar.addView(extractBtn)
            topBar.addView(closeBtn)

            root.addView(topBar)
            root.addView(loginWv)

            dialog.setContentView(root)
            dialog.setOnDismissListener {
                closed = true
                mainHandler.removeCallbacks(autoPoll)
                loginWv.destroy()
            }
            dialog.show()
            loginWv.loadUrl(startUrl)
            mainHandler.postDelayed(autoPoll, 2000)
        }
    }

    inner class NativeBridge {
        @JavascriptInterface
        fun getInitPayload(): String = JSONObject()
            .put("config", loadConfigJson())
            .put("app_version", "1.3.10-android")
            .put("runtime_info", "Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT}) · Native Kotlin")
            .put("config_path", configFile.absolutePath)
            .toString()

        @JavascriptInterface
        fun saveConfig(jsonStr: String): String {
            return try {
                saveConfigJson(JSONObject(jsonStr))
                """{"ok":true}"""
            } catch (e: Exception) {
                JSONObject().put("ok", false).put("message", e.message).toString()
            }
        }

        @JavascriptInterface
        fun startCheckin(target: String): String {
            if (isRunning) return """{"ok":false,"message":"已有签到任务正在执行"}"""
            isRunning = true
            lastStep = "正在初始化签到任务..."
            lastSummary = ""
            lastResults = JSONArray()
            synchronized(logs) { logs.clear() }
            val cfg = loadConfigJson()
            ioExecutor.execute {
                try {
                    val (title, res) = CheckinEngine.runAll(
                        target,
                        cfg,
                        onStep = { lastStep = it },
                        onLog = { synchronized(logs) { logs.add(it) } },
                        captchaSolver = ::requestCaptcha
                    )
                    lastSummary = title
                    lastResults = res
                } finally {
                    isRunning = false
                    lastStep = "签到完成"
                }
            }
            return """{"ok":true}"""
        }

        @JavascriptInterface
        fun getStatus(): String {
            val logArr = JSONArray()
            synchronized(logs) { logs.forEach { logArr.put(it) } }
            return JSONObject()
                .put("running", isRunning)
                .put("step", lastStep)
                .put("summary", lastSummary)
                .put("results", lastResults)
                .put("logs", logArr)
                .put("captcha", JSONObject.NULL)
                .toString()
        }

        @JavascriptInterface
        fun exportConfig() {
            val stamp = SimpleDateFormat("yyyyMMdd", Locale.getDefault()).format(Date())
            mainHandler.post { exportLauncher.launch("AwaSign_config_$stamp.json") }
        }

        @JavascriptInterface
        fun importConfig(mode: String) {
            pendingImportMode = mode
            mainHandler.post { importLauncher.launch(arrayOf("application/json", "*/*")) }
        }

        @JavascriptInterface
        fun openLogin(platform: String, remark: String) {
            showInAppLoginDialog(platform, remark)
        }

        @JavascriptInterface
        fun submitCaptcha(id: String, challenge: String, validate: String, seccode: String, cancelled: Boolean) {
            synchronized(captchaLock) {
                val pending = captchaPending
                if (pending != null && (id.isEmpty() || pending.optString("id") == id)) {
                    captchaResult = if (cancelled || validate.isEmpty()) {
                        null
                    } else {
                        JSONObject()
                            .put("geetest_challenge", challenge)
                            .put("geetest_validate", validate)
                            .put("geetest_seccode", seccode)
                    }
                    captchaLatch?.countDown()
                }
            }
        }

        @JavascriptInterface
        fun createMysQr() {
            Thread {
                val res = QrLoginManager.createMysQr()
                evalJs("window.onMysQrCreated(${res})")
            }.start()
        }

        @JavascriptInterface
        fun pollMysQr(sid: String, remark: String) {
            Thread {
                val res = QrLoginManager.pollMysQr(sid)
                if (res.optString("status") == "confirmed") {
                    val aid = res.optString("aid", "")
                    val cookie = res.optString("cookie", "")
                    val cfg = loadConfigJson()
                    val accs = cfg.getJSONObject("mihoyo").getJSONArray("accounts")
                    var updated = false
                    for (i in 0 until accs.length()) {
                        val existing = accs.getJSONObject(i)
                        val exUid = extractMysUid(existing.optString("cookie"))
                        if (aid.isNotEmpty() && exUid == aid) {
                            val exCk = existing.optString("cookie")
                            val finalCk = if (!cookie.contains("cookie_token_v2=") && exCk.contains("cookie_token_v2=")) {
                                exCk.trimEnd(';', ' ') + "; " + cookie
                            } else cookie
                            existing.put("cookie", finalCk)
                            if (remark.isNotBlank()) existing.put("name", remark.trim())
                            updated = true
                            break
                        }
                    }
                    if (!updated) {
                        val accName = remark.trim().ifEmpty { "米游社_${aid.takeLast(4)}" }
                        accs.put(JSONObject().put("name", accName).put("cookie", cookie))
                    }
                    saveConfigJson(cfg)
                    res.put("config", cfg)
                }
                evalJs("window.onMysQrPolled(${res})")
            }.start()
        }
    }
}
