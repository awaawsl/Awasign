#!/usr/bin/env python3
"""
AwaSign Mobile · 手机端独立轻量应用（PWA + 零依赖纯 Python 后端）
===================================================================
- 100% Python 标准库零依赖，直接在 Android (Termux / Pydroid 3) 或 iOS (a-Shell) 运行
- 也支持在电脑端加 --lan 启动，手机浏览器打开并「添加到主屏幕」即可像原生 App 一样全屏使用
- 与 Windows 桌面版 AwaSign 100% 共用 config.json 格式，支持一键导出/导入/合并账号配置
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import platform
import socket
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

import auto_checkin as core

APP_VERSION = "1.3.10-mobile"
APP_DIR = Path(__file__).resolve().parent
CONFIG_FILE = APP_DIR / "config.json"
ICON_FILE = APP_DIR / "app_icon.png"

FALLBACK_SVG_ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0%" stop-color="#4285f4"/><stop offset="50%" stop-color="#9b72cb"/>'
    '<stop offset="100%" stop-color="#d96570"/></linearGradient></defs>'
    '<rect width="128" height="128" rx="28" fill="#131314"/>'
    '<path d="M64 18 C67 48 80 61 110 64 C80 67 67 80 64 110 C61 80 48 67 18 64 C48 61 61 48 64 18 Z" fill="url(#g)"/>'
    '</svg>'
).encode("utf-8")


def load_config() -> Dict[str, Any]:
    cfg = copy.deepcopy(core.CONFIG_TEMPLATE)
    cfg["mihoyo"]["accounts"] = []
    cfg["skland"]["accounts"] = []
    cfg["ui"] = {
        "language": "zh-CN",
        "nickname": "旅人",
        "width": 1120,
        "height": 740,
        "scale": 100,
        "theme": "dark",
        "auto_checkin_on_start": False,
    }
    if CONFIG_FILE.exists():
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))
            for sec in ("mihoyo", "skland", "notify", "ui"):
                if isinstance(raw.get(sec), dict):
                    cfg[sec].update(raw[sec])
        except Exception:
            pass
    return cfg


def save_config(cfg: Dict[str, Any]) -> None:
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def _parse_cookie_str(cookie_str: str) -> Dict[str, str]:
    res: Dict[str, str] = {}
    cleaned = cookie_str.strip()
    if cleaned.lower().startswith("cookie:"):
        cleaned = cleaned.split(":", 1)[1].strip()
    for part in cleaned.split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            k, v = k.strip(), v.strip()
            if k and v:
                res[k] = v
    return res


def _get_mihoyo_uid(cookie_map: Dict[str, str]) -> str:
    for k in ("account_id_v2", "account_id", "ltuid_v2", "ltuid", "stuid"):
        val = (cookie_map.get(k) or "").strip()
        if val:
            return val
    return ""


def merge_or_replace_config(incoming: Any, mode: str = "replace") -> Dict[str, Any]:
    if not isinstance(incoming, dict):
        return {"ok": False, "message": "配置文件必须是 JSON 对象格式"}
    if not any(isinstance(incoming.get(k), dict) for k in ("mihoyo", "skland", "notify", "ui")):
        return {"ok": False, "message": "未找到有效的 AwaSign 配置项（mihoyo / skland / notify / ui）"}

    if mode == "merge":
        cfg = load_config()
        added_mys, updated_mys, added_sk = 0, 0, 0
        existing_mys = cfg["mihoyo"].get("accounts", [])
        uid_to_acc = {}
        cookie_set = set()
        for acc in existing_mys:
            ck = str(acc.get("cookie", "")).strip()
            uid = _get_mihoyo_uid(_parse_cookie_str(ck))
            if uid:
                uid_to_acc[uid] = acc
            if ck:
                cookie_set.add(ck)

        for acc in (incoming.get("mihoyo") or {}).get("accounts", []) or []:
            if not isinstance(acc, dict):
                continue
            ck = str(acc.get("cookie", "")).strip()
            if not ck or core.is_placeholder(ck):
                continue
            uid = _get_mihoyo_uid(_parse_cookie_str(ck))
            if uid and uid in uid_to_acc:
                uid_to_acc[uid]["cookie"] = ck
                if acc.get("name"):
                    uid_to_acc[uid]["name"] = str(acc["name"])
                updated_mys += 1
            elif ck not in cookie_set:
                new_acc = {"name": str(acc.get("name") or (f"米游社_{uid[-4:]}" if uid else "米游社账号")), "cookie": ck}
                existing_mys.append(new_acc)
                if uid:
                    uid_to_acc[uid] = new_acc
                cookie_set.add(ck)
                added_mys += 1

        existing_sk = cfg["skland"].get("accounts", [])
        tok_set = {str(a.get("token", "")).strip() for a in existing_sk if str(a.get("token", "")).strip()}
        for acc in (incoming.get("skland") or {}).get("accounts", []) or []:
            if not isinstance(acc, dict):
                continue
            tok = str(acc.get("token", "")).strip()
            if not tok or core.is_placeholder(tok):
                continue
            if tok not in tok_set:
                existing_sk.append({"name": str(acc.get("name") or "森空岛账号"), "token": tok})
                tok_set.add(tok)
                added_sk += 1

        save_config(cfg)
        msg = f"合并完成：新增米游社 {added_mys} 个"
        if updated_mys:
            msg += f"（更新 {updated_mys} 个）"
        msg += f"，新增森空岛 {added_sk} 个"
        return {"ok": True, "config": cfg, "message": msg}

    cfg = copy.deepcopy(core.CONFIG_TEMPLATE)
    cfg["mihoyo"]["accounts"] = []
    cfg["skland"]["accounts"] = []
    cfg["ui"] = {
        "language": "zh-CN",
        "nickname": "旅人",
        "width": 1120,
        "height": 740,
        "scale": 100,
        "theme": "dark",
        "auto_checkin_on_start": False,
    }
    for sec in ("mihoyo", "skland", "notify", "ui"):
        if isinstance(incoming.get(sec), dict):
            cfg[sec].update(incoming[sec])
    if not isinstance(cfg["mihoyo"].get("accounts"), list):
        cfg["mihoyo"]["accounts"] = []
    if not isinstance(cfg["skland"].get("accounts"), list):
        cfg["skland"]["accounts"] = []
    save_config(cfg)
    return {
        "ok": True,
        "config": cfg,
        "message": f"导入成功（{len(cfg['mihoyo']['accounts'])} 个米游社、{len(cfg['skland']['accounts'])} 个森空岛）",
    }


class CheckinState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.running = False
        self.step = "就绪"
        self.summary = ""
        self.results: List[Dict[str, str]] = []
        self.logs: List[str] = []

    def start(self, target: str, cfg: Dict[str, Any]) -> bool:
        with self.lock:
            if self.running:
                return False
            self.running = True
            self.step = "正在初始化签到任务..."
            self.summary = ""
            self.results = []
            self.logs = [f"[{time.strftime('%H:%M:%S')}] 开始执行签到任务（模式：{target}）"]
        threading.Thread(target=self._worker, args=(target, cfg), daemon=True).start()
        return True

    def _log(self, msg: str) -> None:
        with self.lock:
            self.logs.append(f"[{time.strftime('%H:%M:%S')}] {msg}")

    def _worker(self, target: str, cfg: Dict[str, Any]) -> None:
        all_res: List[core.CheckinResult] = []
        try:
            if target in ("all", "mys") and cfg["mihoyo"].get("enabled", True):
                accs = [a for a in cfg["mihoyo"].get("accounts", []) if not core.is_placeholder(a.get("cookie", ""))]
                if not accs:
                    self._log("[米游社] 尚未配置有效账号，跳过")
                for acc in accs:
                    name = acc.get("name", "米游社账号")
                    with self.lock:
                        self.step = f"正在签到米游社：{name}..."
                    self._log(f"[米游社] 开始签到：{name}")
                    try:
                        res_list = core.MiyousheClient(
                            cookie=acc["cookie"],
                            account_name=name,
                            enabled_games=cfg["mihoyo"].get("games"),
                            act_id_overrides=cfg["mihoyo"].get("act_id_overrides"),
                            bbs_signin_enabled=cfg["mihoyo"].get("bbs_signin_enabled", True),
                            bbs_forums=cfg["mihoyo"].get("bbs_forums"),
                        ).run()
                    except Exception as exc:
                        res_list = [core.CheckinResult("米游社", name, "全部游戏", "-", "失败", f"执行异常: {exc}")]
                    for r in res_list:
                        all_res.append(r)
                        self._log(r.format_line())

            if target in ("all", "skland") and cfg["skland"].get("enabled", True):
                accs = [a for a in cfg["skland"].get("accounts", []) if not core.is_placeholder(a.get("token", ""))]
                if not accs:
                    self._log("[森空岛] 尚未配置有效账号，跳过")
                for acc in accs:
                    name = acc.get("name", "森空岛账号")
                    with self.lock:
                        self.step = f"正在签到森空岛：{name}..."
                    self._log(f"[森空岛] 开始签到：{name}")
                    try:
                        res_list = core.SklandClient(
                            token=acc["token"],
                            account_name=name,
                            enabled_games=cfg["skland"].get("games"),
                            score_checkin_enabled=cfg["skland"].get("score_checkin_enabled", True),
                        ).run()
                    except Exception as exc:
                        res_list = [core.CheckinResult("森空岛", name, "全部游戏", "-", "失败", f"执行异常: {exc}")]
                    for r in res_list:
                        all_res.append(r)
                        self._log(r.format_line())

            if all_res:
                ok_cnt = sum(1 for r in all_res if r.status in ("成功", "已签到"))
                skip_cnt = sum(1 for r in all_res if r.status == "跳过")
                fail_cnt = len(all_res) - ok_cnt - skip_cnt
                title = f"签到完成：成功/已签 {ok_cnt} 项，异常 {fail_cnt} 项" + (f"，跳过 {skip_cnt} 项" if skip_cnt else "")
                body = "\n".join(r.format_line() for r in all_res)
                st_map = {"成功": "ok", "已签到": "already", "跳过": "skipped"}
                with self.lock:
                    self.summary = title
                    self.results = [
                        {
                            "platform": r.platform,
                            "game": r.game_name,
                            "account": f"{r.account_name}({r.role_info})" if r.role_info and r.role_info != "-" else r.account_name,
                            "status": st_map.get(r.status, "failed"),
                            "detail": r.detail,
                        }
                        for r in all_res
                    ]
                try:
                    core.send_notifications(cfg.get("notify", {}), title, body)
                except Exception as exc:
                    self._log(f"[推送] 发送通知失败：{exc}")
            else:
                with self.lock:
                    self.summary = "未检测到有效账号，请先在「账号」页添加"
        finally:
            with self.lock:
                self.running = False
                self.step = "签到完成"

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "running": self.running,
                "step": self.step,
                "summary": self.summary,
                "results": list(self.results),
                "logs": list(self.logs),
            }


STATE = CheckinState()


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


MANIFEST_JSON = {
    "name": "AwaSign · 米游社 & 森空岛签到",
    "short_name": "AwaSign",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#131314",
    "theme_color": "#131314",
    "orientation": "portrait",
    "icons": [
        {"src": "/icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}
    ],
}

MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="AwaSign">
<meta name="theme-color" content="#131314">
<title>AwaSign · 手机端签到助手</title>
<link rel="manifest" href="/manifest.json">
<link rel="icon" type="image/png" href="/icon.png">
<link rel="apple-touch-icon" href="/icon.png">
<style>
:root {
  --bg: #131314;
  --surface: #1e1f20;
  --surface-2: #282a2c;
  --border: rgba(255,255,255,0.09);
  --text: #e3e3e3;
  --muted: #9aa0a6;
  --accent: #8ab4f8;
  --grad: linear-gradient(135deg, #4285f4, #9b72cb, #d96570);
  --ok: #34d399;
  --warn: #fbbf24;
  --err: #f87171;
  --nav-h: 66px;
}
html[data-theme="light"] {
  --bg: #f6f8fc;
  --surface: #ffffff;
  --surface-2: #eef2f7;
  --border: rgba(15,23,42,0.09);
  --text: #1f2937;
  --muted: #64748b;
  --accent: #2563eb;
}
* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
html, body {
  margin: 0; padding: 0;
  background: var(--bg); color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "HarmonyOS Sans SC", "Microsoft YaHei", sans-serif;
  min-height: 100dvh;
  overscroll-behavior-y: none;
}

/* Splash */
#splash {
  position: fixed; inset: 0; z-index: 999;
  background: var(--bg);
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px;
  transition: opacity .45s ease, visibility .45s ease;
}
#splash.hide { opacity: 0; visibility: hidden; pointer-events: none; }
.spark {
  width: 64px; height: 64px;
  animation: spinPop 1.4s cubic-bezier(.22,1,.36,1) forwards;
  filter: drop-shadow(0 0 24px rgba(138,180,248,.45));
}
@keyframes spinPop {
  0% { transform: scale(.4) rotate(-90deg); opacity: 0; }
  60% { transform: scale(1.08) rotate(12deg); opacity: 1; }
  100% { transform: scale(1) rotate(0); opacity: 1; }
}
.splash-title {
  font-size: 24px; font-weight: 700; letter-spacing: .5px;
  background: var(--grad); -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}

/* App Shell */
.shell {
  max-width: 540px;
  margin: 0 auto;
  min-height: 100dvh;
  padding-top: calc(env(safe-area-inset-top, 0px) + 12px);
  padding-bottom: calc(var(--nav-h) + env(safe-area-inset-bottom, 0px) + 20px);
  padding-left: 16px;
  padding-right: 16px;
}

/* Top Bar */
.topbar {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 16px;
}
.brand { display: flex; align-items: center; gap: 10px; }
.brand img {
  width: 34px; height: 34px; border-radius: 10px;
  border: 1px solid var(--border); object-fit: cover;
}
.brand-name { font-size: 18px; font-weight: 700; letter-spacing: .2px; }
.status-pill {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12px; padding: 6px 12px; border-radius: 999px;
  background: var(--surface); border: 1px solid var(--border); color: var(--muted);
}
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--ok); }
.dot.busy { background: var(--warn); animation: pulse 1s infinite; }
@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.35} }

/* Pages */
.page { display: none; animation: fadeIn .22s ease; }
.page.active { display: block; }
@keyframes fadeIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }

/* Hero */
.hero {
  margin: 6px 0 18px;
}
.hero h1 {
  margin: 0 0 6px;
  font-size: 26px; font-weight: 700; line-height: 1.25;
  background: var(--grad); -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.hero p { margin: 0; font-size: 13px; color: var(--muted); }

/* Action Cards */
.action-primary {
  width: 100%; border: none; text-align: left; cursor: pointer;
  padding: 20px; border-radius: 20px; margin-bottom: 12px;
  background: linear-gradient(135deg, rgba(66,133,244,.22), rgba(155,114,203,.18), rgba(217,101,112,.14));
  border: 1px solid rgba(138,180,248,.32);
  color: var(--text);
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  transition: transform .12s ease;
}
.action-primary:active { transform: scale(.985); }
.action-primary:disabled, .action-sub:disabled { opacity: .55; }
.action-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 16px; }
.action-sub {
  border: 1px solid var(--border); border-radius: 16px;
  background: var(--surface); color: var(--text);
  padding: 14px; text-align: left; cursor: pointer;
  transition: transform .12s ease;
}
.action-sub:active { transform: scale(.98); }
.act-t { font-size: 15px; font-weight: 600; margin-bottom: 4px; }
.act-d { font-size: 12px; color: var(--muted); line-height: 1.45; }

/* Card / Panel */
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 18px;
  padding: 16px;
  margin-bottom: 14px;
}
.card-head {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  margin-bottom: 12px;
}
.card-title { font-size: 15px; font-weight: 600; }
.card-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }

/* Results & Logs */
.res-item {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 10px;
  padding: 11px 12px; border-radius: 12px; background: var(--surface-2);
  margin-bottom: 8px; font-size: 13px;
}
.badge {
  font-size: 11px; padding: 3px 8px; border-radius: 999px; font-weight: 600; white-space: nowrap;
}
.b-ok { background: rgba(52,211,153,.16); color: var(--ok); }
.b-already { background: rgba(138,180,248,.16); color: var(--accent); }
.b-fail { background: rgba(248,113,113,.16); color: var(--err); }
.log-box {
  background: #0d0e10; color: #cbd5e1;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11.5px; line-height: 1.6;
  padding: 12px; border-radius: 12px;
  max-height: 220px; overflow-y: auto; white-space: pre-wrap; word-break: break-all;
}

/* Accounts */
.seg {
  display: grid; grid-template-columns: 1fr 1fr; gap: 6px;
  background: var(--surface); padding: 4px; border-radius: 14px;
  border: 1px solid var(--border); margin-bottom: 14px;
}
.seg button {
  border: none; background: transparent; color: var(--muted);
  padding: 10px; border-radius: 10px; font-size: 13.5px; font-weight: 600; cursor: pointer;
}
.seg button.active { background: var(--surface-2); color: var(--text); }
.acc-row {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 12px; border-radius: 14px; background: var(--surface-2); margin-bottom: 8px;
}
.acc-name { font-size: 14px; font-weight: 600; }
.acc-mask { font-size: 11.5px; color: var(--muted); font-family: monospace; margin-top: 3px; }

/* Buttons & Form */
.btn {
  border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
  border-radius: 12px; padding: 10px 14px; font-size: 13.5px; font-weight: 500;
  cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px;
}
.btn:active { opacity: .8; }
.btn-primary {
  background: var(--grad); border: none; color: #fff; font-weight: 600;
}
.btn-danger { color: var(--err); border-color: rgba(248,113,113,.3); }
.btn-sm { padding: 7px 11px; font-size: 12.5px; border-radius: 10px; }
.field { margin-bottom: 12px; }
.field label { display: block; font-size: 12.5px; color: var(--muted); margin-bottom: 6px; }
.input, .select, .textarea {
  width: 100%; background: var(--bg); color: var(--text);
  border: 1px solid var(--border); border-radius: 12px;
  padding: 11px 12px; font-size: 14px; font-family: inherit;
}
.textarea { min-height: 100px; resize: vertical; font-family: monospace; font-size: 12.5px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.chip {
  font-size: 12px; padding: 5px 10px; border-radius: 999px;
  background: var(--surface-2); border: 1px solid var(--border); color: var(--text); cursor: pointer;
}
.row-between {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 0; border-bottom: 1px solid var(--border);
}
.row-between:last-child { border-bottom: none; padding-bottom: 0; }

/* Switch */
.switch { position: relative; width: 46px; height: 26px; display: inline-block; flex-shrink: 0; }
.switch input { opacity: 0; width: 0; height: 0; }
.slider {
  position: absolute; inset: 0; border-radius: 999px; background: var(--surface-2);
  border: 1px solid var(--border); transition: .2s;
}
.slider:before {
  content: ""; position: absolute; left: 3px; top: 3px; width: 18px; height: 18px;
  border-radius: 50%; background: #fff; transition: .2s;
}
.switch input:checked + .slider { background: #4285f4; border-color: #4285f4; }
.switch input:checked + .slider:before { transform: translateX(20px); }

/* Bottom Tab Bar */
.tabbar {
  position: fixed; left: 0; right: 0; bottom: 0; z-index: 80;
  height: calc(var(--nav-h) + env(safe-area-inset-bottom, 0px));
  padding-bottom: env(safe-area-inset-bottom, 0px);
  background: rgba(24,25,27,.88);
  backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
  border-top: 1px solid var(--border);
  display: flex; justify-content: center;
}
html[data-theme="light"] .tabbar { background: rgba(255,255,255,.9); }
.tabbar-inner {
  width: 100%; max-width: 540px;
  display: grid; grid-template-columns: repeat(4, 1fr);
}
.tab {
  border: none; background: transparent; color: var(--muted);
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
  font-size: 11px; font-weight: 500; cursor: pointer;
}
.tab .ico { font-size: 19px; line-height: 1; }
.tab.active { color: var(--accent); font-weight: 600; }

/* Modal */
.mask {
  position: fixed; inset: 0; z-index: 120;
  background: rgba(0,0,0,.62); backdrop-filter: blur(6px);
  display: none; align-items: flex-end; justify-content: center;
}
.mask.show { display: flex; }
.sheet {
  width: 100%; max-width: 540px;
  background: var(--surface); border-radius: 22px 22px 0 0;
  padding: 20px 18px calc(20px + env(safe-area-inset-bottom, 0px));
  border-top: 1px solid var(--border);
  max-height: 88dvh; overflow-y: auto;
}
.sheet-title { font-size: 17px; font-weight: 700; margin-bottom: 14px; }

/* Toast */
#toast {
  position: fixed; left: 50%; top: calc(env(safe-area-inset-top, 0px) + 18px);
  transform: translate(-50%, -20px); opacity: 0; pointer-events: none;
  z-index: 200; background: #202124; color: #fff;
  padding: 10px 16px; border-radius: 999px; font-size: 13px;
  border: 1px solid rgba(255,255,255,.14); box-shadow: 0 10px 30px rgba(0,0,0,.4);
  transition: all .22s ease; max-width: 88vw; text-align: center;
}
#toast.show { opacity: 1; transform: translate(-50%, 0); }
</style>
</head>
<body>

<div id="splash">
  <svg class="spark" viewBox="0 0 100 100">
    <defs><linearGradient id="sg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#4285f4"/><stop offset="50%" stop-color="#9b72cb"/><stop offset="100%" stop-color="#d96570"/>
    </linearGradient></defs>
    <path d="M50 6 C53 38 62 47 94 50 C62 53 53 62 50 94 C47 62 38 53 6 50 C38 47 47 38 50 6 Z" fill="url(#sg)"/>
  </svg>
  <div class="splash-title">AwaSign</div>
</div>

<div class="shell">
  <header class="topbar">
    <div class="brand">
      <img src="/icon.png" alt="AwaSign">
      <span class="brand-name">AwaSign</span>
    </div>
    <div class="status-pill"><span class="dot" id="st-dot"></span><span id="st-txt">就绪</span></div>
  </header>

  <!-- Tab 1: Home -->
  <section class="page active" id="page-home">
    <div class="hero">
      <h1 id="hero-greet">你好，旅人，准备好今日签到了吗？</h1>
      <p id="hero-sub">已配置 0 个米游社账号 · 0 个森空岛账号</p>
    </div>

    <button class="action-primary" id="btn-all" onclick="runCheckin('all')">
      <div>
        <div class="act-t" data-i18n="act_all_t">✦ 一键全部签到</div>
        <div class="act-d" data-i18n="act_all_d">同时签到已启用的米游社与森空岛全部游戏角色</div>
      </div>
      <span style="font-size:22px;">→</span>
    </button>

    <div class="action-grid">
      <button class="action-sub" id="btn-mys" onclick="runCheckin('mys')">
        <div class="act-t" data-i18n="act_mys_t">◈ 仅签米游社</div>
        <div class="act-d">原神 · 星铁 · 绝区零 · 崩3</div>
      </button>
      <button class="action-sub" id="btn-sk" onclick="runCheckin('skland')">
        <div class="act-t" data-i18n="act_sk_t">◇ 仅签森空岛</div>
        <div class="act-d">明日方舟 · 终末地</div>
      </button>
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <div class="card-title" data-i18n="res_t">签到结果</div>
          <div class="card-sub" id="res-summary">点击上方卡片开始今日签到</div>
        </div>
        <button class="btn btn-sm" onclick="toggleLog()" data-i18n="log_btn">日志</button>
      </div>
      <div id="res-list"></div>
      <div class="log-box" id="log-box" style="display:none;"></div>
    </div>
  </section>

  <!-- Tab 2: Accounts -->
  <section class="page" id="page-accounts">
    <div class="seg">
      <button class="active" id="seg-mys" onclick="switchAccTab('mihoyo')">◈ 米游社 (<span id="cnt-mys">0</span>)</button>
      <button id="seg-sk" onclick="switchAccTab('skland')">◇ 森空岛 (<span id="cnt-sk">0</span>)</button>
    </div>

    <div class="card" id="acc-card-mys">
      <div class="card-head">
        <div>
          <div class="card-title" data-i18n="mys_t">米游社账号</div>
          <div class="card-sub" data-i18n="mys_d">支持手动添加 Cookie，或直接导入电脑版导出的 JSON 备份</div>
        </div>
        <label class="switch"><input type="checkbox" id="mys-enabled" onchange="togglePlat('mihoyo')"><span class="slider"></span></label>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
        <button class="btn btn-primary btn-sm" onclick="openAccModal('mihoyo')" data-i18n="add_acc">+ 添加账号</button>
        <button class="btn btn-sm" onclick="triggerImport('merge')" data-i18n="import_pc">📥 导入电脑版配置</button>
      </div>
      <div class="row-between" style="margin-bottom:10px;padding:8px 0;border-top:1px solid var(--border);border-bottom:1px solid var(--border);">
        <div>
          <div style="font-size:13.5px;font-weight:500;">米游社版区打卡（米游币）</div>
          <div style="font-size:11.5px;color:var(--muted);">需 Cookie 含 stoken（缺少时自动跳过，不影响游戏签到）</div>
        </div>
        <label class="switch"><input type="checkbox" id="mys-bbs-enabled" onchange="toggleExtra('mihoyo')"><span class="slider"></span></label>
      </div>
      <div id="mys-list"></div>
    </div>

    <div class="card" id="acc-card-sk" style="display:none;">
      <div class="card-head">
        <div>
          <div class="card-title" data-i18n="sk_t">森空岛账号</div>
          <div class="card-sub" data-i18n="sk_d">填入鹰角通行证 Token，或导入电脑版 JSON 配置</div>
        </div>
        <label class="switch"><input type="checkbox" id="sk-enabled" onchange="togglePlat('skland')"><span class="slider"></span></label>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
        <button class="btn btn-primary btn-sm" onclick="openAccModal('skland')" data-i18n="add_acc">+ 添加账号</button>
        <button class="btn btn-sm" onclick="triggerImport('merge')" data-i18n="import_pc">📥 导入电脑版配置</button>
      </div>
      <div class="row-between" style="margin-bottom:10px;padding:8px 0;border-top:1px solid var(--border);border-bottom:1px solid var(--border);">
        <div>
          <div style="font-size:13.5px;font-weight:500;">森空岛登岛检票（积分签到）</div>
          <div style="font-size:11.5px;color:var(--muted);">同步执行明日方舟 / 终末地平台登岛检票</div>
        </div>
        <label class="switch"><input type="checkbox" id="sk-score-enabled" onchange="toggleExtra('skland')"><span class="slider"></span></label>
      </div>
      <div id="sk-list"></div>
    </div>
  </section>

  <!-- Tab 3: Settings -->
  <section class="page" id="page-settings">
    <div class="card">
      <div class="card-head">
        <div class="card-title" data-i18n="ui_t">个性化与外观</div>
        <button class="btn btn-primary btn-sm" onclick="saveConfig()" data-i18n="save_btn">保存</button>
      </div>
      <div class="field">
        <label data-i18n="lbl_lang">界面语言</label>
        <select class="select" id="ui-lang" onchange="onLangChange()">
          <option value="zh-CN">简体中文</option>
          <option value="zh-TW">繁體中文</option>
          <option value="en">English</option>
          <option value="ja">日本語</option>
        </select>
      </div>
      <div class="field">
        <label data-i18n="lbl_nick">首页欢迎称谓</label>
        <input class="input" id="ui-nick" placeholder="旅人 / 博士 / 开拓者" oninput="onNickInput()">
        <div class="chips" id="nick-chips"></div>
      </div>
      <div class="row-between">
        <div>
          <div style="font-size:14px;font-weight:500;" data-i18n="lbl_dark">深色主题</div>
          <div style="font-size:12px;color:var(--muted);" data-i18n="lbl_dark_d">切换 Obsidian 深色 / 浅色外观</div>
        </div>
        <label class="switch"><input type="checkbox" id="ui-dark" onchange="onThemeToggle()"><span class="slider"></span></label>
      </div>
      <div class="row-between">
        <div>
          <div style="font-size:14px;font-weight:500;" data-i18n="lbl_auto">打开时自动签到</div>
          <div style="font-size:12px;color:var(--muted);" data-i18n="lbl_auto_d">启动后自动执行今日全部签到</div>
        </div>
        <label class="switch"><input type="checkbox" id="ui-auto" onchange="onAutoToggle()"><span class="slider"></span></label>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <div class="card-title" data-i18n="io_t">配置文件导出与导入</div>
          <div class="card-sub" data-i18n="io_d">与 Windows 桌面版 AwaSign 100% 互通</div>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" onclick="exportConfig()" data-i18n="btn_exp">📤 导出配置</button>
        <button class="btn btn-sm" onclick="triggerImport('replace')" data-i18n="btn_imp_rep">📥 覆盖导入</button>
        <button class="btn btn-sm" onclick="triggerImport('merge')" data-i18n="btn_imp_mrg">➕ 合并账号</button>
      </div>
      <input type="file" id="cfg-file" accept=".json,application/json" style="display:none;" onchange="onFilePicked(event)">
    </div>

    <div class="card">
      <div class="card-head">
        <div class="card-title" data-i18n="notify_t">推送通知（可选）</div>
        <button class="btn btn-sm" onclick="saveConfig()" data-i18n="save_btn">保存</button>
      </div>
      <div class="field"><label>Server酱 SendKey</label><input class="input" id="n-sc" placeholder="SCT..."></div>
      <div class="field"><label>PushPlus Token</label><input class="input" id="n-pp" placeholder="PushPlus Token"></div>
      <div class="field"><label>Bark URL</label><input class="input" id="n-bark" placeholder="https://api.day.app/xxx/"></div>
      <div class="field" style="margin-bottom:0;"><label>Webhook URL</label><input class="input" id="n-wh" placeholder="https://..."></div>
    </div>
  </section>

  <!-- Tab 4: About -->
  <section class="page" id="page-about">
    <div class="card" style="display:flex;align-items:center;gap:14px;">
      <img src="/icon.png" alt="AwaSign" style="width:58px;height:58px;border-radius:16px;border:1px solid var(--border);">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-size:20px;font-weight:700;">AwaSign</span>
          <span id="ab-ver" style="font-size:11.5px;padding:2px 8px;border-radius:999px;background:rgba(138,180,248,.16);color:#8ab4f8;font-weight:600;">v1.3.10-mobile</span>
        </div>
        <div style="font-size:12.5px;color:var(--muted);margin-top:4px;" data-i18n="ab_desc">手机端轻量 PWA · 支持添加到主屏幕全屏运行</div>
      </div>
    </div>

    <div class="card">
      <div class="card-title" style="margin-bottom:8px;" data-i18n="ab_games">支持游戏</div>
      <div style="font-size:13px;color:var(--muted);line-height:1.75;">
        <strong style="color:var(--text);">◈ 米游社：</strong>原神 · 崩坏：星穹铁道 · 绝区零 · 崩坏3 · 未定事件簿 · 崩坏学园2<br>
        <strong style="color:var(--text);">◇ 森空岛：</strong>明日方舟 · 明日方舟：终末地
      </div>
    </div>

    <div class="card">
      <div class="card-title" style="margin-bottom:8px;" data-i18n="ab_env">运行环境</div>
      <div style="font-size:12.5px;color:var(--muted);line-height:1.8;font-family:monospace;">
        Runtime: <span id="ab-sys">-</span><br>
        Config: <span id="ab-cfg" style="word-break:break-all;">config.json</span>
      </div>
    </div>

    <div class="card">
      <div class="card-title" style="margin-bottom:6px;" data-i18n="ab_priv">🔒 隐私与安全</div>
      <div style="font-size:12.5px;color:var(--muted);line-height:1.7;" data-i18n="ab_priv_d">
        所有账号 Cookie、Token 与设置仅存储在本地 config.json 中，不会上传任何第三方服务器；在手机浏览器中点击「添加到主屏幕」即可获得近似原生 App 的全屏体验。
      </div>
    </div>
  </section>
</div>

<nav class="tabbar">
  <div class="tabbar-inner">
    <button class="tab active" data-tab="home" onclick="switchTab('home')"><span class="ico">✦</span><span data-i18n="t_home">签到</span></button>
    <button class="tab" data-tab="accounts" onclick="switchTab('accounts')"><span class="ico">◈</span><span data-i18n="t_acc">账号</span></button>
    <button class="tab" data-tab="settings" onclick="switchTab('settings')"><span class="ico">⚙</span><span data-i18n="t_set">设置</span></button>
    <button class="tab" data-tab="about" onclick="switchTab('about')"><span class="ico">ⓘ</span><span data-i18n="t_ab">关于</span></button>
  </div>
</nav>

<!-- Add/Edit Account Bottom Sheet -->
<div class="mask" id="acc-mask" onclick="if(event.target===this)closeAccModal()">
  <div class="sheet">
    <div class="sheet-title" id="m-title">添加账号</div>
    <div class="field">
      <label data-i18n="m_name">账号备注名称</label>
      <input class="input" id="m-name" placeholder="例如：主号">
    </div>
    <div class="field">
      <label id="m-cred-lbl">凭据内容</label>
      <textarea class="textarea" id="m-cred" placeholder="粘贴 Cookie 或 Token..."></textarea>
    </div>
    <div style="display:flex;gap:10px;justify-content:flex-end;">
      <button class="btn" onclick="closeAccModal()" data-i18n="cancel">取消</button>
      <button class="btn btn-primary" onclick="confirmAccModal()" data-i18n="save_btn">保存</button>
    </div>
  </div>
</div>

<div id="toast"></div>

<script>
const I18N = {
  "zh-CN": {
    t_home:"签到", t_acc:"账号", t_set:"设置", t_ab:"关于",
    greet: n => n ? `你好，${n}，准备好今日签到了吗？` : "你好，准备好今日签到了吗？",
    sub: (m,s) => `已配置 ${m} 个米游社账号 · ${s} 个森空岛账号`,
    act_all_t:"✦ 一键全部签到", act_all_d:"同时签到已启用的米游社与森空岛全部游戏角色",
    act_mys_t:"◈ 仅签米游社", act_sk_t:"◇ 仅签森空岛",
    res_t:"签到结果", log_btn:"日志", mys_t:"米游社账号", mys_d:"支持手动添加 Cookie，或直接导入电脑版导出的 JSON 备份",
    sk_t:"森空岛账号", sk_d:"填入鹰角通行证 Token，或导入电脑版 JSON 配置",
    add_acc:"+ 添加账号", import_pc:"📥 导入电脑版配置", ui_t:"个性化与外观", save_btn:"保存",
    lbl_lang:"界面语言", lbl_nick:"首页欢迎称谓", lbl_dark:"深色主题", lbl_dark_d:"切换深色 / 浅色外观",
    lbl_auto:"打开时自动签到", lbl_auto_d:"启动后自动执行今日全部签到",
    io_t:"配置文件导出与导入", io_d:"与 Windows 桌面版 AwaSign 100% 互通",
    btn_exp:"📤 导出配置", btn_imp_rep:"📥 覆盖导入", btn_imp_mrg:"➕ 合并账号",
    notify_t:"推送通知（可选）", ab_desc:"手机端轻量 PWA · 支持添加到主屏幕全屏运行",
    ab_games:"支持游戏", ab_env:"运行环境", ab_priv:"🔒 隐私与安全",
    ab_priv_d:"所有账号 Cookie、Token 与设置仅存储在本地 config.json 中，不会上传任何第三方服务器；在手机浏览器中点击「添加到主屏幕」即可获得近似原生 App 的全屏体验。",
    m_name:"账号备注名称", cancel:"取消", ready:"就绪", running:"签到中...",
    presets:["旅人","旅行者","开拓者","博士","绳匠","管理员",""]
  },
  "zh-TW": {
    t_home:"簽到", t_acc:"帳號", t_set:"設定", t_ab:"關於",
    greet: n => n ? `你好，${n}，準備好今日簽到了嗎？` : "你好，準備好今日簽到了嗎？",
    sub: (m,s) => `已設定 ${m} 個米遊社帳號 · ${s} 個森空島帳號`,
    act_all_t:"✦ 一鍵全部簽到", act_all_d:"同時簽到已啟用的米遊社與森空島全部遊戲角色",
    act_mys_t:"◈ 僅簽米遊社", act_sk_t:"◇ 僅簽森空島",
    res_t:"簽到結果", log_btn:"日誌", mys_t:"米遊社帳號", mys_d:"支援手動新增 Cookie，或直接匯入電腦版 JSON 備份",
    sk_t:"森空島帳號", sk_d:"填入鷹角通行證 Token，或匯入電腦版 JSON 設定",
    add_acc:"+ 新增帳號", import_pc:"📥 匯入電腦版設定", ui_t:"個人化與外觀", save_btn:"儲存",
    lbl_lang:"介面語言", lbl_nick:"首頁歡迎稱謂", lbl_dark:"深色主題", lbl_dark_d:"切換深色 / 淺色外觀",
    lbl_auto:"開啟時自動簽到", lbl_auto_d:"啟動後自動執行今日全部簽到",
    io_t:"設定檔匯出與匯入", io_d:"與 Windows 桌面版 AwaSign 100% 互通",
    btn_exp:"📤 匯出設定", btn_imp_rep:"📥 覆蓋匯入", btn_imp_mrg:"➕ 合併帳號",
    notify_t:"推送通知（選填）", ab_desc:"手機端輕量 PWA · 支援加入主畫面全螢幕執行",
    ab_games:"支援遊戲", ab_env:"執行環境", ab_priv:"🔒 隱私與安全",
    ab_priv_d:"所有帳號 Cookie、Token 與設定僅儲存在本機 config.json 中，不會上傳至任何第三方伺服器。",
    m_name:"帳號備註名稱", cancel:"取消", ready:"就緒", running:"簽到中...",
    presets:["旅人","旅行者","開拓者","博士","繩匠","管理員",""]
  },
  "en": {
    t_home:"Check-in", t_acc:"Accounts", t_set:"Settings", t_ab:"About",
    greet: n => n ? `Hello, ${n}. Ready to check in?` : "Hello! Ready to check in today?",
    sub: (m,s) => `${m} Miyoushe · ${s} Skland account(s)`,
    act_all_t:"✦ Check In All", act_all_d:"Run daily check-in for all enabled Miyoushe & Skland accounts",
    act_mys_t:"◈ Miyoushe", act_sk_t:"◇ Skland",
    res_t:"Results", log_btn:"Logs", mys_t:"Miyoushe Accounts", mys_d:"Add Cookie manually or import JSON exported from desktop AwaSign",
    sk_t:"Skland Accounts", sk_d:"Add Hypergryph Token or import desktop JSON config",
    add_acc:"+ Add Account", import_pc:"📥 Import Desktop Config", ui_t:"Personalization", save_btn:"Save",
    lbl_lang:"Language", lbl_nick:"Greeting Nickname", lbl_dark:"Dark Theme", lbl_dark_d:"Switch between dark and light mode",
    lbl_auto:"Auto Check-in on Open", lbl_auto_d:"Automatically run check-in when opened",
    io_t:"Export & Import Config", io_d:"100% compatible with AwaSign Desktop config.json",
    btn_exp:"📤 Export", btn_imp_rep:"📥 Replace", btn_imp_mrg:"➕ Merge",
    notify_t:"Push Notifications (Optional)", ab_desc:"Mobile-first PWA · Add to Home Screen for full-screen use",
    ab_games:"Supported Games", ab_env:"Runtime Info", ab_priv:"🔒 Privacy & Security",
    ab_priv_d:"All cookies, tokens, and preferences are stored strictly locally in config.json and never uploaded to third-party servers.",
    m_name:"Account Label", cancel:"Cancel", ready:"Ready", running:"Running...",
    presets:["Traveler","Trailblazer","Doctor","Proxy","Admin",""]
  },
  "ja": {
    t_home:"チェックイン", t_acc:"アカウント", t_set:"設定", t_ab:"情報",
    greet: n => n ? `こんにちは、${n}さん。今日のチェックインを始めましょう` : "こんにちは！今日のチェックインを始めましょう",
    sub: (m,s) => `米遊社 ${m} 件 · 森空島 ${s} 件`,
    act_all_t:"✦ すべてチェックイン", act_all_d:"有効な米遊社・森空島アカウントをまとめて実行",
    act_mys_t:"◈ 米遊社のみ", act_sk_t:"◇ 森空島のみ",
    res_t:"実行結果", log_btn:"ログ", mys_t:"米遊社アカウント", mys_d:"Cookie を追加、または PC 版の JSON をインポート",
    sk_t:"森空島アカウント", sk_d:"Hypergryph Token を追加、または PC 版の JSON をインポート",
    add_acc:"+ 追加", import_pc:"📥 PC 版設定をインポート", ui_t:"カスタマイズ", save_btn:"保存",
    lbl_lang:"言語", lbl_nick:"呼び名", lbl_dark:"ダークテーマ", lbl_dark_d:"ダーク / ライト外観を切替",
    lbl_auto:"起動時に自動実行", lbl_auto_d:"開くと自動でチェックインを開始",
    io_t:"設定のエクスポート・インポート", io_d:"PC 版 AwaSign と完全互換",
    btn_exp:"📤 エクスポート", btn_imp_rep:"📥 上書き", btn_imp_mrg:"➕ 統合",
    notify_t:"プッシュ通知（任意）", ab_desc:"モバイル向け PWA · ホーム画面に追加して全画面で利用可能",
    ab_games:"対応ゲーム", ab_env:"実行環境", ab_priv:"🔒 プライバシーとセキュリティ",
    ab_priv_d:"認証情報と設定はローカルの config.json にのみ保存され、第三者サーバーへ送信されません。",
    m_name:"アカウント名", cancel:"キャンセル", ready:"待機中", running:"実行中...",
    presets:["旅人","開拓者","ドクター","プロキシ","管理人",""]
  }
};

let state = {
  mihoyo: { enabled: true, games: ["genshin","starrail","zzz","bh3","nxx"], bbs_signin_enabled: true, bbs_forums: ["genshin","starrail","zzz","bh3","nxx","dby"], accounts: [] },
  skland: { enabled: true, games: ["arknights","endfield"], score_checkin_enabled: true, accounts: [] },
  notify: { serverchan_key: "", pushplus_token: "", bark_url: "", webhook_url: "" },
  ui: { language: "zh-CN", nickname: "旅人", theme: "dark", auto_checkin_on_start: false }
};
let editCtx = { platform: "mihoyo", index: -1 };
let importMode = "replace";
let pollTimer = null;

const tPack = () => I18N[state.ui.language] || I18N["zh-CN"];

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove("show"), 2600);
}

function switchTab(name) {
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + name));
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function switchAccTab(plat) {
  document.getElementById("seg-mys").classList.toggle("active", plat === "mihoyo");
  document.getElementById("seg-sk").classList.toggle("active", plat === "skland");
  document.getElementById("acc-card-mys").style.display = plat === "mihoyo" ? "block" : "none";
  document.getElementById("acc-card-sk").style.display = plat === "skland" ? "block" : "none";
}

function applyLang() {
  const t = tPack();
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const k = el.getAttribute("data-i18n");
    if (typeof t[k] === "string") el.textContent = t[k];
  });
  document.getElementById("hero-greet").textContent = t.greet((state.ui.nickname || "").trim());
  document.getElementById("hero-sub").textContent = t.sub(state.mihoyo.accounts.length, state.skland.accounts.length);
  const chips = document.getElementById("nick-chips");
  chips.innerHTML = t.presets.map(p => `<span class="chip" onclick="pickNick('${p}')">${p || "留空"}</span>`).join("");
}

function mask(s) {
  const v = (s || "").trim();
  return v.length <= 14 ? "••••••••" : v.slice(0, 8) + " •••• " + v.slice(-6);
}

function renderAll() {
  document.documentElement.dataset.theme = state.ui.theme || "dark";
  document.getElementById("ui-lang").value = state.ui.language || "zh-CN";
  document.getElementById("ui-nick").value = state.ui.nickname || "";
  document.getElementById("ui-dark").checked = (state.ui.theme || "dark") === "dark";
  document.getElementById("ui-auto").checked = !!state.ui.auto_checkin_on_start;
  if (typeof state.mihoyo.bbs_signin_enabled === "undefined") state.mihoyo.bbs_signin_enabled = true;
  if (typeof state.skland.score_checkin_enabled === "undefined") state.skland.score_checkin_enabled = true;
  document.getElementById("mys-enabled").checked = !!state.mihoyo.enabled;
  document.getElementById("mys-bbs-enabled").checked = !!state.mihoyo.bbs_signin_enabled;
  document.getElementById("sk-enabled").checked = !!state.skland.enabled;
  document.getElementById("sk-score-enabled").checked = !!state.skland.score_checkin_enabled;
  document.getElementById("cnt-mys").textContent = state.mihoyo.accounts.length;
  document.getElementById("cnt-sk").textContent = state.skland.accounts.length;
  document.getElementById("n-sc").value = state.notify.serverchan_key || "";
  document.getElementById("n-pp").value = state.notify.pushplus_token || "";
  document.getElementById("n-bark").value = state.notify.bark_url || "";
  document.getElementById("n-wh").value = state.notify.webhook_url || "";

  const renderList = (plat, elId, key) => {
    const el = document.getElementById(elId);
    const list = state[plat].accounts || [];
    if (!list.length) {
      el.innerHTML = `<div style="font-size:13px;color:var(--muted);padding:10px 0;">暂无账号，点击上方「+ 添加账号」或导入电脑版配置。</div>`;
      return;
    }
    el.innerHTML = list.map((a, i) => `
      <div class="acc-row">
        <div style="min-width:0;flex:1;">
          <div class="acc-name">${escapeHtml(a.name || "未命名")}</div>
          <div class="acc-mask">${escapeHtml(mask(a[key]))}</div>
        </div>
        <div style="display:flex;gap:6px;">
          <button class="btn btn-sm" onclick="openAccModal('${plat}',${i})">编辑</button>
          <button class="btn btn-sm btn-danger" onclick="delAcc('${plat}',${i})">删除</button>
        </div>
      </div>`).join("");
  };
  renderList("mihoyo", "mys-list", "cookie");
  renderList("skland", "sk-list", "token");
  applyLang();
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}

function pickNick(v) {
  state.ui.nickname = v;
  document.getElementById("ui-nick").value = v;
  applyLang();
  saveConfig(true);
}
function onNickInput() { state.ui.nickname = document.getElementById("ui-nick").value; applyLang(); }
function onLangChange() { state.ui.language = document.getElementById("ui-lang").value; applyLang(); saveConfig(true); }
function onThemeToggle() {
  state.ui.theme = document.getElementById("ui-dark").checked ? "dark" : "light";
  document.documentElement.dataset.theme = state.ui.theme;
  saveConfig(true);
}
function onAutoToggle() { state.ui.auto_checkin_on_start = document.getElementById("ui-auto").checked; saveConfig(true); }
function togglePlat(plat) {
  state[plat].enabled = document.getElementById(plat === "mihoyo" ? "mys-enabled" : "sk-enabled").checked;
  saveConfig(true);
}
function toggleExtra(plat) {
  if (plat === "mihoyo") state.mihoyo.bbs_signin_enabled = document.getElementById("mys-bbs-enabled").checked;
  else state.skland.score_checkin_enabled = document.getElementById("sk-score-enabled").checked;
  saveConfig(true);
}

function openAccModal(plat, idx = -1) {
  editCtx = { platform: plat, index: idx };
  const isMys = plat === "mihoyo";
  document.getElementById("m-title").textContent = (idx >= 0 ? "编辑" : "添加") + (isMys ? "米游社账号" : "森空岛账号");
  document.getElementById("m-cred-lbl").textContent = isMys ? "米游社 Cookie" : "鹰角通行证 Token";
  if (idx >= 0) {
    const a = state[plat].accounts[idx];
    document.getElementById("m-name").value = a.name || "";
    document.getElementById("m-cred").value = a[isMys ? "cookie" : "token"] || "";
  } else {
    document.getElementById("m-name").value = isMys ? "米游社主号" : "森空岛主号";
    document.getElementById("m-cred").value = "";
  }
  document.getElementById("acc-mask").classList.add("show");
}
function closeAccModal() { document.getElementById("acc-mask").classList.remove("show"); }
function confirmAccModal() {
  const name = document.getElementById("m-name").value.trim() || "主号";
  const cred = document.getElementById("m-cred").value.trim();
  if (!cred) { toast("凭据不能为空"); return; }
  const key = editCtx.platform === "mihoyo" ? "cookie" : "token";
  const item = { name, [key]: cred };
  if (editCtx.index >= 0) state[editCtx.platform].accounts[editCtx.index] = item;
  else state[editCtx.platform].accounts.push(item);
  closeAccModal();
  renderAll();
  saveConfig();
}
function delAcc(plat, idx) {
  state[plat].accounts.splice(idx, 1);
  renderAll();
  saveConfig();
}

async function saveConfig(silent = false) {
  state.notify = {
    serverchan_key: document.getElementById("n-sc").value.trim(),
    pushplus_token: document.getElementById("n-pp").value.trim(),
    bark_url: document.getElementById("n-bark").value.trim(),
    webhook_url: document.getElementById("n-wh").value.trim()
  };
  try {
    await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state)
    });
    if (!silent) toast("配置已保存");
  } catch (e) {
    toast("保存失败：" + e.message);
  }
}

function setBusy(busy, step) {
  ["btn-all","btn-mys","btn-sk"].forEach(id => document.getElementById(id).disabled = busy);
  document.getElementById("st-dot").className = "dot" + (busy ? " busy" : "");
  document.getElementById("st-txt").textContent = busy ? (step || tPack().running) : tPack().ready;
}

async function runCheckin(target) {
  setBusy(true, tPack().running);
  try {
    const r = await fetch("/api/checkin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target })
    });
    const d = await r.json();
    if (!d.ok) { toast(d.message || "任务启动失败"); setBusy(false); return; }
    pollStatus();
  } catch (e) {
    toast("请求失败：" + e.message);
    setBusy(false);
  }
}

async function pollStatus() {
  clearTimeout(pollTimer);
  try {
    const r = await fetch("/api/status");
    const d = await r.json();
    setBusy(d.running, d.step);
    document.getElementById("log-box").textContent = (d.logs || []).join("\n");
    if (d.summary) document.getElementById("res-summary").textContent = d.summary;
    const list = document.getElementById("res-list");
    list.innerHTML = (d.results || []).map(x => {
      const cls = x.status === "ok" ? "b-ok" : (x.status === "already" ? "b-already" : "b-fail");
      const lbl = x.status === "ok" ? "成功" : (x.status === "already" ? "已签" : "失败");
      return `<div class="res-item">
        <div><strong>${escapeHtml(x.game)}</strong> · ${escapeHtml(x.account)}<div style="font-size:12px;color:var(--muted);margin-top:2px;">${escapeHtml(x.detail)}</div></div>
        <span class="badge ${cls}">${lbl}</span>
      </div>`;
    }).join("");
    if (d.running) pollTimer = setTimeout(pollStatus, 900);
  } catch (e) {
    setBusy(false);
  }
}

function toggleLog() {
  const el = document.getElementById("log-box");
  el.style.display = el.style.display === "none" ? "block" : "none";
}

async function exportConfig() {
  await saveConfig(true);
  const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, "");
  const blob = new Blob([JSON.stringify(state, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = `AwaSign_config_${stamp}.json`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast("已导出配置文件");
}

function triggerImport(mode) {
  importMode = mode;
  const inp = document.getElementById("cfg-file");
  inp.value = "";
  inp.click();
}

function onFilePicked(ev) {
  const file = ev.target.files && ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      const parsed = JSON.parse(String(reader.result || ""));
      const r = await fetch("/api/config/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config: parsed, mode: importMode })
      });
      const d = await r.json();
      if (d.ok && d.config) {
        state = Object.assign(state, d.config);
        renderAll();
        toast(d.message || "导入成功");
      } else {
        toast("导入失败：" + (d.message || "格式无效"));
      }
    } catch (e) {
      toast("JSON 解析失败：" + e.message);
    }
  };
  reader.readAsText(file, "utf-8");
}

async function init() {
  setTimeout(() => document.getElementById("splash").classList.add("hide"), 1400);
  try {
    const r = await fetch("/api/config");
    const d = await r.json();
    if (d.config) {
      state.mihoyo = Object.assign(state.mihoyo, d.config.mihoyo || {});
      state.skland = Object.assign(state.skland, d.config.skland || {});
      state.notify = Object.assign(state.notify, d.config.notify || {});
      state.ui = Object.assign(state.ui, d.config.ui || {});
    }
    if (d.app_version) document.getElementById("ab-ver").textContent = "v" + d.app_version;
    if (d.runtime_info) document.getElementById("ab-sys").textContent = d.runtime_info;
    if (d.config_path) document.getElementById("ab-cfg").textContent = d.config_path;
  } catch (e) {}
  renderAll();
  if (state.ui.auto_checkin_on_start && (state.mihoyo.accounts.length || state.skland.accounts.length)) {
    setTimeout(() => runCheckin("all"), 1600);
  }
}
init();
</script>
</body>
</html>
"""


class MobileHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_bytes(self, data: bytes, ctype: str, status: int = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj: Any, status: int = HTTPStatus.OK) -> None:
        self._send_bytes(json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", status)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        return json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

    def do_GET(self) -> None:
        try:
            if self.path == "/" or self.path.startswith("/?"):
                self._send_bytes(MOBILE_HTML.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/manifest.json":
                self._send_json(MANIFEST_JSON)
            elif self.path == "/icon.png":
                if ICON_FILE.exists():
                    self._send_bytes(ICON_FILE.read_bytes(), "image/png")
                else:
                    self._send_bytes(FALLBACK_SVG_ICON, "image/svg+xml")
            elif self.path == "/api/config":
                rt_info = f"{platform.system()} {platform.release()} · Python {platform.python_version()}"
                self._send_json({
                    "config": load_config(),
                    "config_path": str(CONFIG_FILE),
                    "app_version": APP_VERSION,
                    "runtime_info": rt_info,
                })
            elif self.path == "/api/status":
                self._send_json(STATE.snapshot())
            else:
                self._send_json({"ok": False, "message": "Not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"ok": False, "message": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        try:
            if self.path == "/api/config":
                save_config(self._read_json())
                self._send_json({"ok": True})
            elif self.path == "/api/config/import":
                payload = self._read_json()
                self._send_json(merge_or_replace_config(payload.get("config"), str(payload.get("mode", "replace"))))
            elif self.path == "/api/checkin":
                target = self._read_json().get("target", "all")
                ok = STATE.start(target, load_config())
                self._send_json({"ok": ok, "message": "" if ok else "已有签到任务正在执行"})
            else:
                self._send_json({"ok": False, "message": "Not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"ok": False, "message": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)


def main() -> None:
    parser = argparse.ArgumentParser(description="AwaSign Mobile PWA Server")
    parser.add_argument("--lan", action="store_true", help="绑定 0.0.0.0，允许同一 Wi-Fi 下的手机访问")
    parser.add_argument("--host", default="", help="自定义监听地址")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument("--no-open", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    host = args.host or ("0.0.0.0" if args.lan else "127.0.0.1")
    server = ThreadingHTTPServer((host, args.port), MobileHandler)
    local_url = f"http://127.0.0.1:{args.port}/"
    lan_ip = get_lan_ip()

    print("=" * 54)
    print(f"  ✨ AwaSign Mobile v{APP_VERSION} 已启动")
    print(f"  本机访问：{local_url}")
    if host == "0.0.0.0":
        print(f"  手机同 Wi-Fi 访问：http://{lan_ip}:{args.port}/")
    print("  提示：在手机浏览器中点击「添加到主屏幕」即可全屏当 App 使用")
    print("  按 Ctrl+C 停止服务")
    print("=" * 54)

    if not args.no_open and host == "127.0.0.1":
        try:
            webbrowser.open(local_url)
        except Exception:
            pass

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止 AwaSign Mobile。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
