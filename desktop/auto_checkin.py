#!/usr/bin/env python3
"""
米游社 (Miyoushe) & 森空岛 (Skland) 自动签到程序
================================================
特性：
- 零第三方依赖（仅使用 Python 3.9+ 标准库），开箱即用
- 支持米游社国服多游戏签到：原神、崩坏：星穹铁道、绝区零、崩坏3、未定事件簿、崩坏学园2
- 支持森空岛签到：明日方舟、明日方舟：终末地
- 支持多账号、本地 config.json 与环境变量（适配本地/Cron/青龙面板/GitHub Actions）
- 支持 Bark / PushPlus / Server酱 / 飞书 / 钉钉 / 企业微信 / Discord 推送通知
- 内置签名算法、请求重试、风控/重复签到识别与敏感信息脱敏

用法：
  python3 auto_checkin.py --init             # 生成 config.json 配置模板
  python3 auto_checkin.py                    # 读取 config.json 或环境变量执行全部签到
  python3 auto_checkin.py --only mys         # 仅执行米游社签到
  python3 auto_checkin.py --only skland      # 仅执行森空岛签到
  python3 auto_checkin.py --config my.json   # 指定配置文件路径
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import hmac
import json
import logging
import os
import random
import string
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


# =============================================================================
# 日志配置
# =============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("auto_checkin")


# =============================================================================
# 常量与默认游戏配置
# =============================================================================

DEFAULT_TIMEOUT = 20
DEFAULT_RETRIES = 3

# 米游社客户端版本与 Salt（如未来官方更新，可在 config.json 中覆盖）
MYS_APP_VERSION = "2.71.1"
MYS_PASSPORT_APP_VERSION = "2.119.0"
MYS_SALT_WEB = "jEpJb9rRARU2rXDA9qYbZ3selxkuct9a"
MYS_SALT_6X = "t0qEgfub6cvueAPgR5m9aQWWVciEer7v"
MYS_SALT_PROD = "JwYDpKvLj6MrMqqYU6jTKF17KNO2PXoS"
MYS_EXCHANGE_URL = "https://passport-api.mihoyo.com/account/ma-cn-session/app/exchange"

MYS_BINDING_URL = (
    "https://api-takumi.mihoyo.com/binding/api/getUserGameRolesByCookie"
)
MYS_BBS_SIGN_URL = "https://bbs-api.miyoushe.com/apihub/app/api/signIn"
MYS_BBS_CREATE_VERIFY_URL = "https://bbs-api.miyoushe.com/misc/api/createVerification"
MYS_BBS_VERIFY_URL = "https://bbs-api.miyoushe.com/misc/api/verifyVerification"
MYS_DEVICE_FP_URL = "https://public-data-api.mihoyo.com/device-fp/api/getFp"
MYS_MULTI_TOKEN_URL = (
    "https://api-takumi.mihoyo.com/auth/api/getMultiTokenByLoginTicket"
)

# 米游社社区版区打卡配置 (gids)
MYS_FORUMS: Dict[str, Dict[str, Any]] = {
    "genshin": {"name": "原神", "gid": 2},
    "starrail": {"name": "崩坏：星穹铁道", "gid": 6},
    "zzz": {"name": "绝区零", "gid": 8},
    "bh3": {"name": "崩坏3", "gid": 1},
    "nxx": {"name": "未定事件簿", "gid": 4},
    "bh2": {"name": "崩坏学园2", "gid": 3},
    "dby": {"name": "大别野", "gid": 5},
}

# 米游社各游戏签到配置（act_id 支持在 config.json 的 mihoyo.act_id_overrides 中覆盖）
MYS_GAMES: Dict[str, Dict[str, str]] = {
    "genshin": {
        "name": "原神",
        "game_biz": "hk4e_cn",
        "sign_game": "hk4e",
        "act_id": "e202311201442471",
        "api_base": "https://api-takumi.mihoyo.com/event/luna/hk4e",
        "referer": "https://act.mihoyo.com/",
    },
    "starrail": {
        "name": "崩坏：星穹铁道",
        "game_biz": "hkrpg_cn",
        "sign_game": "hkrpg",
        "act_id": "e202304121516551",
        "api_base": "https://api-takumi.mihoyo.com/event/luna/hkrpg",
        "referer": "https://act.mihoyo.com/",
    },
    "zzz": {
        "name": "绝区零",
        "game_biz": "nap_cn",
        "sign_game": "zzz",
        "act_id": "e202406242138391",
        "api_base": "https://api-takumi.mihoyo.com/event/luna/zzz",
        "referer": "https://act.mihoyo.com/",
    },
    "bh3": {
        "name": "崩坏3",
        "game_biz": "bh3_cn",
        "sign_game": "bh3",
        "act_id": "e202306201626331",
        "api_base": "https://api-takumi.mihoyo.com/event/luna/bh3",
        "referer": "https://act.mihoyo.com/",
    },
    "nxx": {
        "name": "未定事件簿",
        "game_biz": "nxx_cn",
        "sign_game": "nxx",
        "act_id": "e202202251749321",
        "api_base": "https://api-takumi.mihoyo.com/event/luna/nxx",
        "referer": "https://act.mihoyo.com/",
    },
    "bh2": {
        "name": "崩坏学园2",
        "game_biz": "bh2_cn",
        "sign_game": "bh2",
        "act_id": "e202203291431091",
        "api_base": "https://api-takumi.mihoyo.com/event/luna/bh2",
        "referer": "https://act.mihoyo.com/",
    },
}

# 森空岛接口常量
SKLAND_APP_CODE = "4ca99fa6b56cc2ba"
SKLAND_OAUTH_GRANT_URL = "https://as.hypergryph.com/user/oauth2/v2/grant"
SKLAND_CRED_URL = "https://zonai.skland.com/web/v1/user/auth/generate_cred_by_code"
SKLAND_BINDING_URL = "https://zonai.skland.com/api/v1/game/player/binding"
SKLAND_ARKNIGHTS_SIGN_URL = "https://zonai.skland.com/api/v1/game/attendance"
SKLAND_ENDFIELD_SIGN_URL = "https://zonai.skland.com/api/v1/game/endfield/attendance"
SKLAND_SCORE_CHECKIN_URL = "https://zonai.skland.com/api/v1/score/checkin"

# 森空岛登岛检票（平台积分签到）各版区 gameId
SKLAND_SCORE_GAMES: Dict[str, Dict[str, str]] = {
    "arknights": {"game_id": "1", "name": "明日方舟"},
    "endfield": {"game_id": "3", "name": "明日方舟：终末地"},
}


# =============================================================================
# 通用工具函数
# =============================================================================

def mask_uid(uid: str) -> str:
    """脱敏显示 UID，避免日志泄露完整账号信息。"""
    s = str(uid)
    if len(s) <= 4:
        return "****"
    return f"{s[:2]}{'*' * (len(s) - 4)}{s[-2:]}"


def md5_hex(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def http_json(
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    raw_body: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
) -> Dict[str, Any]:
    """使用标准库发起 HTTP 请求并解析 JSON，内置指数退避重试。"""
    full_url = url
    if params:
        query_str = urllib.parse.urlencode(params)
        sep = "&" if "?" in url else "?"
        full_url = f"{url}{sep}{query_str}"

    req_headers = dict(headers or {})
    data: Optional[bytes] = None
    if raw_body is not None:
        data = raw_body.encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
    elif json_body is not None:
        data = json.dumps(json_body, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        req_headers.setdefault("Content-Type", "application/json; charset=utf-8")

    last_err: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            full_url, data=data, headers=req_headers, method=method.upper()
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                body_text = resp.read().decode(charset, errors="replace")
                return json.loads(body_text) if body_text.strip() else {}
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
                parsed = json.loads(err_body)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
            last_err = RuntimeError(f"HTTP {exc.code}: {err_body[:200]}")
        except Exception as exc:
            last_err = exc

        if attempt < retries:
            sleep_sec = min(2**attempt, 8) + random.uniform(0.2, 0.8)
            logger.warning(
                "请求失败（第 %d/%d 次），%.1f 秒后重试：%s",
                attempt,
                retries,
                sleep_sec,
                last_err,
            )
            time.sleep(sleep_sec)

    raise RuntimeError(f"请求最终失败 ({full_url}): {last_err}")


@dataclasses.dataclass
class CheckinResult:
    platform: str
    account_name: str
    game_name: str
    role_info: str
    status: str  # "成功" | "已签到" | "风控/验证码" | "失败"
    detail: str

    def format_line(self) -> str:
        icon = {
            "成功": "✅",
            "已签到": "☑️",
            "风控/验证码": "⚠️",
            "跳过": "⏭️",
            "失败": "❌",
        }.get(self.status, "•")
        return (
            f"{icon} [{self.platform}][{self.account_name}] "
            f"{self.game_name} ({self.role_info}): {self.status} - {self.detail}"
        )


# =============================================================================
# 米游社 (Miyoushe) 签到模块
# =============================================================================

def _make_ds2_with_salt(salt: str, body_str: str = "", query_str: str = "") -> str:
    t = str(int(time.time()))
    r = str(random.randint(100001, 200000))
    c = md5_hex(f"salt={salt}&t={t}&r={r}&b={body_str}&q={query_str}")
    return f"{t},{r},{c}"


def _extract_exchanged_token(resp: Dict[str, Any], fallback_key: str) -> str:
    if resp.get("retcode") != 0:
        return ""
    data = resp.get("data") or {}
    tok = data.get("token")
    if isinstance(tok, dict) and tok.get("token"):
        return str(tok["token"]).strip()
    if isinstance(tok, str) and tok.strip():
        return tok.strip()
    tokens = data.get("tokens")
    if isinstance(tokens, list):
        for item in tokens:
            if isinstance(item, dict) and item.get("token"):
                return str(item["token"]).strip()
    if data.get(fallback_key):
        return str(data[fallback_key]).strip()
    return ""


def exchange_stoken_for_web_tokens(
    aid: str,
    mid: str,
    stoken: str,
    device_id: Optional[str] = None,
) -> Tuple[str, str]:
    """使用新接口 POST ma-cn-session/app/exchange 将 stoken 换取 cookie_token_v2 (type=4) 与 ltoken_v2 (type=2)。"""
    dev = device_id or str(uuid.uuid3(uuid.NAMESPACE_URL, f"{aid}:{stoken}"))
    cookie_token = ""
    ltoken = ""

    def _call_exchange(dst_type: int, fb_key: str) -> str:
        body_obj: Dict[str, Any] = {
            "dst_token_type": dst_type,
            "src_token": {"token": stoken, "token_type": 1},
        }
        if mid:
            body_obj["mid"] = mid
        body_str = json.dumps(body_obj, separators=(",", ":"))
        headers = {
            "DS": _make_ds2_with_salt(MYS_SALT_PROD, body_str=body_str, query_str=""),
            "x-rpc-app_id": "bll8iq97cem8",
            "x-rpc-app_version": MYS_PASSPORT_APP_VERSION,
            "x-rpc-client_type": "2",
            "x-rpc-device_id": dev,
            "x-rpc-sys_version": "13",
            "x-rpc-device_name": "Xiaomi Mi 13",
            "x-rpc-device_model": "Mi 13",
            "User-Agent": "okhttp/4.9.3",
            "Content-Type": "application/json; charset=utf-8",
        }
        try:
            resp = http_json("POST", MYS_EXCHANGE_URL, headers=headers, raw_body=body_str)
            return _extract_exchanged_token(resp, fb_key)
        except Exception as exc:
            logger.debug("ma-cn-session/app/exchange (type=%s) 失败: %s", dst_type, exc)
            return ""

    cookie_token = _call_exchange(4, "cookie_token")
    ltoken = _call_exchange(2, "ltoken")

    # 兼容备用：旧版 api-takumi GET 接口（适用于部分 stoken v1）
    if not cookie_token and aid and stoken:
        try:
            st_ck = f"stuid={aid}; stoken={stoken}" + (f"; mid={mid}" if mid else "")
            resp = http_json(
                "GET",
                "https://api-takumi.mihoyo.com/auth/api/getCookieAccountInfoBySToken",
                headers={
                    "Cookie": st_ck,
                    "x-rpc-app_id": "bll8iq97cem8",
                    "User-Agent": "okhttp/4.9.3",
                },
            )
            if resp.get("retcode") == 0:
                cookie_token = str(resp.get("data", {}).get("cookie_token", "")).strip()
        except Exception:
            pass

    return cookie_token, ltoken


def fetch_mys_device_fp(device_id: str) -> str:
    """向米游社官方接口申请设备指纹 (x-rpc-device_fp)，显著降低 1034 风控概率。"""
    seed_id = "".join(random.choices("0123456789abcdef", k=16))
    seed_time = str(int(time.time() * 1000))
    ext_fields = {
        "proxyStatus": 0,
        "isRoot": 0,
        "romCapacity": "512",
        "deviceName": "Mi 13",
        "productName": "fuxi",
        "romRemain": "256",
        "hostname": "dg02-pool03-kvm87",
        "screenSize": "1080x2400",
        "isTablet": 0,
        "aaid": "",
        "model": "2211133C",
        "brand": "Xiaomi",
        "hardware": "qcom",
        "deviceType": "fuxi",
        "devId": "REL",
        "serialNumber": "unknown",
        "sdCapacity": "125943",
        "buildTime": "1699000000000",
        "buildUser": "builder",
        "simState": "5",
        "ramRemain": "6144",
        "appUpdateTimeDiff": 1700000000000,
        "deviceInfo": "Xiaomi/fuxi/fuxi:13/TKQ1.220829.002/V14.0.28.0.TMCCNXM:user/release-keys",
        "vaid": "",
        "buildType": "user",
        "sdkVersion": "33",
        "ui_mode": "UI_MODE_TYPE_NORMAL",
        "isMockLocation": 0,
        "cpuType": "arm64-v8a",
        "isAirMode": 0,
        "ringMode": 2,
        "chargeStatus": 1,
        "manufacturer": "Xiaomi",
        "emulatorStatus": 0,
        "appMemory": "512",
        "osVersion": "13",
        "vendor": "unknown",
        "accelerometer": "0.0x9.8x0.0",
        "sdRemain": "60000",
        "buildTags": "release-keys",
        "packageName": "com.mihoyo.hyperion",
        "networkType": "WiFi",
        "oaid": "",
        "debugStatus": 1,
        "ramCapacity": "12288",
        "magnetometer": "20.0x-15.0x40.0",
        "display": "TKQ1.220829.002",
        "appInstallTimeDiff": 1695000000000,
        "packageVersion": "2.20.2",
        "gyroscope": "0.0x0.0x0.0",
        "batteryStatus": 85,
        "hasKeyboard": 0,
        "board": "kalama",
    }
    payload = {
        "seed_id": seed_id,
        "device_id": device_id.upper(),
        "platform": "2",
        "seed_time": seed_time,
        "ext_fields": json.dumps(ext_fields, separators=(",", ":")),
        "app_name": "bbs_cn",
        "device_fp": "38d7f4c7",
    }
    try:
        resp = http_json(
            "POST",
            MYS_DEVICE_FP_URL,
            headers={"User-Agent": "okhttp/4.9.3"},
            json_body=payload,
            retries=2,
        )
        if resp.get("retcode") == 0:
            fp = str(resp.get("data", {}).get("device_fp", "")).strip()
            if fp:
                return fp
    except Exception as exc:
        logger.debug("获取米游社 device_fp 失败（将使用默认指纹）: %s", exc)
    return "38d7f4c700000"


class MiyousheClient:
    """米游社国服游戏自动签到客户端。"""

    def __init__(
        self,
        cookie: str,
        account_name: str = "默认账号",
        enabled_games: Optional[List[str]] = None,
        act_id_overrides: Optional[Dict[str, str]] = None,
        app_version: str = MYS_APP_VERSION,
        salt_web: str = MYS_SALT_WEB,
        bbs_signin_enabled: bool = True,
        bbs_forums: Optional[List[str]] = None,
        salt_6x: str = MYS_SALT_6X,
        captcha_solver: Optional[Callable[[str, str, str], Optional[Dict[str, str]]]] = None,
    ) -> None:
        self.cookie = cookie.strip()
        self.account_name = account_name
        self.enabled_games = enabled_games if enabled_games is not None else list(MYS_GAMES.keys())
        self.act_id_overrides = act_id_overrides or {}
        self.app_version = app_version
        self.salt_web = salt_web
        self.bbs_signin_enabled = bool(bbs_signin_enabled)
        self.bbs_forums = (
            bbs_forums
            if bbs_forums is not None
            else ["genshin", "starrail", "zzz", "bh3", "nxx", "dby"]
        )
        self.salt_6x = salt_6x
        self.captcha_solver = captcha_solver
        # 基于 Cookie 生成稳定 device_id，避免每次请求变化触发风控
        self.device_id = str(uuid.uuid3(uuid.NAMESPACE_URL, self.cookie))
        self._device_fp: Optional[str] = None

    def generate_ds(self) -> str:
        """生成米游社网页端 DS 签名：t,r,md5(salt=...&t=...&r=...)"""
        t = str(int(time.time()))
        r = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
        c = md5_hex(f"salt={self.salt_web}&t={t}&r={r}")
        return f"{t},{r},{c}"

    def generate_ds2(self, body_str: str = "", query_str: str = "") -> str:
        """生成米游社 App 端 DS2 签名（用于版区打卡等社区接口）。"""
        t = str(int(time.time()))
        r = str(random.randint(100001, 200000))
        c = md5_hex(f"salt={self.salt_6x}&t={t}&r={r}&b={body_str}&q={query_str}")
        return f"{t},{r},{c}"

    def _parse_cookie(self) -> Dict[str, str]:
        jar: Dict[str, str] = {}
        for part in self.cookie.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                k = k.strip()
                v = v.strip()
                if k:
                    jar[k] = v
        return jar

    def _resolve_stoken_cookie(self) -> Optional[str]:
        """解析或通过 login_ticket 换取版区打卡所需的 stoken Cookie。"""
        jar = self._parse_cookie()
        uid = (
            jar.get("stuid")
            or jar.get("ltuid_v2")
            or jar.get("ltuid")
            or jar.get("account_id_v2")
            or jar.get("account_id")
            or jar.get("login_uid")
            or ""
        )
        stoken = jar.get("stoken") or jar.get("stoken_v2") or ""
        mid = jar.get("mid") or jar.get("ltmid_v2") or jar.get("account_mid_v2") or ""

        if not stoken and jar.get("login_ticket") and uid:
            try:
                resp = http_json(
                    "GET",
                    MYS_MULTI_TOKEN_URL,
                    headers={"User-Agent": "okhttp/4.9.3"},
                    params={
                        "login_ticket": jar["login_ticket"],
                        "token_types": "3",
                        "uid": uid,
                    },
                )
                if resp.get("retcode") == 0:
                    for item in resp.get("data", {}).get("list", []) or []:
                        if item.get("name") == "stoken" and item.get("token"):
                            stoken = str(item["token"]).strip()
                            break
            except Exception as exc:
                logger.debug("通过 login_ticket 换取 stoken 失败: %s", exc)

        if not stoken or not uid:
            return None
        parts = [f"stuid={uid}", f"stoken={stoken}"]
        if mid:
            parts.append(f"mid={mid}")
        return "; ".join(parts)

    def _get_device_fp(self) -> str:
        if not self._device_fp:
            self._device_fp = fetch_mys_device_fp(self.device_id)
        return self._device_fp

    def _bbs_headers(
        self,
        stoken_cookie: str,
        body_str: str = "",
        query_str: str = "",
        challenge: str = "",
    ) -> Dict[str, str]:
        headers = {
            "DS": self.generate_ds2(body_str=body_str, query_str=query_str),
            "x-rpc-client_type": "2",
            "x-rpc-app_version": self.app_version,
            "x-rpc-sys_version": "13",
            "x-rpc-channel": "miyousheluodi",
            "x-rpc-device_id": self.device_id,
            "x-rpc-device_fp": self._get_device_fp(),
            "x-rpc-device_name": "Xiaomi Mi 13",
            "x-rpc-device_model": "Mi 13",
            "Referer": "https://app.mihoyo.com",
            "User-Agent": "okhttp/4.9.3",
            "Cookie": stoken_cookie,
        }
        if challenge:
            headers["x-rpc-challenge"] = challenge
        return headers

    def _solve_bbs_1034(self, stoken_cookie: str) -> Optional[str]:
        """调用官方 createVerification -> 交互式极验弹窗 -> verifyVerification，返回通过后的 x-rpc-challenge。"""
        if not self.captcha_solver:
            return None
        try:
            q_str = "is_high=true"
            create_resp = http_json(
                "GET",
                f"{MYS_BBS_CREATE_VERIFY_URL}?{q_str}",
                headers=self._bbs_headers(stoken_cookie, body_str="", query_str=q_str),
            )
            if create_resp.get("retcode") != 0:
                logger.warning("createVerification 失败: %s", create_resp)
                return None
            cdata = create_resp.get("data") or {}
            gt = str(cdata.get("gt", "")).strip()
            challenge = str(cdata.get("challenge", "")).strip()
            if not gt or not challenge:
                return None

            solved = self.captcha_solver(gt, challenge, self.account_name)
            if not solved or not solved.get("geetest_validate"):
                return None

            v_body = json.dumps(
                {
                    "geetest_challenge": solved.get("geetest_challenge", challenge),
                    "geetest_seccode": solved.get("geetest_seccode", f"{solved['geetest_validate']}|jordan"),
                    "geetest_validate": solved["geetest_validate"],
                },
                separators=(",", ":"),
            )
            v_resp = http_json(
                "POST",
                MYS_BBS_VERIFY_URL,
                headers=self._bbs_headers(stoken_cookie, body_str=v_body, query_str=""),
                raw_body=v_body,
            )
            if v_resp.get("retcode") == 0:
                verified_ch = str((v_resp.get("data") or {}).get("challenge", "")).strip()
                return verified_ch or solved.get("geetest_challenge", challenge)
            logger.warning("verifyVerification 失败: %s", v_resp)
        except Exception as exc:
            logger.warning("1034 验证码流程异常: %s", exc)
        return None

    def run_bbs_signin(self) -> List[CheckinResult]:
        """执行米游社社区各版区打卡（获取米游币与版区经验）。"""
        if not self.bbs_signin_enabled or not self.bbs_forums:
            return []

        stoken_cookie = self._resolve_stoken_cookie()
        if not stoken_cookie:
            return [
                CheckinResult(
                    "米游社",
                    self.account_name,
                    "版区打卡",
                    "米游社社区",
                    "跳过",
                    "Cookie 缺少 stoken（版区打卡需要含 stoken 的凭据，游戏签到不受影响）",
                )
            ]

        results: List[CheckinResult] = []
        for forum_key in self.bbs_forums:
            forum = MYS_FORUMS.get(forum_key)
            if not forum:
                logger.warning("未知的米游社版区标识：%s，已跳过", forum_key)
                continue
            forum_name = forum["name"]
            gid = int(forum["gid"])
            body_str = json.dumps({"gids": gid}, separators=(",", ":"))

            time.sleep(random.uniform(1.8, 3.2))
            try:
                resp = http_json(
                    "POST",
                    MYS_BBS_SIGN_URL,
                    headers=self._bbs_headers(stoken_cookie, body_str=body_str),
                    raw_body=body_str,
                )
                retcode = resp.get("retcode")
                # 若触发 1034 风控且存在交互式验证码回调，弹出极验验证并携带 x-rpc-challenge 重试一次
                if retcode == 1034 and self.captcha_solver:
                    verified_challenge = self._solve_bbs_1034(stoken_cookie)
                    if verified_challenge:
                        time.sleep(random.uniform(0.6, 1.2))
                        resp = http_json(
                            "POST",
                            MYS_BBS_SIGN_URL,
                            headers=self._bbs_headers(
                                stoken_cookie,
                                body_str=body_str,
                                challenge=verified_challenge,
                            ),
                            raw_body=body_str,
                        )
                        retcode = resp.get("retcode")

                msg = str(resp.get("message", ""))
                data = resp.get("data") or {}
                if retcode == 0:
                    points = data.get("points", 0)
                    detail = f"版区打卡成功（+{points} 米游币）" if points else "版区打卡成功"
                    results.append(
                        CheckinResult(
                            "米游社",
                            self.account_name,
                            f"{forum_name}·版区打卡",
                            "米游社社区",
                            "成功",
                            detail,
                        )
                    )
                elif retcode == 1008 or "重复" in msg or "已签" in msg or "已打" in msg:
                    results.append(
                        CheckinResult(
                            "米游社",
                            self.account_name,
                            f"{forum_name}·版区打卡",
                            "米游社社区",
                            "已签到",
                            msg or "今日已完成版区打卡",
                        )
                    )
                elif retcode == 1034:
                    results.append(
                        CheckinResult(
                            "米游社",
                            self.account_name,
                            f"{forum_name}·版区打卡",
                            "米游社社区",
                            "风控/验证码",
                            "触发验证码风控 (1034) 已熔断后续版区；请关闭 VPN/代理或完成验证后重试",
                        )
                    )
                    break
                elif retcode == -100:
                    results.append(
                        CheckinResult(
                            "米游社",
                            self.account_name,
                            f"{forum_name}·版区打卡",
                            "米游社社区",
                            "失败",
                            "stoken 已失效，请重新获取含 stoken 的米游社凭据",
                        )
                    )
                    break
                else:
                    results.append(
                        CheckinResult(
                            "米游社",
                            self.account_name,
                            f"{forum_name}·版区打卡",
                            "米游社社区",
                            "失败",
                            f"retcode={retcode}, msg={msg or '未知错误'}",
                        )
                    )
            except Exception as exc:
                results.append(
                    CheckinResult(
                        "米游社",
                        self.account_name,
                        f"{forum_name}·版区打卡",
                        "米游社社区",
                        "失败",
                        str(exc),
                    )
                )
        return results

    def _base_headers(self, sign_game: Optional[str] = None, referer: str = "https://act.mihoyo.com/") -> Dict[str, str]:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 13; Mi 13 Build/TKQ1.220829.002; wv) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
                f"Chrome/116.0.0.0 Mobile Safari/537.36 miHoYoBBS/{self.app_version}"
            ),
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://act.mihoyo.com",
            "Referer": referer,
            "Cookie": self.cookie,
            "x-rpc-app_version": self.app_version,
            "x-rpc-client_type": "5",
            "x-rpc-device_id": self.device_id,
            "DS": self.generate_ds(),
        }
        if sign_game:
            headers["x-rpc-signgame"] = sign_game
        return headers

    def get_game_roles(self, game_biz: str) -> List[Dict[str, Any]]:
        """获取指定游戏绑定的角色列表。"""
        data = http_json(
            "GET",
            MYS_BINDING_URL,
            headers=self._base_headers(),
            params={"game_biz": game_biz},
        )
        retcode = data.get("retcode")
        if retcode != 0:
            raise RuntimeError(
                f"获取角色失败 (retcode={retcode}): {data.get('message', '未知错误')}"
            )
        return data.get("data", {}).get("list", []) or []

    def get_awards(self, api_base: str, act_id: str, sign_game: str) -> List[Dict[str, Any]]:
        """获取当月签到奖励列表（用于展示今日奖励名称）。"""
        try:
            data = http_json(
                "GET",
                f"{api_base}/home",
                headers=self._base_headers(sign_game=sign_game),
                params={"act_id": act_id},
            )
            if data.get("retcode") == 0:
                return data.get("data", {}).get("awards", []) or []
        except Exception as exc:
            logger.debug("获取奖励列表失败（不影响签到）: %s", exc)
        return []

    def get_sign_info(
        self, api_base: str, act_id: str, sign_game: str, region: str, uid: str
    ) -> Dict[str, Any]:
        """查询角色当前签到状态。"""
        data = http_json(
            "GET",
            f"{api_base}/info",
            headers=self._base_headers(sign_game=sign_game),
            params={"act_id": act_id, "region": region, "uid": uid},
        )
        if data.get("retcode") != 0:
            raise RuntimeError(
                f"查询签到状态失败 (retcode={data.get('retcode')}): {data.get('message')}"
            )
        return data.get("data", {}) or {}

    def do_sign(
        self, api_base: str, act_id: str, sign_game: str, region: str, uid: str
    ) -> Dict[str, Any]:
        """执行签到请求。"""
        return http_json(
            "POST",
            f"{api_base}/sign",
            headers=self._base_headers(sign_game=sign_game),
            json_body={"act_id": act_id, "region": region, "uid": uid},
        )

    def _refresh_web_cookie_from_stoken(self) -> bool:
        """若当前 Cookie 含 stoken，尝试通过新 exchange 接口刷新 cookie_token_v2 与 ltoken_v2。"""
        jar = self._parse_cookie()
        uid = (
            jar.get("stuid")
            or jar.get("account_id_v2")
            or jar.get("account_id")
            or jar.get("ltuid_v2")
            or jar.get("ltuid")
            or ""
        )
        stoken = jar.get("stoken") or jar.get("stoken_v2") or ""
        mid = jar.get("mid") or jar.get("account_mid_v2") or jar.get("ltmid_v2") or ""
        if not uid or not stoken:
            return False
        cookie_token, ltoken = exchange_stoken_for_web_tokens(uid, mid, stoken, self.device_id)
        if not cookie_token:
            return False
        jar.pop("cookie_token", None)
        jar["account_id_v2"] = uid
        jar["ltuid_v2"] = uid
        jar["cookie_token_v2"] = cookie_token
        if mid:
            jar["account_mid_v2"] = mid
            jar["ltmid_v2"] = mid
        if ltoken:
            jar["ltoken_v2"] = ltoken
        self.cookie = "; ".join(f"{k}={v}" for k, v in jar.items() if v)
        logger.info("[米游社][%s] 已通过 stoken 自动刷新 cookie_token_v2", self.account_name)
        return True

    def run(self) -> List[CheckinResult]:
        results: List[CheckinResult] = []
        jar = self._parse_cookie()
        refreshed_once = False
        if not jar.get("cookie_token_v2") and not jar.get("cookie_token") and (jar.get("stoken") or jar.get("stoken_v2")):
            refreshed_once = self._refresh_web_cookie_from_stoken()

        for game_key in self.enabled_games:
            cfg = MYS_GAMES.get(game_key)
            if not cfg:
                logger.warning("未知的米游社游戏标识：%s，已跳过", game_key)
                continue

            game_name = cfg["name"]
            act_id = self.act_id_overrides.get(game_key, cfg["act_id"])
            api_base = cfg["api_base"]
            sign_game = cfg["sign_game"]

            try:
                roles = self.get_game_roles(cfg["game_biz"])
            except Exception as exc:
                if (not refreshed_once) and ("retcode=-100" in str(exc)) and self._refresh_web_cookie_from_stoken():
                    refreshed_once = True
                    try:
                        roles = self.get_game_roles(cfg["game_biz"])
                    except Exception as exc2:
                        results.append(
                            CheckinResult("米游社", self.account_name, game_name, "-", "失败", str(exc2))
                        )
                        continue
                else:
                    results.append(
                        CheckinResult("米游社", self.account_name, game_name, "-", "失败", str(exc))
                    )
                    continue

            if not roles:
                logger.info("[米游社][%s] 未绑定 %s 角色，跳过", self.account_name, game_name)
                continue

            awards = self.get_awards(api_base, act_id, sign_game)

            for role in roles:
                uid = str(role.get("game_uid", ""))
                nickname = role.get("nickname", "未知角色")
                region = role.get("region", "")
                region_name = role.get("region_name", region)
                role_label = f"{nickname} / {region_name} / {mask_uid(uid)}"

                try:
                    try:
                        info = self.get_sign_info(api_base, act_id, sign_game, region, uid)
                    except Exception as info_exc:
                        if (not refreshed_once) and ("retcode=-100" in str(info_exc)) and self._refresh_web_cookie_from_stoken():
                            refreshed_once = True
                            info = self.get_sign_info(api_base, act_id, sign_game, region, uid)
                        else:
                            raise
                    total_days = int(info.get("total_sign_day", 0))
                    is_signed = bool(info.get("is_sign", False))

                    if is_signed:
                        award_desc = self._format_award(awards, total_days - 1)
                        results.append(
                            CheckinResult(
                                "米游社",
                                self.account_name,
                                game_name,
                                role_label,
                                "已签到",
                                f"本月累计签到 {total_days} 天{award_desc}",
                            )
                        )
                        continue

                    # 轻微随机延迟，降低风控概率
                    time.sleep(random.uniform(1.0, 2.5))
                    resp = self.do_sign(api_base, act_id, sign_game, region, uid)
                    retcode = resp.get("retcode")
                    if retcode == -100 and (not refreshed_once) and self._refresh_web_cookie_from_stoken():
                        refreshed_once = True
                        time.sleep(random.uniform(0.6, 1.2))
                        resp = self.do_sign(api_base, act_id, sign_game, region, uid)
                        retcode = resp.get("retcode")
                    resp_data = resp.get("data") or {}

                    if retcode == -5003:
                        results.append(
                            CheckinResult(
                                "米游社",
                                self.account_name,
                                game_name,
                                role_label,
                                "已签到",
                                "今日已完成签到",
                            )
                        )
                    elif retcode == 0:
                        risk_code = resp_data.get("risk_code", 0)
                        is_risk = resp_data.get("is_risk", False)
                        if is_risk or (risk_code and int(risk_code) != 0):
                            results.append(
                                CheckinResult(
                                    "米游社",
                                    self.account_name,
                                    game_name,
                                    role_label,
                                    "风控/验证码",
                                    f"触发极验验证码 (risk_code={risk_code})，请手动在米游社 App 签到一次解除",
                                )
                            )
                        else:
                            new_days = total_days + 1
                            award_desc = self._format_award(awards, new_days - 1)
                            results.append(
                                CheckinResult(
                                    "米游社",
                                    self.account_name,
                                    game_name,
                                    role_label,
                                    "成功",
                                    f"本月累计签到 {new_days} 天{award_desc}",
                                )
                            )
                    else:
                        results.append(
                            CheckinResult(
                                "米游社",
                                self.account_name,
                                game_name,
                                role_label,
                                "失败",
                                f"retcode={retcode}, msg={resp.get('message', '未知错误')}",
                            )
                        )
                except Exception as exc:
                    results.append(
                        CheckinResult(
                            "米游社", self.account_name, game_name, role_label, "失败", str(exc)
                        )
                    )

        if self.bbs_signin_enabled:
            results.extend(self.run_bbs_signin())

        return results

    @staticmethod
    def _format_award(awards: List[Dict[str, Any]], index: int) -> str:
        if 0 <= index < len(awards):
            item = awards[index]
            name = item.get("name", "")
            cnt = item.get("cnt", "")
            if name:
                return f"，今日奖励：{name} x{cnt}"
        return ""


# =============================================================================
# 森空岛 (Skland) 签到模块
# =============================================================================

class SklandClient:
    """森空岛自动签到客户端（支持明日方舟 & 明日方舟：终末地）。"""

    BASE_HEADERS = {
        "User-Agent": "Skland/1.21.0 (com.hypergryph.skland; build:102100065; Android 33; ) Okhttp/4.11.0",
        "Accept-Encoding": "gzip",
        "Connection": "close",
    }

    def __init__(
        self,
        token: str,
        account_name: str = "默认账号",
        enabled_games: Optional[List[str]] = None,
        score_checkin_enabled: bool = True,
    ) -> None:
        self.token = self._extract_token(token)
        self.account_name = account_name
        # 可选: ["arknights", "endfield"]，为空表示全部
        self.enabled_games = enabled_games or ["arknights", "endfield"]
        self.score_checkin_enabled = bool(score_checkin_enabled)
        self.cred: str = ""
        self.sign_token: str = ""
        self.did: str = str(uuid.uuid4())

    @staticmethod
    def _extract_token(raw: str) -> str:
        """兼容用户直接粘贴网页返回的完整 JSON 或纯 content token 字符串。"""
        text = raw.strip()
        if text.startswith("{"):
            try:
                obj = json.loads(text)
                content = obj.get("data", {}).get("content")
                if content:
                    return str(content).strip()
            except Exception:
                pass
        return text

    @staticmethod
    def generate_signature(
        sign_token: str,
        path: str,
        body_or_query: str,
        platform: str = "1",
        vname: str = "1.0.0",
        did: str = "",
        timestamp_offset: int = -2,
    ) -> Tuple[str, Dict[str, str]]:
        """
        计算森空岛请求签名：
        1. header_ca = {"platform": ..., "timestamp": ..., "dId": ..., "vName": ...}
        2. raw = path + body_or_query + timestamp + compact_json(header_ca)
        3. sign = md5(hmac_sha256(sign_token, raw).hexdigest())
        """
        ts = str(int(time.time()) + timestamp_offset)
        header_ca = {
            "platform": platform,
            "timestamp": ts,
            "dId": did,
            "vName": vname,
        }
        header_ca_str = json.dumps(header_ca, separators=(",", ":"))
        raw = f"{path}{body_or_query}{ts}{header_ca_str}"
        hmac_hex = hmac.new(
            sign_token.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        sign = md5_hex(hmac_hex)
        return sign, header_ca

    def _signed_headers(
        self,
        url: str,
        method: str,
        body_str: str = "",
        platform: str = "1",
        did: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, str]:
        parsed = urllib.parse.urlparse(url)
        payload = parsed.query if method.upper() == "GET" else body_str
        sign, header_ca = self.generate_signature(
            sign_token=self.sign_token,
            path=parsed.path,
            body_or_query=payload,
            platform=platform,
            did=self.did if did is None else did,
        )
        headers = {
            "User-Agent": self.BASE_HEADERS["User-Agent"],
            "cred": self.cred,
            "sign": sign,
            **header_ca,
        }
        if extra_headers:
            headers.update(extra_headers)
        return headers

    def authenticate(self) -> None:
        """两步鉴权：鹰角通行证 Token -> OAuth2 Grant Code -> cred + sign_token。"""
        grant_resp = http_json(
            "POST",
            SKLAND_OAUTH_GRANT_URL,
            headers={"User-Agent": self.BASE_HEADERS["User-Agent"]},
            json_body={
                "appCode": SKLAND_APP_CODE,
                "token": self.token,
                "type": 0,
            },
        )
        if grant_resp.get("status") != 0:
            raise RuntimeError(
                f"获取 OAuth2 授权码失败: {grant_resp.get('msg') or grant_resp}"
            )
        grant_code = grant_resp["data"]["code"]

        cred_resp = http_json(
            "POST",
            SKLAND_CRED_URL,
            headers={
                "User-Agent": self.BASE_HEADERS["User-Agent"],
                "dId": self.did,
                "platform": "1",
                "vName": "1.0.0",
            },
            json_body={"code": grant_code, "kind": 1},
        )
        if cred_resp.get("code") != 0:
            raise RuntimeError(
                f"换取森空岛 cred 失败: {cred_resp.get('message') or cred_resp}"
            )
        self.cred = cred_resp["data"]["cred"]
        self.sign_token = cred_resp["data"]["token"]

    def get_bindings(self) -> List[Dict[str, Any]]:
        """获取森空岛绑定的游戏及角色列表。"""
        headers = self._signed_headers(SKLAND_BINDING_URL, "GET")
        resp = http_json("GET", SKLAND_BINDING_URL, headers=headers)
        if resp.get("code") != 0:
            raise RuntimeError(
                f"获取绑定角色失败: {resp.get('message') or resp}"
            )
        return resp.get("data", {}).get("list", []) or []

    def _sign_arknights(self, character: Dict[str, Any]) -> CheckinResult:
        uid = str(character.get("uid", ""))
        nickname = character.get("nickName") or character.get("nickname") or "博士"
        channel = character.get("channelName", "官服")
        game_id = str(character.get("channelMasterId") or character.get("gameId") or "1")
        role_label = f"{nickname} / {channel} / {mask_uid(uid)}"

        body_obj = {"gameId": game_id, "uid": uid}
        body_str = json.dumps(body_obj, separators=(",", ":"))
        headers = self._signed_headers(SKLAND_ARKNIGHTS_SIGN_URL, "POST", body_str=body_str)
        resp = http_json(
            "POST", SKLAND_ARKNIGHTS_SIGN_URL, headers=headers, raw_body=body_str
        )

        code = resp.get("code")
        msg = resp.get("message", "")
        if code == 0:
            awards = resp.get("data", {}).get("awards", []) or []
            award_items = []
            for a in awards:
                res = a.get("resource") or {}
                name = res.get("name", "未知奖励")
                count = a.get("count", 1)
                award_items.append(f"{name} x{count}")
            detail = "获得奖励：" + "、".join(award_items) if award_items else "签到成功"
            return CheckinResult("森空岛", self.account_name, "明日方舟", role_label, "成功", detail)
        if "重复" in msg or "已签到" in msg:
            return CheckinResult(
                "森空岛", self.account_name, "明日方舟", role_label, "已签到", msg or "今日已完成签到"
            )
        return CheckinResult(
            "森空岛", self.account_name, "明日方舟", role_label, "失败", f"code={code}, msg={msg}"
        )

    def _sign_endfield(self, character: Dict[str, Any]) -> CheckinResult:
        """明日方舟：终末地签到（使用 platform=3 及 sk-game-role Header）。"""
        role_id = str(character.get("roleId") or character.get("uid") or "")
        server_id = str(character.get("serverId") or character.get("channelMasterId") or "1")
        nickname = character.get("nickName") or character.get("nickname") or "管理员"
        server_name = character.get("serverName") or character.get("channelName") or "官服"
        role_label = f"{nickname} / {server_name} / {mask_uid(role_id)}"

        headers = self._signed_headers(
            SKLAND_ENDFIELD_SIGN_URL,
            "POST",
            body_str="",
            platform="3",
            did="",
            extra_headers={"sk-game-role": f"3_{role_id}_{server_id}"},
        )
        resp = http_json("POST", SKLAND_ENDFIELD_SIGN_URL, headers=headers, raw_body="")

        code = resp.get("code")
        msg = resp.get("message", "")
        if code == 0:
            awards = resp.get("data", {}).get("awardIds", []) or resp.get("data", {}).get("awards", [])
            detail = f"签到成功（领取 {len(awards)} 项奖励）" if awards else "签到成功"
            return CheckinResult("森空岛", self.account_name, "明日方舟：终末地", role_label, "成功", detail)
        if "重复" in msg or "已签到" in msg:
            return CheckinResult(
                "森空岛",
                self.account_name,
                "明日方舟：终末地",
                role_label,
                "已签到",
                msg or "今日已完成签到",
            )
        return CheckinResult(
            "森空岛", self.account_name, "明日方舟：终末地", role_label, "失败", f"code={code}, msg={msg}"
        )

    def _score_checkin(self, game_key: str) -> Optional[CheckinResult]:
        """森空岛登岛检票（平台社区积分签到，与游戏角色签到独立）。"""
        info = SKLAND_SCORE_GAMES.get(game_key)
        if not info:
            return None
        game_id = info["game_id"]
        game_name = info["name"]
        body_str = json.dumps({"gameId": game_id}, separators=(",", ":"))
        headers = self._signed_headers(
            SKLAND_SCORE_CHECKIN_URL, "POST", body_str=body_str, platform="1"
        )
        resp = http_json(
            "POST", SKLAND_SCORE_CHECKIN_URL, headers=headers, raw_body=body_str
        )
        code = resp.get("code")
        msg = str(resp.get("message", ""))
        data = resp.get("data") or {}
        if code == 0:
            score = data.get("score") or data.get("point") or data.get("points")
            detail = f"登岛检票成功（+{score} 积分）" if score else "登岛检票成功"
            return CheckinResult(
                "森空岛", self.account_name, f"{game_name}·登岛检票", "森空岛社区", "成功", detail
            )
        if "重复" in msg or "已签到" in msg or "已经" in msg or "检票" in msg:
            return CheckinResult(
                "森空岛",
                self.account_name,
                f"{game_name}·登岛检票",
                "森空岛社区",
                "已签到",
                msg or "今日已完成登岛检票",
            )
        return CheckinResult(
            "森空岛",
            self.account_name,
            f"{game_name}·登岛检票",
            "森空岛社区",
            "失败",
            f"code={code}, msg={msg}",
        )

    def run(self) -> List[CheckinResult]:
        results: List[CheckinResult] = []
        try:
            self.authenticate()
            bindings = self.get_bindings()
        except Exception as exc:
            return [CheckinResult("森空岛", self.account_name, "全部游戏", "-", "失败", str(exc))]

        for app in bindings:
            app_code = app.get("appCode", "")
            if app_code not in self.enabled_games:
                continue

            binding_list = app.get("bindingList", []) or []
            for item in binding_list:
                time.sleep(random.uniform(0.8, 1.8))
                try:
                    if app_code == "arknights":
                        results.append(self._sign_arknights(item))
                    elif app_code == "endfield":
                        # 终末地角色可能嵌套在 roles 列表中，也可能直接在 item 中
                        sub_roles = item.get("roles") or [item]
                        for r in sub_roles:
                            results.append(self._sign_endfield(r))
                except Exception as exc:
                    results.append(
                        CheckinResult(
                            "森空岛", self.account_name, app_code, "-", "失败", str(exc)
                        )
                    )

        if self.score_checkin_enabled:
            for game_key in self.enabled_games:
                if game_key not in SKLAND_SCORE_GAMES:
                    continue
                time.sleep(random.uniform(0.6, 1.4))
                try:
                    res = self._score_checkin(game_key)
                    if res:
                        results.append(res)
                except Exception as exc:
                    gname = SKLAND_SCORE_GAMES[game_key]["name"]
                    results.append(
                        CheckinResult(
                            "森空岛",
                            self.account_name,
                            f"{gname}·登岛检票",
                            "森空岛社区",
                            "失败",
                            str(exc),
                        )
                    )

        if not results:
            results.append(
                CheckinResult(
                    "森空岛",
                    self.account_name,
                    "全部游戏",
                    "-",
                    "失败",
                    "未找到匹配的绑定游戏角色，请确认账号已在森空岛绑定角色",
                )
            )
        return results


# =============================================================================
# 推送通知模块（可选）
# =============================================================================

def send_notification(notify_cfg: Dict[str, Any], title: str, content: str) -> None:
    """支持常见推送渠道（Bark / PushPlus / Server酱 / 飞书 / 钉钉 / 企业微信 / Discord）。"""
    if not notify_cfg:
        return

    # 1. Server酱 (sctapi.ftqq.com)
    sckey = notify_cfg.get("serverchan_key", "").strip()
    if sckey:
        try:
            http_json(
                "POST",
                f"https://sctapi.ftqq.com/{sckey}.send",
                json_body={"title": title, "desp": content},
            )
            logger.info("已发送 Server酱 推送通知")
        except Exception as exc:
            logger.warning("Server酱 推送失败: %s", exc)

    # 2. PushPlus
    pushplus_token = notify_cfg.get("pushplus_token", "").strip()
    if pushplus_token:
        try:
            http_json(
                "POST",
                "https://www.pushplus.plus/send",
                json_body={
                    "token": pushplus_token,
                    "title": title,
                    "content": content,
                    "template": "txt",
                },
            )
            logger.info("已发送 PushPlus 推送通知")
        except Exception as exc:
            logger.warning("PushPlus 推送失败: %s", exc)

    # 3. Bark
    bark_url = notify_cfg.get("bark_url", "").strip().rstrip("/")
    if bark_url:
        try:
            http_json(
                "POST",
                bark_url,
                json_body={"title": title, "body": content},
            )
            logger.info("已发送 Bark 推送通知")
        except Exception as exc:
            logger.warning("Bark 推送失败: %s", exc)

    # 4. 通用 Webhook（自动适配飞书 / 钉钉 / 企业微信 / Discord）
    webhook_url = notify_cfg.get("webhook_url", "").strip()
    if webhook_url:
        text_msg = f"{title}\n{content}"
        if "feishu.cn" in webhook_url or "larksuite.com" in webhook_url:
            payload = {"msg_type": "text", "content": {"text": text_msg}}
        elif "discord.com/api/webhooks" in webhook_url:
            payload = {"content": text_msg}
        else:
            # 兼容钉钉 & 企业微信
            payload = {"msgtype": "text", "text": {"content": text_msg}}
        try:
            http_json("POST", webhook_url, json_body=payload)
            logger.info("已发送 Webhook 推送通知")
        except Exception as exc:
            logger.warning("Webhook 推送失败: %s", exc)


# =============================================================================
# 配置加载与模板生成
# =============================================================================

CONFIG_TEMPLATE: Dict[str, Any] = {
    "mihoyo": {
        "enabled": True,
        "games": ["genshin", "starrail", "zzz", "bh3", "nxx"],
        "bbs_signin_enabled": True,
        "bbs_forums": ["genshin", "starrail", "zzz", "bh3", "nxx", "dby"],
        "act_id_overrides": {},
        "accounts": [
            {
                "name": "米游社主号",
                "cookie": "在此粘贴你的米游社 Cookie（游戏签到需 cookie_token_v2，版区打卡另需 stoken）",
            }
        ],
    },
    "skland": {
        "enabled": True,
        "games": ["arknights", "endfield"],
        "score_checkin_enabled": True,
        "accounts": [
            {
                "name": "森空岛主号",
                "token": "在此粘贴鹰角通行证 token（或直接粘贴 /account/info/hg 页面完整 JSON）",
            }
        ],
    },
    "notify": {
        "serverchan_key": "",
        "pushplus_token": "",
        "bark_url": "",
        "webhook_url": "",
    },
}


def load_config(config_path: Path) -> Dict[str, Any]:
    """加载配置文件，并支持通过环境变量覆盖或补充账号（适合 GitHub Actions / 青龙面板）。"""
    cfg: Dict[str, Any] = {
        "mihoyo": {
            "enabled": True,
            "games": list(MYS_GAMES.keys()),
            "bbs_signin_enabled": True,
            "bbs_forums": ["genshin", "starrail", "zzz", "bh3", "nxx", "dby"],
            "accounts": [],
        },
        "skland": {
            "enabled": True,
            "games": ["arknights", "endfield"],
            "score_checkin_enabled": True,
            "accounts": [],
        },
        "notify": {},
    }

    if config_path.exists():
        with config_path.open("r", encoding="utf-8") as f:
            file_cfg = json.load(f)
        for section in ("mihoyo", "skland", "notify"):
            if section in file_cfg and isinstance(file_cfg[section], dict):
                cfg[section].update(file_cfg[section])

    # 环境变量补充：MYS_COOKIES（多个账号用 # 或换行分隔）
    env_mys = os.getenv("MYS_COOKIES", "").strip()
    if env_mys:
        cookies = [c.strip() for c in env_mys.replace("\n", "#").split("#") if c.strip()]
        cfg["mihoyo"]["accounts"] = [
            {"name": f"环境变量账号{i}", "cookie": c} for i, c in enumerate(cookies, 1)
        ]

    # 环境变量补充：SKLAND_TOKENS（多个账号用逗号、# 或换行分隔）
    env_skland = os.getenv("SKLAND_TOKENS", "").strip()
    if env_skland:
        tokens = [
            t.strip()
            for t in env_skland.replace("\n", ",").replace("#", ",").split(",")
            if t.strip()
        ]
        cfg["skland"]["accounts"] = [
            {"name": f"环境变量账号{i}", "token": t} for i, t in enumerate(tokens, 1)
        ]

    # 通知环境变量
    for env_key, cfg_key in (
        ("SERVERCHAN_KEY", "serverchan_key"),
        ("PUSHPLUS_TOKEN", "pushplus_token"),
        ("BARK_URL", "bark_url"),
        ("WEBHOOK_URL", "webhook_url"),
    ):
        val = os.getenv(env_key, "").strip()
        if val:
            cfg["notify"][cfg_key] = val

    return cfg


def is_placeholder(value: str) -> bool:
    return (not value.strip()) or ("在此粘贴" in value)


# =============================================================================
# 主入口
# =============================================================================

def main() -> int:
    parser = argparse.ArgumentParser(description="米游社 & 森空岛自动签到程序")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.json"),
        help="配置文件路径（默认：当前目录下的 config.json）",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="在指定路径生成 config.json 配置模板并退出",
    )
    parser.add_argument(
        "--only",
        choices=["all", "mys", "skland"],
        default="all",
        help="仅执行指定平台的签到（默认：all）",
    )
    args = parser.parse_args()

    if args.init:
        if args.config.exists():
            logger.warning("配置文件已存在：%s（未覆盖）", args.config)
            return 1
        args.config.write_text(
            json.dumps(CONFIG_TEMPLATE, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("已生成配置模板：%s，请填入 Cookie / Token 后运行。", args.config)
        return 0

    cfg = load_config(args.config)
    all_results: List[CheckinResult] = []

    # 1. 米游社签到
    if args.only in ("all", "mys") and cfg["mihoyo"].get("enabled", True):
        mys_accounts = [
            acc
            for acc in cfg["mihoyo"].get("accounts", [])
            if not is_placeholder(acc.get("cookie", ""))
        ]
        if not mys_accounts:
            logger.info("未配置有效的米游社账号，跳过米游社签到。")
        for acc in mys_accounts:
            name = acc.get("name", "未命名账号")
            logger.info("开始执行米游社签到：%s", name)
            client = MiyousheClient(
                cookie=acc["cookie"],
                account_name=name,
                enabled_games=cfg["mihoyo"].get("games"),
                act_id_overrides=cfg["mihoyo"].get("act_id_overrides"),
                bbs_signin_enabled=cfg["mihoyo"].get("bbs_signin_enabled", True),
                bbs_forums=cfg["mihoyo"].get("bbs_forums"),
            )
            all_results.extend(client.run())

    # 2. 森空岛签到
    if args.only in ("all", "skland") and cfg["skland"].get("enabled", True):
        skland_accounts = [
            acc
            for acc in cfg["skland"].get("accounts", [])
            if not is_placeholder(acc.get("token", ""))
        ]
        if not skland_accounts:
            logger.info("未配置有效的森空岛账号，跳过森空岛签到。")
        for acc in skland_accounts:
            name = acc.get("name", "未命名账号")
            logger.info("开始执行森空岛签到：%s", name)
            client = SklandClient(
                token=acc["token"],
                account_name=name,
                enabled_games=cfg["skland"].get("games"),
                score_checkin_enabled=cfg["skland"].get("score_checkin_enabled", True),
            )
            all_results.extend(client.run())

    # 3. 汇总输出与推送
    if not all_results:
        logger.warning(
            "未执行任何签到任务。请先运行 `python3 auto_checkin.py --init` 生成配置，或设置环境变量 MYS_COOKIES / SKLAND_TOKENS。"
        )
        return 1

    summary_lines = [r.format_line() for r in all_results]
    report = "\n".join(summary_lines)
    logger.info("========== 签到结果汇总 ==========\n%s", report)

    success_cnt = sum(1 for r in all_results if r.status in ("成功", "已签到"))
    skip_cnt = sum(1 for r in all_results if r.status == "跳过")
    fail_cnt = len(all_results) - success_cnt - skip_cnt
    title = f"每日签到完成：成功/已签 {success_cnt}，异常 {fail_cnt}" + (f"，跳过 {skip_cnt}" if skip_cnt else "")
    send_notification(cfg.get("notify", {}), title, report)

    return 0 if fail_cnt == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
