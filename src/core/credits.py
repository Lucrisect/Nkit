"""
贡献者名单（设置 → 致谢，与关于同级的一级分类）
拉取远端名单，缓存在本地，并按 GitHub 账号缓存头像。
逻辑与 AimPrint 的致谢页一致。

远端格式（纯文本 UTF-8）：
    # 显示名
    - classify:0
    - url:https://github.com/LisseldeE

    # 另一位
    - classify:1
    - url:https://github.com/...

classify：0 开发者 / 1 合作者 / 2 赞助者；条目之间以新的 # 名行分隔。

本地缓存：~/.nkit/data/collaborators.json
头像缓存：~/.nkit/data/avatars/<login>.img（GitHub 头像，需联网下载）
Copyright (c) 2026 Lucrisect.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import json
import os
import re
import ssl
import threading
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QObject, Signal

from . import store
from .config import Config

COLLABORATORS_URL = "https://lisseldee.github.io/collaborator/nkitv1"
COLLABORATORS_FILE = "collaborators.json"
AVATAR_DIR = "avatars"
AVATAR_SIZE = 96
MAX_AVATAR_BYTES = 2 * 1024 * 1024

# 网络拉取冷却：上次拉取时间写在 config.json，跨重启也生效
FETCH_COOLDOWN = 300.0
KEY_FETCH_AT = "collaborators_fetch_at"

# 展示顺序：开发者 → 合作者 → 赞助者
GROUPS = (
    ("developer", "开发者"),
    ("collaborator", "合作者"),
    ("sponsor", "赞助者"),
)
CLASSIFY_GROUP = {0: "developer", 1: "collaborator", 2: "sponsor"}

_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


# ---------------- 路径 ----------------

def data_dir():
    """配置目录下的 data/：缓存名单与头像都放这里。"""
    return store.config_path().parent / "data"


def collaborators_path():
    """本地贡献者名单缓存的路径。"""
    return data_dir() / COLLABORATORS_FILE


# ---------------- 解析与缓存 ----------------

def _clean_person(name, classify, url):
    """校验一条贡献者记录；字段不全或分类未知时返回 None。"""
    name = str(name or "").strip()
    url = str(url or "").strip()
    try:
        classify = int(classify)
        parsed = urllib.parse.urlsplit(url)
    except (TypeError, ValueError):
        return None
    if (not name or classify not in CLASSIFY_GROUP
            or parsed.scheme not in ("http", "https") or not parsed.netloc):
        return None
    return {"name": name, "classify": classify, "url": url}


def parse(text):
    """把远端文本解析为 [{"name", "classify", "url"}, ...]；不完整的条目跳过。"""
    people = []
    seen = set()
    name = None
    fields = {}

    def flush():
        nonlocal fields
        if name is not None:
            person = _clean_person(name, fields.get("classify"), fields.get("url"))
            if person is not None and person["url"].lower() not in seen:
                seen.add(person["url"].lower())
                people.append(person)
        fields = {}

    for raw in (text or "").lstrip("\ufeff").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            flush()
            name = line.lstrip("#").strip()
            continue
        if name is None or not line.startswith("-"):
            continue
        key, sep, value = line[1:].strip().partition(":")
        if sep:
            fields[key.strip().lower()] = value.strip()
    flush()
    return people


def _normalize_people(raw):
    people = []
    seen = set()
    if not isinstance(raw, list):
        return people
    for item in raw:
        if not isinstance(item, dict):
            continue
        person = _clean_person(item.get("name"), item.get("classify"), item.get("url"))
        if person is None or person["url"].lower() in seen:
            continue
        seen.add(person["url"].lower())
        people.append(person)
    return people


def load():
    """读取本地缓存的名单；文件缺失或损坏时返回空列表。"""
    try:
        with open(collaborators_path(), encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, ValueError):
        return []
    if not isinstance(payload, dict):
        return []
    return _normalize_people(payload.get("people"))


def _save(people):
    target = collaborators_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    payload = {
        "version": 1,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "people": people,
    }
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, target)


# ---------------- 网络 ----------------

def _ssl_context():
    """系统证书 + certifi 补充：Windows 系统库能信任公司代理证书，certifi 补齐常见根证书。"""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(cafile=certifi.where())
    except (ImportError, ssl.SSLError):
        pass
    return ctx


def _request(url, accept=None):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", Config.APP_NAME)
    if accept:
        req.add_header("Accept", accept)
    return req


def fetch_text(url=COLLABORATORS_URL, timeout=6.0):
    """拉取远端名单文本（UTF-8）；网络或 HTTP 错误直接抛出。"""
    with urllib.request.urlopen(_request(url), timeout=timeout,
                                context=_ssl_context()) as resp:
        return resp.read().decode("utf-8", errors="replace")


def refresh(url=COLLABORATORS_URL, timeout=6.0):
    """拉取名单并与本地缓存比对：有变化才写盘；失败或远端为空时保留本地。

    返回当前应展示的名单列表，不向外抛异常。
    """
    local = load()
    try:
        remote = parse(fetch_text(url, timeout))
    except Exception as error:
        print(f"[credits] 拉取贡献者名单失败：{error}")
        return local
    if not remote:
        return local
    if remote != local:
        try:
            _save(remote)
        except OSError as error:
            print(f"[credits] 保存贡献者名单失败：{error}")
    return remote


def can_fetch(now=None):
    """5 分钟冷却内返回 False。"""
    try:
        last = float(store.get(KEY_FETCH_AT))
    except (TypeError, ValueError):
        return True
    now = time.time() if now is None else now
    elapsed = now - last
    if elapsed < 0:
        return True
    return elapsed >= FETCH_COOLDOWN


def mark_fetch(now=None):
    """把本次拉取时间写入配置（保留其它配置项）。"""
    store.set_value(KEY_FETCH_AT, time.time() if now is None else now)


def github_login(url):
    """从 GitHub 个人主页链接里取用户名；不是 GitHub 链接返回空串。"""
    try:
        parsed = urllib.parse.urlsplit((url or "").strip())
    except ValueError:
        return ""
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        return ""
    parts = [part for part in parsed.path.split("/") if part]
    if not parts:
        return ""
    login = parts[0]
    return login if _LOGIN_RE.fullmatch(login) else ""


def avatar_url(url, size=AVATAR_SIZE):
    """头像图片地址（GitHub 会重定向到 avatars.githubusercontent.com）。"""
    login = github_login(url)
    if not login:
        return ""
    return f"https://github.com/{login}.png?size={int(size)}"


def avatar_path(url):
    """本地头像缓存路径；非 GitHub 链接返回 None。"""
    login = github_login(url)
    if not login:
        return None
    return data_dir() / AVATAR_DIR / f"{login.lower()}.img"


def ensure_avatar(url, timeout=6.0):
    """下载并缓存该账号的头像：已有缓存返回 False，本次新写入返回 True。"""
    target = avatar_path(url)
    if target is None:
        return False
    if target.exists() and target.stat().st_size > 0:
        return False
    try:
        with urllib.request.urlopen(_request(avatar_url(url), accept="image/*"),
                                    timeout=timeout,
                                    context=_ssl_context()) as resp:
            if not resp.headers.get("Content-Type", "").lower().startswith("image/"):
                return False
            data = resp.read(MAX_AVATAR_BYTES + 1)
    except Exception as error:
        print(f"[credits] 下载头像失败：{error}")
        return False
    if not data or len(data) > MAX_AVATAR_BYTES:
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
    except OSError as error:
        print(f"[credits] 保存头像失败：{error}")
        return False
    return True


# ---------------- 后台服务 ----------------

class CreditsService(QObject):
    """进入致谢页时在后台拉取名单并补齐缺失头像，结果通过信号回到界面线程。"""

    loaded = Signal(object)         # list[dict]
    avatars = Signal()              # 有新头像落盘

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread: threading.Thread | None = None

    def fetching(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        """起一次后台拉取；正在拉取时不重复起线程。"""
        if self.fetching():
            return
        refresh_list = can_fetch()
        if refresh_list:
            mark_fetch()
        self._thread = threading.Thread(
            target=self._run, args=(refresh_list,), daemon=True,
            name="nkit-credits")
        self._thread.start()

    def _run(self, refresh_list: bool):
        people = load()
        if refresh_list:
            fresh = refresh()
            if fresh:
                people = fresh
        self.loaded.emit(people)
        updated = False
        for person in people:
            if ensure_avatar(person.get("url", "")):
                updated = True
        if updated:
            self.avatars.emit()


_service: CreditsService | None = None


def credits_service() -> CreditsService:
    global _service
    if _service is None:
        _service = CreditsService()
    return _service


def start_fetch():
    """界面入口：触发后台拉取（测试可替换）。"""
    credits_service().start()
