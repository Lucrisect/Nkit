"""
插件中心核心
解析远程插件清单、下载校验安装包、记录本机安装状态，并经 UAC 助手写入受保护目录。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QThread, Signal

from . import store
from .config import Config
from .i18n import language as ui_language
from .i18n import tr

_SHA_RE = re.compile(r"[0-9a-fA-F]{64}")
_CHUNK = 1024 * 1024


class PluginError(Exception):
    """清单、下载、校验或文件操作失败。"""


class PluginInfo:
    """远程清单中的一项插件。"""

    __slots__ = ("name", "version", "intro_zh", "intro_en", "webp", "url_zh",
                 "url_en", "sha256", "install_way", "install_path")

    def __init__(self, name: str, version: str, intro_zh: str, intro_en: str,
                 webp: str, url_zh: str, url_en: str, sha256: str,
                 install_way: str, install_path: str):
        self.name = name
        self.version = version
        self.intro_zh = intro_zh
        self.intro_en = intro_en
        self.webp = webp
        self.url_zh = url_zh
        self.url_en = url_en
        self.sha256 = sha256.lower()
        self.install_way = install_way
        self.install_path = install_path

    def intro(self) -> str:
        """按界面语言取介绍，英文缺失时回落中文。"""
        if str(ui_language()).lower().startswith("zh"):
            return self.intro_zh or self.intro_en
        return self.intro_en or self.intro_zh

    def url_for(self, language: str = None) -> str:
        """按语言选下载地址；中文优先中文下载源。"""
        lang = language or ui_language()
        if str(lang).lower().startswith("zh"):
            return self.url_zh or self.url_en
        return self.url_en or self.url_zh

    def target_path(self) -> Path:
        """安装落点：install_path 是目录时拼下载文件名，否则视为完整文件路径。"""
        base = Path(self.install_path)
        filename = Path(urlparse(self.url_for()).path).name or (self.name + ".exe")
        raw = self.install_path
        if raw.endswith(("/", "\\")) or base.is_dir() or not base.suffix:
            return base / filename
        return base


def _clean(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value.strip()


def parse_manifest(text: str) -> list[PluginInfo]:
    """解析远程插件清单；跳过缺字段或 install_way 非 replace 的条目。"""
    blocks: list[dict] = []
    current: dict | None = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            body = line.lstrip("#").strip()
            if body.isdigit():
                current = {}
                blocks.append(current)
            continue
        if current is None or not line.startswith("-"):
            continue
        key, sep, value = line[1:].partition(":")
        if not sep:
            continue
        current[key.strip().lower()] = _clean(value)

    plugins = []
    for item in blocks:
        name = item.get("name", "")
        sha = item.get("win_sha256", "")
        path = item.get("install_path", "")
        if (not name or not path or not _SHA_RE.fullmatch(sha)
                or item.get("install_way", "") != "replace"):
            continue
        plugins.append(PluginInfo(
            name=name,
            version=item.get("version", ""),
            intro_zh=item.get("introduce_zh_cn", ""),
            intro_en="" if item.get("introduce_en_us", "") == "<待填充>"
            else item.get("introduce_en_us", ""),
            webp=item.get("webp", ""),
            url_zh=item.get("win_download_zh", ""),
            url_en=item.get("win_download_en", ""),
            sha256=sha,
            install_way="replace",
            install_path=path,
        ))
    return plugins


def fetch_manifest(timeout: float = 10.0) -> list[PluginInfo]:
    """下载并解析远程插件清单。"""
    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = ssl.create_default_context()
    request = urllib.request.Request(Config.PLUGIN_URL)
    request.add_header("User-Agent", Config.APP_NAME)
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        raise PluginError(tr("无法获取插件清单: {err}", err=exc)) from exc
    return parse_manifest(body)


# ---------------- 本机安装记录 ----------------

RECORD_KEY = "installed_plugins"


def installed_records() -> list[dict]:
    """读取本机安装记录；非法内容按空处理。"""
    value = store.get(RECORD_KEY, [])
    if not isinstance(value, list):
        return []
    return [r for r in value if isinstance(r, dict) and r.get("name")]


def save_records(records: list[dict]):
    store.set_value(RECORD_KEY, records)


def record_of(name: str) -> dict | None:
    for rec in installed_records():
        if rec.get("name") == name:
            return rec
    return None


def upsert_record(record: dict):
    records = [r for r in installed_records() if r.get("name") != record.get("name")]
    records.append(record)
    save_records(records)


def remove_record(name: str):
    save_records([r for r in installed_records() if r.get("name") != name])


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record_alive(record: dict) -> bool:
    """记录对应的文件是否仍在且 sha256 未变。"""
    path = Path(record.get("path", ""))
    if not record.get("sha256") or not path.is_file():
        return False
    try:
        return sha256_file(path).lower() == str(record["sha256"]).lower()
    except OSError:
        return False


def is_update_available(info: PluginInfo, record: dict) -> bool:
    """远程版本高于本机记录版本时视为可更新。"""
    from .update import is_newer
    return bool(record.get("version")) and is_newer(info.version, record["version"])


# ---------------- 下载 ----------------

def cache_dir() -> Path:
    path = store.config_path().parent / "plugins"
    path.mkdir(parents=True, exist_ok=True)
    return path


def download_plugin(info: PluginInfo, cancel=None, progress=None) -> Path:
    """下载插件文件到缓存并校验 sha256，返回缓存路径。"""
    url = info.url_for()
    if not url:
        raise PluginError(tr("插件清单未提供下载地址"))
    name = Path(urlparse(url).path).name or (info.name + ".exe")
    target = cache_dir() / re.sub(r"[^0-9A-Za-z._-]", "_", name)
    part = target.with_name(target.name + ".part")
    part.unlink(missing_ok=True)

    request = urllib.request.Request(url, headers={"User-Agent": Config.APP_NAME})
    try:
        response = urllib.request.urlopen(request, timeout=20)
    except Exception as exc:
        raise PluginError(tr("无法下载插件: {err}", err=exc)) from exc

    done = 0
    with response:
        total = int(response.headers.get("Content-Length") or 0)
        with open(part, "wb") as fh:
            while True:
                if cancel is not None and cancel.is_set():
                    raise PluginError(tr("已取消下载"))
                chunk = response.read(_CHUNK)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)

    if sha256_file(part).lower() != info.sha256:
        part.unlink(missing_ok=True)
        raise PluginError(tr("插件校验失败（sha256 不匹配）"))
    os.replace(part, target)
    return target


# ---------------- 写入 / 卸载 ----------------

def _elevated(params: str) -> bool:
    """用 UAC 拉起同一程序的插件助手；返回是否成功发起。"""
    if sys.platform != "win32":
        return False
    import ctypes
    if getattr(sys, "frozen", False):
        exe, args = sys.executable, []
    else:
        exe = sys.executable
        pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.isfile(pyw):
            exe = pyw
        args = [os.path.abspath(sys.argv[0])]
    line = " ".join('"%s"' % a for a in args + ["--plugin-helper", params])
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, line, None, 0)
    except Exception:
        return False
    return int(rc) > 32


def _run_helper(op: str, **fields) -> tuple[bool, str]:
    """写请求文件、拉起提权助手并等待结果（供后台线程调用）。"""
    folder = cache_dir()
    request = tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", prefix="op_", dir=folder, delete=False,
        encoding="utf-8")
    result_path = Path(request.name + ".result")
    result_path.unlink(missing_ok=True)
    payload = {"op": op, "result": str(result_path), **fields}
    with request:
        json.dump(payload, request, ensure_ascii=False)
    if not _elevated(request.name):
        return False, tr("已取消管理员授权")
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if result_path.is_file():
            try:
                result = json.loads(result_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                time.sleep(0.2)
                continue
            result_path.unlink(missing_ok=True)
            Path(request.name).unlink(missing_ok=True)
            return bool(result.get("ok")), result.get("error", "")
        time.sleep(0.2)
    return False, tr("等待管理员操作超时")


def install_file(source: Path, target: Path, sha256: str) -> tuple[bool, str]:
    """把已下载并校验过的文件放到目标位置；权限不足时自动请求管理员。"""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(target.name + ".nkit.new")
        shutil.copy2(source, temp)
        os.replace(temp, target)
        return True, ""
    except PermissionError:
        return _run_helper("replace", src=str(source), dst=str(target),
                           sha=sha256.lower())
    except OSError as exc:
        return False, str(exc)


def delete_file(target: Path) -> tuple[bool, str]:
    """删除已安装文件；权限不足时自动请求管理员。"""
    try:
        target.unlink(missing_ok=True)
        return True, ""
    except PermissionError:
        return _run_helper("delete", dst=str(target))
    except OSError as exc:
        return False, str(exc)


def run_helper(request_path: str) -> int:
    """提权助手进程入口：只做一次文件替换或删除，把结果写回请求旁。"""
    result_path = None
    result = {"ok": False, "error": ""}
    try:
        req = json.loads(Path(request_path).read_text(encoding="utf-8"))
        result_path = Path(req.get("result", ""))
        op = req.get("op")
        if op == "replace":
            src, dst = Path(req["src"]), Path(req["dst"])
            if sha256_file(src).lower() != str(req.get("sha", "")).lower():
                raise PluginError(tr("源文件校验失败"))
            dst.parent.mkdir(parents=True, exist_ok=True)
            temp = dst.with_name(dst.name + ".nkit.new")
            shutil.copy2(src, temp)
            os.replace(temp, dst)
        elif op == "delete":
            dst = Path(req["dst"])
            if dst.is_dir():
                raise PluginError(tr("目标不是文件"))
            dst.unlink(missing_ok=True)
        else:
            raise PluginError(tr("未知的插件操作"))
        result["ok"] = True
    except Exception as exc:
        result["error"] = str(exc)
    finally:
        try:
            Path(request_path).unlink(missing_ok=True)
            if result_path:
                result_path.write_text(json.dumps(result, ensure_ascii=False),
                                       encoding="utf-8")
        except OSError:
            pass
    return 0


# ---------------- 后台任务 ----------------

class PluginLoader(QThread):
    """拉取清单并核对本机安装状态；infos 不为空时跳过网络。"""

    done = Signal(object, str)   # list[PluginEntry], 错误文案

    def __init__(self, infos: list[PluginInfo] | None = None, parent=None):
        super().__init__(parent)
        self._infos = infos

    def run(self):
        try:
            infos = self._infos if self._infos is not None else fetch_manifest()
        except PluginError as exc:
            self.done.emit([], str(exc))
            return
        except Exception as exc:
            self.done.emit([], tr("无法获取插件清单: {err}", err=exc))
            return

        records = installed_records()
        stale = []
        entries = []
        for info in infos:
            record = next((r for r in records if r.get("name") == info.name), None)
            alive = bool(record) and record_alive(record)
            if record and not alive:
                stale.append(record["name"])
            entries.append({
                "info": info,
                "record": record if alive else None,
                "installed": alive,
                "update": bool(alive) and is_update_available(info, record),
            })
        if stale:
            save_records([r for r in records if r.get("name") not in stale])
        self.done.emit(entries, "")


class PluginInstallWorker(QThread):
    """下载、校验并落盘；卸载只做删除。"""

    done = Signal(bool, str)   # 成功, 错误文案
    progress = Signal(int, int)   # 已下载字节, 总字节（0 表示未知）
    phase = Signal(str)           # download / install / remove

    def __init__(self, info: PluginInfo, action: str, parent=None):
        super().__init__(parent)
        self._info = info
        self._action = action

    def run(self):
        info = self._info
        try:
            if self._action == "uninstall":
                self.phase.emit("remove")
                record = record_of(info.name)
                path = Path(record["path"]) if record else info.target_path()
                ok, err = delete_file(path)
                if ok:
                    remove_record(info.name)
                self.done.emit(ok, err)
                return

            self.phase.emit("download")
            downloaded = download_plugin(
                info, progress=lambda done, total: self.progress.emit(done, total))
            self.phase.emit("install")
            target = info.target_path()
            ok, err = install_file(downloaded, target, info.sha256)
            downloaded.unlink(missing_ok=True)
            if ok:
                upsert_record({"name": info.name, "version": info.version,
                               "sha256": info.sha256, "path": str(target)})
            self.done.emit(ok, err)
        except PluginError as exc:
            self.done.emit(False, str(exc))
        except Exception as exc:
            self.done.emit(False, str(exc))
