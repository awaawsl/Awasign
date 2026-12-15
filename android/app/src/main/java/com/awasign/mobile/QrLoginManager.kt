package com.awasign.mobile

import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

object QrLoginManager {
    private const val MYS_APP_VERSION = "2.71.1"
    private const val PASSPORT_QR_CREATE_URL = "https://passport-api.miyoushe.com/account/ma-cn-passport/app/createQRLogin"
    private const val PASSPORT_QR_QUERY_URL = "https://passport-api.miyoushe.com/account/ma-cn-passport/app/queryQRLoginStatus"
    private const val QR_FETCH_URL = "https://hk4e-sdk.mihoyo.com/hk4e_cn/combo/panda/qrcode/fetch"
    private const val QR_QUERY_URL = "https://hk4e-sdk.mihoyo.com/hk4e_cn/combo/panda/qrcode/query"
    private const val TOKEN_BY_GAME_TOKEN_URL = "https://api-takumi.mihoyo.com/account/ma-cn-session/app/getTokenByGameToken"
    private const val COOKIE_BY_STOKEN_URL = "https://passport-api.mihoyo.com/account/auth/api/getCookieAccountInfoBySToken"
    private const val COOKIE_BY_GAME_TOKEN_URL = "https://api-takumi.mihoyo.com/auth/api/getCookieAccountInfoByGameToken"
    private const val LTOKEN_BY_STOKEN_URL = "https://passport-api.mihoyo.com/account/auth/api/getLTokenBySToken"

    private data class QrSession(val mode: String, val device: String, val ticket: String)
    private val sessions = ConcurrentHashMap<String, QrSession>()

    // -------------------------------------------------------------------------
    // Pure Kotlin QR Code (Version 1-10, Error Correction L) -> SVG
    // -------------------------------------------------------------------------
    private val gfExp = IntArray(512)
    private val gfLog = IntArray(256)

    init {
        var x = 1
        for (i in 0 until 255) {
            gfExp[i] = x
            gfLog[x] = i
            x = x shl 1
            if ((x and 0x100) != 0) x = x xor 0x11D
        }
        for (i in 255 until 512) {
            gfExp[i] = gfExp[i - 255]
        }
    }

    private fun gfMul(a: Int, b: Int): Int {
        if (a == 0 || b == 0) return 0
        return gfExp[gfLog[a] + gfLog[b]]
    }

    private fun rsEncode(data: IntArray, ecLen: Int): IntArray {
        var g = intArrayOf(1)
        for (i in 0 until ecLen) {
            val nxt = IntArray(g.size + 1)
            val root = gfExp[i]
            for (j in g.indices) {
                nxt[j] = nxt[j] xor g[j]
                nxt[j + 1] = nxt[j + 1] xor gfMul(g[j], root)
            }
            g = nxt
        }
        val res = IntArray(data.size + ecLen)
        System.arraycopy(data, 0, res, 0, data.size)
        for (i in data.indices) {
            val coef = res[i]
            if (coef != 0) {
                for (j in 1 until g.size) {
                    res[i + j] = res[i + j] xor gfMul(g[j], coef)
                }
            }
        }
        return res.copyOfRange(data.size, res.size)
    }

    private data class QrSpec(
        val ver: Int,
        val total: Int,
        val ecLen: Int,
        val b1: Int,
        val d1: Int,
        val b2: Int,
        val d2: Int,
        val align: IntArray
    )

    private val qrSpecsL = listOf(
        QrSpec(1, 26, 7, 1, 19, 0, 0, intArrayOf()),
        QrSpec(2, 44, 10, 1, 34, 0, 0, intArrayOf(6, 18)),
        QrSpec(3, 70, 15, 1, 55, 0, 0, intArrayOf(6, 22)),
        QrSpec(4, 100, 20, 1, 80, 0, 0, intArrayOf(6, 26)),
        QrSpec(5, 134, 26, 1, 108, 0, 0, intArrayOf(6, 30)),
        QrSpec(6, 172, 18, 2, 68, 0, 0, intArrayOf(6, 34)),
        QrSpec(7, 196, 20, 2, 78, 0, 0, intArrayOf(6, 22, 38)),
        QrSpec(8, 242, 24, 2, 97, 0, 0, intArrayOf(6, 24, 42)),
        QrSpec(9, 292, 30, 2, 116, 0, 0, intArrayOf(6, 26, 46)),
        QrSpec(10, 346, 18, 2, 68, 2, 69, intArrayOf(6, 28, 50))
    )

    fun encodeQrSvg(text: String): String {
        val raw = text.toByteArray(Charsets.UTF_8)
        val spec = qrSpecsL.firstOrNull { s ->
            val capBytes = s.b1 * s.d1 + s.b2 * s.d2
            val ccBits = if (s.ver < 10) 8 else 16
            4 + ccBits + raw.size * 8 <= capBytes * 8
        } ?: throw IllegalArgumentException("二维码内容过长")

        val dataCwTotal = spec.b1 * spec.d1 + spec.b2 * spec.d2
        val bits = ArrayList<Int>(dataCwTotal * 8)
        fun pushBits(value: Int, length: Int) {
            for (shift in length - 1 downTo 0) {
                bits.add((value ushr shift) and 1)
            }
        }

        pushBits(0b0100, 4)
        pushBits(raw.size, if (spec.ver < 10) 8 else 16)
        for (b in raw) pushBits(b.toInt() and 0xFF, 8)
        val termLen = minOf(4, dataCwTotal * 8 - bits.size)
        if (termLen > 0) pushBits(0, termLen)
        while (bits.size % 8 != 0) bits.add(0)

        val dataBytes = ArrayList<Int>(dataCwTotal)
        var bi = 0
        while (bi < bits.size) {
            var v = 0
            for (j in 0 until 8) v = v or (bits[bi + j] shl (7 - j))
            dataBytes.add(v)
            bi += 8
        }
        val padCycle = intArrayOf(0xEC, 0x11)
        var pIdx = 0
        while (dataBytes.size < dataCwTotal) {
            dataBytes.add(padCycle[pIdx % 2])
            pIdx++
        }

        val blocks = ArrayList<IntArray>()
        val ecs = ArrayList<IntArray>()
        var pos = 0
        repeat(spec.b1) {
            val blk = IntArray(spec.d1) { dataBytes[pos + it] }
            pos += spec.d1
            blocks.add(blk)
            ecs.add(rsEncode(blk, spec.ecLen))
        }
        repeat(spec.b2) {
            val blk = IntArray(spec.d2) { dataBytes[pos + it] }
            pos += spec.d2
            blocks.add(blk)
            ecs.add(rsEncode(blk, spec.ecLen))
        }

        val finalCw = ArrayList<Int>(spec.total)
        val maxD = maxOf(spec.d1, spec.d2)
        for (i in 0 until maxD) {
            for (blk in blocks) {
                if (i < blk.size) finalCw.add(blk[i])
            }
        }
        for (i in 0 until spec.ecLen) {
            for (ec in ecs) finalCw.add(ec[i])
        }

        val size = spec.ver * 4 + 17
        val mat = Array(size) { IntArray(size) }
        val isFunc = Array(size) { BooleanArray(size) }

        fun setFunc(r: Int, c: Int, v: Boolean) {
            if (r in 0 until size && c in 0 until size) {
                mat[r][c] = if (v) 1 else 0
                isFunc[r][c] = true
            }
        }

        fun placeFinder(r0: Int, c0: Int) {
            for (r in -1..7) {
                for (c in -1..7) {
                    val rr = r0 + r
                    val cc = c0 + c
                    if (rr in 0 until size && cc in 0 until size) {
                        val inOuter = r in 0..6 && c in 0..6
                        val onBorder = r == 0 || r == 6 || c == 0 || c == 6
                        val inCenter = r in 2..4 && c in 2..4
                        setFunc(rr, cc, inOuter && (onBorder || inCenter))
                    }
                }
            }
        }

        placeFinder(0, 0)
        placeFinder(0, size - 7)
        placeFinder(size - 7, 0)

        for (r in spec.align) {
            for (c in spec.align) {
                if (!isFunc[r][c]) {
                    for (dr in -2..2) {
                        for (dc in -2..2) {
                            val d = maxOf(kotlin.math.abs(dr), kotlin.math.abs(dc))
                            setFunc(r + dr, c + dc, d == 0 || d == 2)
                        }
                    }
                }
            }
        }

        for (i in 8 until size - 8) {
            setFunc(6, i, i % 2 == 0)
            setFunc(i, 6, i % 2 == 0)
        }
        setFunc(size - 8, 8, true)

        for (i in 0..8) {
            if (i != 6) {
                isFunc[8][i] = true
                isFunc[i][8] = true
            }
        }
        for (i in 0 until 8) {
            isFunc[8][size - 1 - i] = true
            isFunc[size - 1 - i][8] = true
        }

        if (spec.ver >= 7) {
            val vBits = spec.ver shl 12
            var remV = vBits
            for (i in 5 downTo 0) {
                if (((remV ushr (i + 12)) and 1) != 0) remV = remV xor (0x1F25 shl i)
            }
            val vInfo = vBits or remV
            for (i in 0 until 18) {
                val bit = ((vInfo ushr i) and 1) != 0
                val r = i / 3
                val c = size - 11 + (i % 3)
                setFunc(r, c, bit)
                setFunc(c, r, bit)
            }
        }

        val allBits = IntArray(finalCw.size * 8)
        var abIdx = 0
        for (cw in finalCw) {
            for (s in 7 downTo 0) {
                allBits[abIdx++] = (cw ushr s) and 1
            }
        }

        var bitIdx = 0
        var col = size - 1
        var up = true
        while (col > 0) {
            if (col == 6) col--
            val rows = if (up) (size - 1 downTo 0) else (0 until size)
            for (row in rows) {
                for (dc in intArrayOf(0, -1)) {
                    val cc = col + dc
                    if (!isFunc[row][cc]) {
                        val b = if (bitIdx < allBits.size) allBits[bitIdx++] else 0
                        mat[row][cc] = b xor (if ((row + cc) % 2 == 0) 1 else 0)
                    }
                }
            }
            up = !up
            col -= 2
        }

        val fmtData = (0b01 shl 3) or 0b000
        var d = fmtData shl 10
        for (i in 4 downTo 0) {
            if (((d ushr (i + 10)) and 1) != 0) d = d xor (0x537 shl i)
        }
        val fmt = ((fmtData shl 10) or d) xor 0x5412
        for (i in 0 until 15) {
            val bit = (fmt ushr i) and 1
            when {
                i < 6 -> mat[i][8] = bit
                i < 8 -> mat[i + 1][8] = bit
                else -> mat[8][14 - i] = bit
            }
            if (i < 8) {
                mat[8][size - 1 - i] = bit
            } else {
                mat[size - 15 + i][8] = bit
            }
        }

        val sb = StringBuilder(size * size * 18)
        sb.append("<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"-2 -2 ")
            .append(size + 4).append(" ").append(size + 4)
            .append("\" shape-rendering=\"crispEdges\"><rect x=\"-2\" y=\"-2\" width=\"")
            .append(size + 4).append("\" height=\"").append(size + 4)
            .append("\" fill=\"#fff\"/><g fill=\"#111827\">")
        for (r in 0 until size) {
            for (c in 0 until size) {
                if (mat[r][c] == 1) {
                    sb.append("<rect x=\"").append(c).append("\" y=\"").append(r)
                        .append("\" width=\"1\" height=\"1\"/>")
                }
            }
        }
        sb.append("</g></svg>")
        return sb.toString()
    }

    // -------------------------------------------------------------------------
    // HTTP helper & Miyoushe QR Login Flow
    // -------------------------------------------------------------------------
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

    private fun passportHeaders(deviceId: String): Map<String, String> = mapOf(
        "x-rpc-app_id" to "bll8iq97cem8",
        "x-rpc-client_type" to "2",
        "x-rpc-app_version" to MYS_APP_VERSION,
        "x-rpc-sys_version" to "13",
        "x-rpc-device_id" to deviceId,
        "x-rpc-device_name" to "Xiaomi Mi 13",
        "x-rpc-device_model" to "Mi 13",
        "User-Agent" to "okhttp/4.9.3",
        "Content-Type" to "application/json",
        "Accept" to "application/json"
    )

    fun createMysQr(): JSONObject {
        return try {
            val sid = UUID.randomUUID().toString().replace("-", "")
            val device = UUID.randomUUID().toString()

            // 1) 优先使用米游社官方 Passport App 扫码接口（直接下发 SToken，避免旧 hk4e-sdk 触发风控）
            try {
                val pResp = httpJson("POST", PASSPORT_QR_CREATE_URL, passportHeaders(device), "{}")
                if (pResp.optInt("retcode", -1) == 0) {
                    val data = pResp.optJSONObject("data")
                    val qrUrl = data?.optString("url", "") ?: ""
                    var ticket = data?.optString("ticket", "") ?: ""
                    if (ticket.isEmpty() && qrUrl.isNotEmpty()) {
                        ticket = Regex("[?&]ticket=([^&]+)").find(qrUrl)?.groupValues?.get(1) ?: ""
                    }
                    if (qrUrl.isNotEmpty() && ticket.isNotEmpty()) {
                        sessions[sid] = QrSession("passport_app", device, ticket)
                        return JSONObject()
                            .put("ok", true)
                            .put("session_id", sid)
                            .put("qr_svg", encodeQrSvg(qrUrl))
                            .put("qr_url", qrUrl)
                    }
                }
            } catch (_: Exception) {}

            // 2) 备用通道：hk4e-sdk
            val payload = JSONObject().put("app_id", "4").put("device", device).toString()
            val resp = httpJson(
                "POST",
                QR_FETCH_URL,
                mapOf(
                    "Content-Type" to "application/json",
                    "Accept" to "application/json",
                    "User-Agent" to "okhttp/4.9.3",
                    "x-rpc-device_id" to device
                ),
                payload
            )
            if (resp.optInt("retcode", -1) != 0) {
                return JSONObject().put("ok", false).put("message", resp.optString("message", "获取米游社二维码失败"))
            }
            val qrUrl = resp.optJSONObject("data")?.optString("url", "") ?: ""
            val ticket = Regex("[?&]ticket=([^&]+)").find(qrUrl)?.groupValues?.get(1) ?: ""
            if (ticket.isEmpty()) {
                return JSONObject().put("ok", false).put("message", "未获取到米游社登录 ticket")
            }
            sessions[sid] = QrSession("hk4e", device, ticket)
            JSONObject()
                .put("ok", true)
                .put("session_id", sid)
                .put("qr_svg", encodeQrSvg(qrUrl))
                .put("qr_url", qrUrl)
        } catch (e: Exception) {
            JSONObject().put("ok", false).put("message", "生成二维码失败: ${e.message}")
        }
    }

    private fun finishMysStokenLogin(
        sid: String,
        aid: String,
        mid: String,
        stoken: String,
        uid: String = "",
        gameToken: String = ""
    ): JSONObject {
        val stCookie = "stuid=$aid; stoken=$stoken; mid=$mid"
        val stHeaders = mapOf(
            "Cookie" to stCookie,
            "x-rpc-app_id" to "bll8iq97cem8",
            "x-rpc-client_type" to "4",
            "x-rpc-app_version" to MYS_APP_VERSION,
            "User-Agent" to "okhttp/4.9.3"
        )
        var cookieToken = ""
        try {
            val ctResp = httpJson("GET", COOKIE_BY_STOKEN_URL, stHeaders)
            if (ctResp.optInt("retcode", -1) == 0) {
                cookieToken = ctResp.optJSONObject("data")?.optString("cookie_token", "") ?: ""
            }
        } catch (_: Exception) {}

        if (cookieToken.isEmpty() && uid.isNotEmpty() && gameToken.isNotEmpty()) {
            try {
                val fbUrl = "$COOKIE_BY_GAME_TOKEN_URL?account_id=${URLEncoder.encode(uid, "UTF-8")}&game_token=${URLEncoder.encode(gameToken, "UTF-8")}"
                val fbResp = httpJson("GET", fbUrl, mapOf("User-Agent" to "okhttp/4.9.3"))
                if (fbResp.optInt("retcode", -1) == 0) {
                    cookieToken = fbResp.optJSONObject("data")?.optString("cookie_token", "") ?: ""
                }
            } catch (_: Exception) {}
        }

        var ltoken = ""
        try {
            val ltResp = httpJson("GET", LTOKEN_BY_STOKEN_URL, stHeaders)
            ltoken = ltResp.optJSONObject("data")?.optString("ltoken", "") ?: ""
        } catch (_: Exception) {}

        val parts = mutableListOf("account_id_v2=$aid", "account_mid_v2=$mid")
        if (cookieToken.isNotEmpty()) parts.add("cookie_token_v2=$cookieToken")
        if (ltoken.isNotEmpty()) parts.add("ltoken_v2=$ltoken")
        parts.add("ltmid_v2=$mid")
        parts.add("ltuid_v2=$aid")
        parts.add("stuid=$aid")
        parts.add("stoken=$stoken")
        parts.add("mid=$mid")

        sessions.remove(sid)
        return JSONObject()
            .put("status", "confirmed")
            .put("aid", aid)
            .put("cookie", parts.joinToString("; "))
    }

    fun pollMysQr(sid: String): JSONObject {
        val sess = sessions[sid]
            ?: return JSONObject().put("status", "expired").put("message", "二维码会话已失效，请刷新")
        return try {
            if (sess.mode == "passport_app") {
                val payload = JSONObject().put("ticket", sess.ticket).toString()
                val resp = httpJson("POST", PASSPORT_QR_QUERY_URL, passportHeaders(sess.device), payload)
                val rc = resp.optInt("retcode", -1)
                if (rc != 0) {
                    sessions.remove(sid)
                    return JSONObject().put("status", "expired").put("message", resp.optString("message", "二维码已过期($rc)"))
                }
                val data = resp.optJSONObject("data") ?: JSONObject()
                return when (val stat = data.optString("status", "")) {
                    "Created", "Init" -> JSONObject().put("status", "waiting")
                    "Scanned" -> JSONObject().put("status", "scanned")
                    "Confirmed" -> {
                        val tokens = data.optJSONArray("tokens")
                        var stoken = ""
                        if (tokens != null) {
                            for (i in 0 until tokens.length()) {
                                val tk = tokens.optJSONObject(i) ?: continue
                                val tVal = tk.optString("token", "").trim()
                                if (tVal.isNotEmpty() && (tk.optInt("token_type", 0) == 1 || stoken.isEmpty())) {
                                    stoken = tVal
                                }
                            }
                        }
                        val userInfo = data.optJSONObject("user_info") ?: JSONObject()
                        val aid = userInfo.optString("aid", "")
                        val mid = userInfo.optString("mid", "")
                        if (stoken.isEmpty() || aid.isEmpty()) {
                            sessions.remove(sid)
                            return JSONObject().put("status", "expired").put("message", "扫码成功但未返回 SToken，请刷新重试")
                        }
                        finishMysStokenLogin(sid, aid, mid, stoken)
                    }
                    else -> JSONObject().put("status", "expired").put("message", "未知状态: $stat")
                }
            }

            // 备用通道：hk4e-sdk
            val payload = JSONObject()
                .put("app_id", "4")
                .put("device", sess.device)
                .put("ticket", sess.ticket)
                .toString()
            val resp = httpJson(
                "POST",
                QR_QUERY_URL,
                mapOf(
                    "Content-Type" to "application/json",
                    "Accept" to "application/json",
                    "User-Agent" to "okhttp/4.9.3",
                    "x-rpc-device_id" to sess.device
                ),
                payload
            )
            if (resp.optInt("retcode", -1) != 0) {
                sessions.remove(sid)
                return JSONObject().put("status", "expired").put("message", resp.optString("message", "二维码已过期"))
            }
            val data = resp.optJSONObject("data") ?: JSONObject()
            when (val stat = data.optString("stat", "")) {
                "Init" -> JSONObject().put("status", "waiting")
                "Scanned" -> JSONObject().put("status", "scanned")
                "Confirmed" -> {
                    val rawStr = data.optJSONObject("payload")?.optString("raw", "{}") ?: "{}"
                    val rawObj = JSONObject(rawStr)
                    val uid = rawObj.optString("uid", "")
                    val gameToken = rawObj.optString("token", "")

                    val stBody = JSONObject()
                        .put("account_id", uid.toLongOrNull() ?: 0L)
                        .put("game_token", gameToken)
                        .toString()
                    val stResp = httpJson(
                        "POST",
                        TOKEN_BY_GAME_TOKEN_URL,
                        mapOf(
                            "x-rpc-app_id" to "bll8iq97cem8",
                            "Content-Type" to "application/json",
                            "User-Agent" to "okhttp/4.9.3"
                        ),
                        stBody
                    )
                    if (stResp.optInt("retcode", -1) != 0) {
                        return JSONObject().put("status", "expired").put("message", "换取 SToken 失败: ${stResp.optString("message")}")
                    }
                    val stData = stResp.getJSONObject("data")
                    val stoken = stData.getJSONObject("token").getString("token")
                    val userInfo = stData.getJSONObject("user_info")
                    val aid = userInfo.getString("aid")
                    val mid = userInfo.getString("mid")
                    finishMysStokenLogin(sid, aid, mid, stoken, uid, gameToken)
                }
                else -> JSONObject().put("status", "expired").put("message", "未知状态: $stat")
            }
        } catch (e: Exception) {
            JSONObject().put("status", "expired").put("message", "查询扫码状态失败: ${e.message}")
        }
    }
}
