package com.awasign.mobile

import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import kotlin.random.Random

object CheckinEngine {
    private const val MYS_APP_VERSION = "2.71.1"
    private const val MYS_PASSPORT_APP_VERSION = "2.119.0"
    private const val MYS_SALT_WEB = "jEpJb9rRARU2rXDA9qYbZ3selxkuct9a"
    private const val MYS_SALT_6X = "t0qEgfub6cvueAPgR5m9aQWWVciEer7v"
    private const val MYS_SALT_PROD = "JwYDpKvLj6MrMqqYU6jTKF17KNO2PXoS"
    private const val MYS_EXCHANGE_URL = "https://passport-api.mihoyo.com/account/ma-cn-session/app/exchange"
    private const val MYS_BINDING_URL = "https://api-takumi.mihoyo.com/binding/api/getUserGameRolesByCookie"
    private const val MYS_BBS_SIGN_URL = "https://bbs-api.miyoushe.com/apihub/app/api/signIn"
    private const val MYS_BBS_CREATE_VERIFY_URL = "https://bbs-api.miyoushe.com/misc/api/createVerification"
    private const val MYS_BBS_VERIFY_URL = "https://bbs-api.miyoushe.com/misc/api/verifyVerification"
    private const val MYS_DEVICE_FP_URL = "https://public-data-api.mihoyo.com/device-fp/api/getFp"
    private const val MYS_MULTI_TOKEN_URL = "https://api-takumi.mihoyo.com/auth/api/getMultiTokenByLoginTicket"

    private const val SKLAND_APP_CODE = "4ca99fa6b56cc2ba"
    private const val SKLAND_OAUTH_GRANT_URL = "https://as.hypergryph.com/user/oauth2/v2/grant"
    private const val SKLAND_CRED_URL = "https://zonai.skland.com/web/v1/user/auth/generate_cred_by_code"
    private const val SKLAND_BINDING_URL = "https://zonai.skland.com/api/v1/game/player/binding"
    private const val SKLAND_ARKNIGHTS_SIGN_URL = "https://zonai.skland.com/api/v1/game/attendance"
    private const val SKLAND_ENDFIELD_SIGN_URL = "https://zonai.skland.com/api/v1/game/endfield/attendance"
    private const val SKLAND_SCORE_CHECKIN_URL = "https://zonai.skland.com/api/v1/score/checkin"
    private const val SKLAND_UA = "Skland/1.21.0 (com.hypergryph.skland; build:102100065; Android 33; ) Okhttp/4.11.0"

    data class GameDef(val key: String, val name: String, val gameBiz: String, val signGame: String, val actId: String)
    data class ForumDef(val key: String, val name: String, val gid: Int)
    data class SklandScoreDef(val key: String, val gameId: String, val name: String)

    private val MYS_FORUMS = listOf(
        ForumDef("genshin", "原神", 2),
        ForumDef("starrail", "崩坏：星穹铁道", 6),
        ForumDef("zzz", "绝区零", 8),
        ForumDef("bh3", "崩坏3", 1),
        ForumDef("nxx", "未定事件簿", 4),
        ForumDef("bh2", "崩坏学园2", 3),
        ForumDef("dby", "大别野", 5)
    )

    private val SKLAND_SCORE_GAMES = listOf(
        SklandScoreDef("arknights", "1", "明日方舟"),
        SklandScoreDef("endfield", "3", "明日方舟：终末地")
    )

    private val MYS_GAMES = listOf(
        GameDef("genshin", "原神", "hk4e_cn", "hk4e", "e202311201442471"),
        GameDef("starrail", "崩坏：星穹铁道", "hkrpg_cn", "hkrpg", "e202304121516551"),
        GameDef("zzz", "绝区零", "nap_cn", "zzz", "e202406242138391"),
        GameDef("bh3", "崩坏3", "bh3_cn", "bh3", "e202306201626331"),
        GameDef("nxx", "未定事件簿", "nxx_cn", "nxx", "e202202251749321"),
        GameDef("bh2", "崩坏学园2", "bh2_cn", "bh2", "e202203291431091")
    )

    private fun md5Hex(input: String): String {
        val md = MessageDigest.getInstance("MD5")
        return md.digest(input.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
    }

    private fun hmacSha256Hex(key: String, msg: String): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(key.toByteArray(Charsets.UTF_8), "HmacSHA256"))
        return mac.doFinal(msg.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
    }

    private fun makeMysDs(): String {
        val t = (System.currentTimeMillis() / 1000L).toString()
        val chars = "abcdefghijklmnopqrstuvwxyz0123456789"
        val r = (1..6).map { chars[Random.nextInt(chars.length)] }.joinToString("")
        val c = md5Hex("salt=$MYS_SALT_WEB&t=$t&r=$r")
        return "$t,$r,$c"
    }

    private fun makeMysDs2(bodyStr: String = "", queryStr: String = "", salt: String = MYS_SALT_6X): String {
        val t = (System.currentTimeMillis() / 1000L).toString()
        val r = Random.nextInt(100001, 200001).toString()
        val c = md5Hex("salt=$salt&t=$t&r=$r&b=$bodyStr&q=$queryStr")
        return "$t,$r,$c"
    }

    private fun extractExchangedToken(resp: JSONObject, fallbackKey: String): String {
        if (resp.optInt("retcode", -1) != 0) return ""
        val data = resp.optJSONObject("data") ?: return ""
        val tokObj = data.optJSONObject("token")
        if (tokObj != null) {
            val v = tokObj.optString("token", "").trim()
            if (v.isNotEmpty()) return v
        }
        val tokStr = data.optString("token", "").trim()
        if (tokStr.isNotEmpty() && !tokStr.startsWith("{")) return tokStr
        val tokens = data.optJSONArray("tokens")
        if (tokens != null) {
            for (i in 0 until tokens.length()) {
                val v = tokens.optJSONObject(i)?.optString("token", "")?.trim() ?: ""
                if (v.isNotEmpty()) return v
            }
        }
        return data.optString(fallbackKey, "").trim()
    }

    fun exchangeStokenForWebTokens(aid: String, mid: String, stoken: String, deviceId: String? = null): Pair<String, String> {
        val dev = deviceId?.takeIf { it.isNotEmpty() }
            ?: UUID.nameUUIDFromBytes("$aid:$stoken".toByteArray(Charsets.UTF_8)).toString()

        fun callExchange(dstType: Int, fbKey: String): String {
            return try {
                val bodyObj = JSONObject()
                    .put("dst_token_type", dstType)
                    .put("src_token", JSONObject().put("token", stoken).put("token_type", 1))
                if (mid.isNotEmpty()) bodyObj.put("mid", mid)
                val bodyStr = bodyObj.toString()
                val headers = mapOf(
                    "DS" to makeMysDs2(bodyStr, "", MYS_SALT_PROD),
                    "x-rpc-app_id" to "bll8iq97cem8",
                    "x-rpc-app_version" to MYS_PASSPORT_APP_VERSION,
                    "x-rpc-client_type" to "2",
                    "x-rpc-device_id" to dev,
                    "x-rpc-sys_version" to "13",
                    "x-rpc-device_name" to "Xiaomi Mi 13",
                    "x-rpc-device_model" to "Mi 13",
                    "User-Agent" to "okhttp/4.9.3",
                    "Content-Type" to "application/json; charset=utf-8"
                )
                val resp = httpJson("POST", MYS_EXCHANGE_URL, headers, bodyStr)
                extractExchangedToken(resp, fbKey)
            } catch (_: Exception) {
                ""
            }
        }

        var cookieToken = callExchange(4, "cookie_token")
        val ltoken = callExchange(2, "ltoken")

        if (cookieToken.isEmpty() && aid.isNotEmpty() && stoken.isNotEmpty()) {
            try {
                val stCk = if (mid.isNotEmpty()) "stuid=$aid; stoken=$stoken; mid=$mid" else "stuid=$aid; stoken=$stoken"
                val fb = httpJson(
                    "GET",
                    "https://api-takumi.mihoyo.com/auth/api/getCookieAccountInfoBySToken",
                    mapOf("Cookie" to stCk, "x-rpc-app_id" to "bll8iq97cem8", "User-Agent" to "okhttp/4.9.3")
                )
                if (fb.optInt("retcode", -1) == 0) {
                    cookieToken = fb.optJSONObject("data")?.optString("cookie_token", "")?.trim() ?: ""
                }
            } catch (_: Exception) {}
        }
        return Pair(cookieToken, ltoken)
    }

    private fun refreshCookieWithStoken(cookie: String): String? {
        val jar = parseCookieMap(cookie).toMutableMap()
        val uid = listOf("stuid", "account_id_v2", "account_id", "ltuid_v2", "ltuid")
            .firstNotNullOfOrNull { jar[it]?.takeIf { v -> v.isNotEmpty() } } ?: ""
        val stoken = jar["stoken"]?.takeIf { it.isNotEmpty() }
            ?: jar["stoken_v2"]?.takeIf { it.isNotEmpty() } ?: ""
        val mid = listOf("mid", "account_mid_v2", "ltmid_v2")
            .firstNotNullOfOrNull { jar[it]?.takeIf { v -> v.isNotEmpty() } } ?: ""
        if (uid.isEmpty() || stoken.isEmpty()) return null
        val (ct, lt) = exchangeStokenForWebTokens(uid, mid, stoken)
        if (ct.isEmpty()) return null
        jar.remove("cookie_token")
        jar["account_id_v2"] = uid
        jar["ltuid_v2"] = uid
        jar["cookie_token_v2"] = ct
        if (mid.isNotEmpty()) { jar["account_mid_v2"] = mid; jar["ltmid_v2"] = mid }
        if (lt.isNotEmpty()) jar["ltoken_v2"] = lt
        return jar.entries.filter { it.value.isNotEmpty() }.joinToString("; ") { "${it.key}=${it.value}" }
    }

    private fun jsonArrayToStringSet(arr: JSONArray?, fallback: List<String>): Set<String> {
        if (arr == null) return fallback.toSet()
        val set = mutableSetOf<String>()
        for (i in 0 until arr.length()) {
            val v = arr.optString(i).trim()
            if (v.isNotEmpty()) set.add(v)
        }
        return set
    }

    private fun httpJson(method: String, urlStr: String, headers: Map<String, String>, body: String? = null): JSONObject {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 15000
            readTimeout = 20000
            doInput = true
            headers.forEach { (k, v) -> setRequestProperty(k, v) }
            if (body != null) {
                doOutput = true
                if (!headers.keys.any { it.equals("Content-Type", true) }) {
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
                outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            }
        }
        val stream = if (conn.responseCode in 200..299) conn.inputStream else (conn.errorStream ?: conn.inputStream)
        val txt = BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
        conn.disconnect()
        return try { JSONObject(txt) } catch (_: Exception) { JSONObject().put("raw", txt) }
    }

    private fun nowTime(): String = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date())

    private fun fetchMysDeviceFp(deviceId: String): String {
        return try {
            val hexChars = "0123456789abcdef"
            val seedId = (1..16).map { hexChars[Random.nextInt(hexChars.length)] }.joinToString("")
            val seedTime = System.currentTimeMillis().toString()
            val ext = JSONObject()
                .put("proxyStatus", 0)
                .put("isRoot", 0)
                .put("romCapacity", "512")
                .put("deviceName", "Mi 13")
                .put("productName", "fuxi")
                .put("romRemain", "256")
                .put("hostname", "dg02-pool03-kvm87")
                .put("screenSize", "1080x2400")
                .put("isTablet", 0)
                .put("aaid", "")
                .put("model", "2211133C")
                .put("brand", "Xiaomi")
                .put("hardware", "qcom")
                .put("deviceType", "fuxi")
                .put("devId", "REL")
                .put("serialNumber", "unknown")
                .put("sdCapacity", "125943")
                .put("buildTime", "1699000000000")
                .put("buildUser", "builder")
                .put("simState", "5")
                .put("ramRemain", "6144")
                .put("appUpdateTimeDiff", 1700000000000L)
                .put("deviceInfo", "Xiaomi/fuxi/fuxi:13/TKQ1.220829.002/V14.0.28.0.TMCCNXM:user/release-keys")
                .put("vaid", "")
                .put("buildType", "user")
                .put("sdkVersion", "33")
                .put("ui_mode", "UI_MODE_TYPE_NORMAL")
                .put("isMockLocation", 0)
                .put("cpuType", "arm64-v8a")
                .put("isAirMode", 0)
                .put("ringMode", 2)
                .put("chargeStatus", 1)
                .put("manufacturer", "Xiaomi")
                .put("emulatorStatus", 0)
                .put("appMemory", "512")
                .put("osVersion", "13")
                .put("vendor", "unknown")
                .put("accelerometer", "0.0x9.8x0.0")
                .put("sdRemain", "60000")
                .put("buildTags", "release-keys")
                .put("packageName", "com.mihoyo.hyperion")
                .put("networkType", "WiFi")
                .put("oaid", "")
                .put("debugStatus", 1)
                .put("ramCapacity", "12288")
                .put("magnetometer", "20.0x-15.0x40.0")
                .put("display", "TKQ1.220829.002")
                .put("appInstallTimeDiff", 1695000000000L)
                .put("packageVersion", "2.20.2")
                .put("gyroscope", "0.0x0.0x0.0")
                .put("batteryStatus", 85)
                .put("hasKeyboard", 0)
                .put("board", "kalama")
            val body = JSONObject()
                .put("seed_id", seedId)
                .put("device_id", deviceId.uppercase(Locale.US))
                .put("platform", "2")
                .put("seed_time", seedTime)
                .put("ext_fields", ext.toString())
                .put("app_name", "bbs_cn")
                .put("device_fp", "38d7f4c7")
                .toString()
            val resp = httpJson("POST", MYS_DEVICE_FP_URL, mapOf("User-Agent" to "okhttp/4.9.3"), body)
            if (resp.optInt("retcode", -1) == 0) {
                val fp = resp.optJSONObject("data")?.optString("device_fp", "")?.trim() ?: ""
                if (fp.isNotEmpty()) return fp
            }
            "38d7f4c700000"
        } catch (_: Exception) {
            "38d7f4c700000"
        }
    }

    fun runAll(
        target: String,
        cfg: JSONObject,
        onStep: (String) -> Unit,
        onLog: (String) -> Unit,
        captchaSolver: ((gt: String, challenge: String, account: String) -> JSONObject?)? = null
    ): Pair<String, JSONArray> {
        val results = JSONArray()
        onLog("[${nowTime()}] 开始执行签到任务（模式：$target）")

        if ((target == "all" || target == "mys") && cfg.optJSONObject("mihoyo")?.optBoolean("enabled", true) == true) {
            val mysCfg = cfg.optJSONObject("mihoyo")
            val accs = mysCfg?.optJSONArray("accounts") ?: JSONArray()
            val enabledGames = jsonArrayToStringSet(mysCfg?.optJSONArray("games"), MYS_GAMES.map { it.key })
            val bbsEnabled = mysCfg?.optBoolean("bbs_signin_enabled", true) ?: true
            val bbsForums = jsonArrayToStringSet(
                mysCfg?.optJSONArray("bbs_forums"),
                listOf("genshin", "starrail", "zzz", "bh3", "nxx", "dby")
            )
            if (accs.length() == 0) onLog("[${nowTime()}] [米游社] 尚未配置账号，跳过")
            for (i in 0 until accs.length()) {
                val acc = accs.optJSONObject(i) ?: continue
                val name = acc.optString("name", "米游社账号")
                val cookie = acc.optString("cookie", "").trim()
                if (cookie.isEmpty()) continue
                onStep("正在签到米游社：$name...")
                onLog("[${nowTime()}] [米游社] 开始签到：$name")
                runMiyousheAccount(name, cookie, enabledGames, bbsEnabled, bbsForums, results, onLog, captchaSolver)
            }
        }

        if ((target == "all" || target == "skland") && cfg.optJSONObject("skland")?.optBoolean("enabled", true) == true) {
            val skCfg = cfg.optJSONObject("skland")
            val accs = skCfg?.optJSONArray("accounts") ?: JSONArray()
            val enabledGames = jsonArrayToStringSet(skCfg?.optJSONArray("games"), listOf("arknights", "endfield"))
            val scoreEnabled = skCfg?.optBoolean("score_checkin_enabled", true) ?: true
            if (accs.length() == 0) onLog("[${nowTime()}] [森空岛] 尚未配置账号，跳过")
            for (i in 0 until accs.length()) {
                val acc = accs.optJSONObject(i) ?: continue
                val name = acc.optString("name", "森空岛账号")
                val token = extractSklandToken(acc.optString("token", ""))
                if (token.isEmpty()) continue
                onStep("正在签到森空岛：$name...")
                onLog("[${nowTime()}] [森空岛] 开始签到：$name")
                runSklandAccount(name, token, enabledGames, scoreEnabled, results, onLog)
            }
        }

        var okCnt = 0; var alreadyCnt = 0; var skipCnt = 0; var failCnt = 0
        val summaryLines = mutableListOf<String>()
        for (i in 0 until results.length()) {
            val r = results.getJSONObject(i)
            when (r.optString("status")) {
                "ok" -> okCnt++
                "already" -> alreadyCnt++
                "skipped" -> skipCnt++
                else -> failCnt++
            }
            summaryLines.add("${r.optString("game")} (${r.optString("account")}): ${r.optString("detail")}")
        }
        val title = if (results.length() == 0) {
            "未检测到有效账号，请先在「账号」页添加"
        } else {
            val skipPart = if (skipCnt > 0) " · 跳过 $skipCnt" else ""
            "签到完成：成功 $okCnt · 已签 $alreadyCnt · 失败 $failCnt$skipPart"
        }
        if (results.length() > 0) {
            sendNotifications(cfg.optJSONObject("notify"), title, summaryLines.joinToString("\n"), onLog)
        }
        return Pair(title, results)
    }

    private fun parseCookieMap(cookie: String): Map<String, String> {
        val map = mutableMapOf<String, String>()
        cookie.split(";").forEach { part ->
            val idx = part.indexOf('=')
            if (idx > 0) {
                val k = part.substring(0, idx).trim()
                val v = part.substring(idx + 1).trim()
                if (k.isNotEmpty()) map[k] = v
            }
        }
        return map
    }

    private fun resolveStokenCookie(cookie: String): String? {
        val jar = parseCookieMap(cookie)
        val uid = listOf("stuid", "ltuid_v2", "ltuid", "account_id_v2", "account_id", "login_uid")
            .firstNotNullOfOrNull { jar[it]?.takeIf { v -> v.isNotEmpty() } } ?: ""
        var stoken = jar["stoken"]?.takeIf { it.isNotEmpty() }
            ?: jar["stoken_v2"]?.takeIf { it.isNotEmpty() } ?: ""
        val mid = listOf("mid", "ltmid_v2", "account_mid_v2")
            .firstNotNullOfOrNull { jar[it]?.takeIf { v -> v.isNotEmpty() } } ?: ""

        if (stoken.isEmpty() && !jar["login_ticket"].isNullOrEmpty() && uid.isNotEmpty()) {
            try {
                val ticket = URLEncoder.encode(jar["login_ticket"], "UTF-8")
                val url = "$MYS_MULTI_TOKEN_URL?login_ticket=$ticket&token_types=3&uid=$uid"
                val resp = httpJson("GET", url, mapOf("User-Agent" to "okhttp/4.9.3"))
                if (resp.optInt("retcode", -1) == 0) {
                    val list = resp.optJSONObject("data")?.optJSONArray("list")
                    if (list != null) {
                        for (i in 0 until list.length()) {
                            val item = list.optJSONObject(i) ?: continue
                            if (item.optString("name") == "stoken") {
                                val t = item.optString("token", "").trim()
                                if (t.isNotEmpty()) { stoken = t; break }
                            }
                        }
                    }
                }
            } catch (_: Exception) {}
        }
        if (stoken.isEmpty() || uid.isEmpty()) return null
        return if (mid.isNotEmpty()) "stuid=$uid; stoken=$stoken; mid=$mid" else "stuid=$uid; stoken=$stoken"
    }

    private fun makeBbsHeaders(
        stokenCookie: String,
        deviceId: String,
        deviceFp: String,
        bodyStr: String = "",
        queryStr: String = "",
        challenge: String = ""
    ): Map<String, String> {
        val map = mutableMapOf(
            "DS" to makeMysDs2(bodyStr, queryStr),
            "x-rpc-client_type" to "2",
            "x-rpc-app_version" to MYS_APP_VERSION,
            "x-rpc-sys_version" to "13",
            "x-rpc-channel" to "miyousheluodi",
            "x-rpc-device_id" to deviceId,
            "x-rpc-device_fp" to deviceFp,
            "x-rpc-device_name" to "Xiaomi Mi 13",
            "x-rpc-device_model" to "Mi 13",
            "Referer" to "https://app.mihoyo.com",
            "User-Agent" to "okhttp/4.9.3",
            "Cookie" to stokenCookie
        )
        if (challenge.isNotEmpty()) map["x-rpc-challenge"] = challenge
        return map
    }

    private fun solveBbs1034(
        name: String,
        stokenCookie: String,
        deviceId: String,
        deviceFp: String,
        captchaSolver: ((String, String, String) -> JSONObject?)?,
        onLog: (String) -> Unit
    ): String? {
        if (captchaSolver == null) return null
        return try {
            val qStr = "is_high=true"
            val createResp = httpJson(
                "GET",
                "$MYS_BBS_CREATE_VERIFY_URL?$qStr",
                makeBbsHeaders(stokenCookie, deviceId, deviceFp, "", qStr)
            )
            if (createResp.optInt("retcode", -1) != 0) {
                onLog("[${nowTime()}] [米游社] 获取极验验证码失败: ${createResp.optString("message")}")
                return null
            }
            val data = createResp.optJSONObject("data") ?: return null
            val gt = data.optString("gt", "").trim()
            val challenge = data.optString("challenge", "").trim()
            if (gt.isEmpty() || challenge.isEmpty()) return null

            onLog("[${nowTime()}] [米游社] 触发 1034 风控，等待完成弹窗极验验证...")
            val solved = captchaSolver(gt, challenge, name) ?: return null
            val validate = solved.optString("geetest_validate", "").trim()
            if (validate.isEmpty()) return null
            val ch = solved.optString("geetest_challenge", challenge).ifEmpty { challenge }
            val sec = solved.optString("geetest_seccode", "$validate|jordan").ifEmpty { "$validate|jordan" }

            val vBody = JSONObject()
                .put("geetest_challenge", ch)
                .put("geetest_seccode", sec)
                .put("geetest_validate", validate)
                .toString()
            val vResp = httpJson(
                "POST",
                MYS_BBS_VERIFY_URL,
                makeBbsHeaders(stokenCookie, deviceId, deviceFp, vBody, ""),
                vBody
            )
            if (vResp.optInt("retcode", -1) == 0) {
                vResp.optJSONObject("data")?.optString("challenge", "")?.trim()?.ifEmpty { ch } ?: ch
            } else {
                onLog("[${nowTime()}] [米游社] 极验校验未通过: ${vResp.optString("message")}")
                null
            }
        } catch (e: Exception) {
            onLog("[${nowTime()}] [米游社] 1034 验证码流程异常: ${e.message}")
            null
        }
    }

    private fun runMiyousheBbsSign(
        name: String,
        cookie: String,
        bbsForums: Set<String>,
        out: JSONArray,
        onLog: (String) -> Unit,
        captchaSolver: ((String, String, String) -> JSONObject?)? = null
    ) {
        if (bbsForums.isEmpty()) return
        val stokenCookie = resolveStokenCookie(cookie)
        if (stokenCookie == null) {
            addResult(
                out,
                "米游社",
                "版区打卡",
                name,
                "skipped",
                "Cookie 缺少 stoken（版区打卡需要含 stoken 的凭据，游戏签到不受影响）",
                onLog
            )
            return
        }
        val deviceId = UUID.nameUUIDFromBytes(cookie.toByteArray(Charsets.UTF_8)).toString()
        val deviceFp = fetchMysDeviceFp(deviceId)
        for (forum in MYS_FORUMS) {
            if (forum.key !in bbsForums) continue
            try {
                Thread.sleep(Random.nextLong(1800, 3200))
                val bodyStr = JSONObject().put("gids", forum.gid).toString()
                var resp = httpJson(
                    "POST",
                    MYS_BBS_SIGN_URL,
                    makeBbsHeaders(stokenCookie, deviceId, deviceFp, bodyStr),
                    bodyStr
                )
                var rc = resp.optInt("retcode", -1)
                if (rc == 1034 && captchaSolver != null) {
                    val verifiedCh = solveBbs1034(name, stokenCookie, deviceId, deviceFp, captchaSolver, onLog)
                    if (verifiedCh != null) {
                        Thread.sleep(Random.nextLong(600, 1200))
                        resp = httpJson(
                            "POST",
                            MYS_BBS_SIGN_URL,
                            makeBbsHeaders(stokenCookie, deviceId, deviceFp, bodyStr, "", verifiedCh),
                            bodyStr
                        )
                        rc = resp.optInt("retcode", -1)
                    }
                }
                val msg = resp.optString("message", "")
                val pts = resp.optJSONObject("data")?.optInt("points", 0) ?: 0
                when {
                    rc == 0 -> {
                        val detail = if (pts > 0) "版区打卡成功（+$pts 米游币）" else "版区打卡成功"
                        addResult(out, "米游社", "${forum.name}·版区打卡", name, "ok", detail, onLog)
                    }
                    rc == 1008 || msg.contains("重复") || msg.contains("已签") || msg.contains("已打") ->
                        addResult(out, "米游社", "${forum.name}·版区打卡", name, "already", msg.ifEmpty { "今日已完成版区打卡" }, onLog)
                    rc == 1034 -> {
                        addResult(
                            out,
                            "米游社",
                            "${forum.name}·版区打卡",
                            name,
                            "failed",
                            "触发验证码风控(1034)已熔断后续版区；请关闭 VPN/代理或完成验证后重试",
                            onLog
                        )
                        break
                    }
                    rc == -100 -> {
                        addResult(out, "米游社", "${forum.name}·版区打卡", name, "failed", "stoken 已失效，请重新获取含 stoken 的凭据", onLog)
                        break
                    }
                    else ->
                        addResult(out, "米游社", "${forum.name}·版区打卡", name, "failed", "错误($rc): $msg", onLog)
                }
            } catch (e: Exception) {
                addResult(out, "米游社", "${forum.name}·版区打卡", name, "failed", "异常: ${e.message}", onLog)
            }
        }
    }

    private fun runMiyousheAccount(
        name: String,
        cookie: String,
        enabledGames: Set<String>,
        bbsEnabled: Boolean,
        bbsForums: Set<String>,
        out: JSONArray,
        onLog: (String) -> Unit,
        captchaSolver: ((String, String, String) -> JSONObject?)? = null
    ) {
        var activeCookie = cookie
        val initJar = parseCookieMap(activeCookie)
        var refreshed = false
        if (initJar["cookie_token_v2"].isNullOrEmpty() && initJar["cookie_token"].isNullOrEmpty()
            && (!initJar["stoken"].isNullOrEmpty() || !initJar["stoken_v2"].isNullOrEmpty())
        ) {
            refreshCookieWithStoken(activeCookie)?.let {
                activeCookie = it
                refreshed = true
                onLog("[${nowTime()}] [米游社] 已通过 stoken 自动刷新 cookie_token_v2")
            }
        }
        fun makeBaseHeaders(ck: String) = mapOf(
            "Cookie" to ck,
            "User-Agent" to "Mozilla/5.0 (Linux; Android 13; Mobile) miHoYoBBS/$MYS_APP_VERSION",
            "Referer" to "https://act.mihoyo.com/",
            "Origin" to "https://act.mihoyo.com",
            "x-rpc-app_version" to MYS_APP_VERSION,
            "x-rpc-client_type" to "5"
        )
        var baseHeaders = makeBaseHeaders(activeCookie)
        try {
            var bindResp = httpJson("GET", MYS_BINDING_URL, baseHeaders)
            if (bindResp.optInt("retcode", -1) == -100 && !refreshed) {
                refreshCookieWithStoken(activeCookie)?.let {
                    activeCookie = it
                    baseHeaders = makeBaseHeaders(activeCookie)
                    refreshed = true
                    onLog("[${nowTime()}] [米游社] 已通过 stoken 自动刷新 cookie_token_v2")
                    bindResp = httpJson("GET", MYS_BINDING_URL, baseHeaders)
                }
            }
            if (bindResp.optInt("retcode", -1) != 0) {
                val msg = bindResp.optString("message", "Cookie 可能已失效")
                addResult(out, "米游社", "角色绑定", name, "failed", msg, onLog)
            } else {
                val list = bindResp.optJSONObject("data")?.optJSONArray("list") ?: JSONArray()
                if (list.length() == 0) {
                    addResult(out, "米游社", "全部游戏", name, "failed", "未找到绑定的国服游戏角色", onLog)
                } else {
                    for (i in 0 until list.length()) {
                        val role = list.optJSONObject(i) ?: continue
                        val biz = role.optString("game_biz")
                        val g = MYS_GAMES.firstOrNull { it.gameBiz == biz } ?: continue
                        if (g.key !in enabledGames) continue
                        val uid = role.optString("game_uid")
                        val region = role.optString("region")
                        val nick = role.optString("nickname", uid)
                        val signHeaders = baseHeaders + mapOf(
                            "DS" to makeMysDs(),
                            "x-rpc-signgame" to g.signGame
                        )
                        val signUrl = "https://api-takumi.mihoyo.com/event/luna/${g.signGame}/sign"
                        val payload = JSONObject()
                            .put("act_id", g.actId)
                            .put("region", region)
                            .put("uid", uid)
                            .put("lang", "zh-cn")
                            .toString()
                        var resp = httpJson("POST", signUrl, signHeaders, payload)
                        var code = resp.optInt("retcode", -1)
                        if (code == -100 && !refreshed) {
                            refreshCookieWithStoken(activeCookie)?.let {
                                activeCookie = it
                                baseHeaders = makeBaseHeaders(activeCookie)
                                refreshed = true
                                onLog("[${nowTime()}] [米游社] 检测到 cookie_token_v2 过期，已用 stoken 自动刷新并重试")
                                val retryHeaders = baseHeaders + mapOf(
                                    "DS" to makeMysDs(),
                                    "x-rpc-signgame" to g.signGame
                                )
                                resp = httpJson("POST", signUrl, retryHeaders, payload)
                                code = resp.optInt("retcode", -1)
                            }
                        }
                        val msg = resp.optString("message", "")
                        when {
                            code == 0 -> addResult(out, "米游社", g.name, "$name($nick)", "ok", "签到成功", onLog)
                            code == -5003 -> addResult(out, "米游社", g.name, "$name($nick)", "already", "今日已签到", onLog)
                            else -> addResult(out, "米游社", g.name, "$name($nick)", "failed", "错误($code): $msg", onLog)
                        }
                    }
                }
            }
        } catch (e: Exception) {
            addResult(out, "米游社", "全部游戏", name, "failed", "异常: ${e.message}", onLog)
        }

        if (bbsEnabled) {
            runMiyousheBbsSign(name, cookie, bbsForums, out, onLog, captchaSolver)
        }
    }

    private fun extractSklandToken(raw: String): String {
        val t = raw.trim()
        if (t.startsWith("{")) {
            try {
                val c = JSONObject(t).optJSONObject("data")?.optString("content", "") ?: ""
                if (c.isNotEmpty()) return c.trim()
            } catch (_: Exception) {}
        }
        return t
    }

    private fun sklandSignHeaders(
        cred: String,
        signToken: String,
        path: String,
        bodyOrQuery: String,
        did: String,
        platform: String = "1",
        extraHeaders: Map<String, String> = emptyMap()
    ): Map<String, String> {
        val ts = (System.currentTimeMillis() / 1000L - 2L).toString()
        val headerCa = """{"platform":"$platform","timestamp":"$ts","dId":"$did","vName":"1.0.0"}"""
        val raw = "$path$bodyOrQuery$ts$headerCa"
        val sign = md5Hex(hmacSha256Hex(signToken, raw))
        return mapOf(
            "User-Agent" to SKLAND_UA,
            "cred" to cred,
            "platform" to platform,
            "timestamp" to ts,
            "dId" to did,
            "vName" to "1.0.0",
            "sign" to sign
        ) + extraHeaders
    }

    private fun runSklandAccount(
        name: String,
        token: String,
        enabledGames: Set<String>,
        scoreCheckinEnabled: Boolean,
        out: JSONArray,
        onLog: (String) -> Unit
    ) {
        try {
            val did = UUID.randomUUID().toString()
            val grantResp = httpJson(
                "POST",
                SKLAND_OAUTH_GRANT_URL,
                mapOf("User-Agent" to SKLAND_UA),
                JSONObject().put("appCode", SKLAND_APP_CODE).put("token", token).put("type", 0).toString()
            )
            if (grantResp.optInt("status", -1) != 0) {
                addResult(out, "森空岛", "OAuth2", name, "failed", grantResp.optString("msg", "Token 可能已失效"), onLog)
                return
            }
            val code = grantResp.optJSONObject("data")?.optString("code", "") ?: ""
            val credResp = httpJson(
                "POST",
                SKLAND_CRED_URL,
                mapOf("User-Agent" to SKLAND_UA),
                JSONObject().put("code", code).put("kind", 1).toString()
            )
            if (credResp.optInt("code", -1) != 0) {
                addResult(out, "森空岛", "鉴权", name, "failed", credResp.optString("message", "换取 cred 失败"), onLog)
                return
            }
            val credData = credResp.getJSONObject("data")
            val cred = credData.getString("cred")
            val signToken = credData.getString("token")

            val bindHeaders = sklandSignHeaders(cred, signToken, "/api/v1/game/player/binding", "", did)
            val bindResp = httpJson("GET", SKLAND_BINDING_URL, bindHeaders)
            val apps = bindResp.optJSONObject("data")?.optJSONArray("list") ?: JSONArray()
            if (apps.length() == 0) {
                addResult(out, "森空岛", "绑定角色", name, "failed", "未找到绑定的游戏角色", onLog)
            } else {
                for (i in 0 until apps.length()) {
                    val app = apps.optJSONObject(i) ?: continue
                    val appCode = app.optString("appCode")
                    if (appCode !in enabledGames) continue
                    val binds = app.optJSONArray("bindingList") ?: continue
                    for (j in 0 until binds.length()) {
                        val b = binds.optJSONObject(j) ?: continue
                        val uid = b.optString("uid")
                        val gameId = b.optString("channelMasterId").ifEmpty { b.optString("gameId").ifEmpty { "1" } }
                        val nick = b.optString("nickName").ifEmpty { uid }
                        if (appCode == "arknights") {
                            val body = JSONObject().put("gameId", gameId).put("uid", uid).toString()
                            val h = sklandSignHeaders(cred, signToken, "/api/v1/game/attendance", body, did)
                            val r = httpJson("POST", SKLAND_ARKNIGHTS_SIGN_URL, h, body)
                            val rc = r.optInt("code", -1)
                            val msg = r.optString("message", "")
                            when {
                                rc == 0 -> addResult(out, "森空岛", "明日方舟", "$name($nick)", "ok", "签到成功", onLog)
                                msg.contains("重复") || msg.contains("已签到") ->
                                    addResult(out, "森空岛", "明日方舟", "$name($nick)", "already", "今日已签到", onLog)
                                else -> addResult(out, "森空岛", "明日方舟", "$name($nick)", "failed", "错误($rc): $msg", onLog)
                            }
                        } else if (appCode == "endfield") {
                            val subRoles = b.optJSONArray("roles")
                            val roleList = mutableListOf<JSONObject>()
                            if (subRoles != null && subRoles.length() > 0) {
                                for (k in 0 until subRoles.length()) {
                                    subRoles.optJSONObject(k)?.let { roleList.add(it) }
                                }
                            } else {
                                roleList.add(b)
                            }
                            for (roleObj in roleList) {
                                val roleId = roleObj.optString("roleId").ifEmpty { uid }
                                val serverId = roleObj.optString("serverId").ifEmpty { b.optString("channelMasterId").ifEmpty { "1" } }
                                val rNick = roleObj.optString("nickname").ifEmpty { roleObj.optString("nickName").ifEmpty { nick } }
                                val h = sklandSignHeaders(
                                    cred,
                                    signToken,
                                    "/api/v1/game/endfield/attendance",
                                    "",
                                    "",
                                    platform = "3",
                                    extraHeaders = mapOf("sk-game-role" to "3_${roleId}_${serverId}")
                                )
                                val r = httpJson("POST", SKLAND_ENDFIELD_SIGN_URL, h, "")
                                val rc = r.optInt("code", -1)
                                val msg = r.optString("message", "")
                                when {
                                    rc == 0 -> addResult(out, "森空岛", "明日方舟：终末地", "$name($rNick)", "ok", "签到成功", onLog)
                                    msg.contains("重复") || msg.contains("已签到") ->
                                        addResult(out, "森空岛", "明日方舟：终末地", "$name($rNick)", "already", "今日已签到", onLog)
                                    else -> addResult(out, "森空岛", "明日方舟：终末地", "$name($rNick)", "failed", "错误($rc): $msg", onLog)
                                }
                            }
                        }
                    }
                }
            }

            if (scoreCheckinEnabled) {
                for (sg in SKLAND_SCORE_GAMES) {
                    if (sg.key !in enabledGames) continue
                    try {
                        Thread.sleep(Random.nextLong(500, 1000))
                        val body = JSONObject().put("gameId", sg.gameId).toString()
                        val h = sklandSignHeaders(cred, signToken, "/api/v1/score/checkin", body, did, platform = "1")
                        val r = httpJson("POST", SKLAND_SCORE_CHECKIN_URL, h, body)
                        val rc = r.optInt("code", -1)
                        val msg = r.optString("message", "")
                        val data = r.optJSONObject("data")
                        when {
                            rc == 0 -> {
                                val sc = data?.optInt("score", 0) ?: 0
                                val detail = if (sc > 0) "登岛检票成功（+$sc 积分）" else "登岛检票成功"
                                addResult(out, "森空岛", "${sg.name}·登岛检票", name, "ok", detail, onLog)
                            }
                            msg.contains("重复") || msg.contains("已签到") || msg.contains("已经") || msg.contains("检票") ->
                                addResult(out, "森空岛", "${sg.name}·登岛检票", name, "already", msg.ifEmpty { "今日已完成登岛检票" }, onLog)
                            else ->
                                addResult(out, "森空岛", "${sg.name}·登岛检票", name, "failed", "错误($rc): $msg", onLog)
                        }
                    } catch (e: Exception) {
                        addResult(out, "森空岛", "${sg.name}·登岛检票", name, "failed", "异常: ${e.message}", onLog)
                    }
                }
            }
        } catch (e: Exception) {
            addResult(out, "森空岛", "全部游戏", name, "failed", "异常: ${e.message}", onLog)
        }
    }

    private fun addResult(out: JSONArray, plat: String, game: String, acc: String, st: String, detail: String, onLog: (String) -> Unit) {
        out.put(JSONObject().put("platform", plat).put("game", game).put("account", acc).put("status", st).put("detail", detail))
        onLog("[${nowTime()}] [$plat][$game] $acc -> $detail")
    }

    private fun sendNotifications(notify: JSONObject?, title: String, body: String, onLog: (String) -> Unit) {
        if (notify == null) return
        try {
            val sc = notify.optString("serverchan_key", "").trim()
            if (sc.isNotEmpty()) {
                val form = "title=${URLEncoder.encode(title, "UTF-8")}&desp=${URLEncoder.encode(body, "UTF-8")}"
                httpJson("POST", "https://sctapi.ftqq.com/$sc.send", mapOf("Content-Type" to "application/x-www-form-urlencoded"), form)
                onLog("[${nowTime()}] [推送] Server酱已发送")
            }
            val pp = notify.optString("pushplus_token", "").trim()
            if (pp.isNotEmpty()) {
                val p = JSONObject().put("token", pp).put("title", title).put("content", body).toString()
                httpJson("POST", "https://www.pushplus.plus/send", emptyMap(), p)
                onLog("[${nowTime()}] [推送] PushPlus 已发送")
            }
            val bark = notify.optString("bark_url", "").trim().trimEnd('/')
            if (bark.isNotEmpty()) {
                val u = "$bark/${URLEncoder.encode(title, "UTF-8")}/${URLEncoder.encode(body, "UTF-8")}"
                httpJson("GET", u, emptyMap())
                onLog("[${nowTime()}] [推送] Bark 已发送")
            }
            val wh = notify.optString("webhook_url", "").trim()
            if (wh.isNotEmpty()) {
                val p = JSONObject().put("title", title).put("content", body).toString()
                httpJson("POST", wh, emptyMap(), p)
                onLog("[${nowTime()}] [推送] Webhook 已发送")
            }
        } catch (e: Exception) {
            onLog("[${nowTime()}] [推送] 发送异常: ${e.message}")
        }
    }
}
