"""
pip 镜像源
读写 pip 配置文件并切换 index-url，改完即对后续 pip 命令生效。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import NamedTuple

DEFAULT_KEY = "default"

# 可能承载 index-url 的节：pip 读 [global]，[install] 里的同名项同样会生效
_SCOPES = ("global", "install")
_KEY_NAMES = ("index-url", "index_url")


class Mirror(NamedTuple):
    key: str
    label: str
    url: str | None      # None 表示官方默认源：不写配置，等同恢复到出厂状态


MIRRORS: tuple[Mirror, ...] = (
    Mirror(DEFAULT_KEY, "默认", None),
    Mirror("tsinghua", "清华", "https://pypi.tuna.tsinghua.edu.cn/simple"),
    Mirror("aliyun", "阿里", "https://mirrors.aliyun.com/pypi/simple/"),
    Mirror("ustc", "中科大", "https://pypi.mirrors.ustc.edu.cn/simple/"),
    Mirror("tencent", "腾讯", "https://mirrors.cloud.tencent.com/pypi/simple"),
    Mirror("huawei", "华为", "https://repo.huaweicloud.com/repository/pypi/simple"),
)


def mirror(key: str) -> Mirror | None:
    """按键取镜像定义；未知键返回 None。"""
    return next((m for m in MIRRORS if m.key == key), None)


def config_path() -> Path:
    """pip 配置文件位置：PIP_CONFIG_FILE 优先，其余按平台默认位置。"""
    custom = os.environ.get("PIP_CONFIG_FILE", "").strip()
    if custom:
        return Path(custom).expanduser()
    if sys.platform == "win32":
        base = os.environ.get("APPDATA", "").strip()
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
        return root / "pip" / "pip.ini"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "pip" / "pip.conf"
    base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return (Path(base) if base else Path.home() / ".config") / "pip" / "pip.conf"


def env_override() -> str:
    """PIP_INDEX_URL 会盖过配置文件；非空说明当前生效的是环境变量。"""
    return os.environ.get("PIP_INDEX_URL", "").strip()


def _read(path: Path) -> tuple[list[str], str, str]:
    """返回 (按行拆分的文本, 编码, 换行符)；文件不存在或不可读时按空文件处理。"""
    try:
        raw = path.read_bytes()
    except OSError:
        return [], "utf-8", "\n"
    newline = "\r\n" if b"\r\n" in raw else "\n"
    for enc in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(enc).splitlines(), enc, newline
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace").splitlines(), "latin-1", newline


def _line_key(line: str) -> str:
    """取 ini 行的键（小写）；注释、节名与无键行返回空串。"""
    s = line.strip()
    if not s or s[0] in "#;[":
        return ""
    for sep in ("=", ":"):
        if sep in s:
            return s.split(sep, 1)[0].strip().lower()
    return ""


def _urls(lines: list[str]) -> dict[str, str]:
    """各节里的 index-url：{节名: 值}，只认 [global] 与 [install]。"""
    out: dict[str, str] = {}
    scope = ""
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            scope = s[1:-1].strip().lower()
            continue
        if scope not in _SCOPES or _line_key(s) not in _KEY_NAMES:
            continue
        sep = "=" if "=" in s else ":"
        out[scope] = s.partition(sep)[2].strip()
    return out


def _strip_index(lines: list[str]) -> list[str]:
    """删掉各节中的 index-url，其余行（含注释与空行）原样保留。"""
    out: list[str] = []
    scope = ""
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            scope = s[1:-1].strip().lower()
            out.append(line)
            continue
        if scope in _SCOPES and _line_key(s) in _KEY_NAMES:
            continue
        out.append(line)
    return out


def _with_index(lines: list[str], url: str) -> list[str]:
    """在 [global] 末尾写入 index-url；没有该节就在文件末尾新建。"""
    entry = f"index-url = {url}"
    for i, line in enumerate(lines):
        if line.strip().lower() != "[global]":
            continue
        end = i + 1
        while end < len(lines) and not lines[end].strip().startswith("["):
            end += 1
        insert = end
        while insert > i + 1 and not lines[insert - 1].strip():
            insert -= 1
        return lines[:insert] + [entry] + lines[insert:]

    tail = [ln for ln in lines]
    while tail and not tail[-1].strip():
        tail.pop()
    if tail:
        tail.append("")
    return tail + ["[global]", entry]


def configured_url() -> str:
    """配置文件里实际生效的 index-url；未配置时返回空串。"""
    urls = _urls(_read(config_path())[0])
    return urls.get("global") or urls.get("install") or ""


def current() -> str:
    """当前选中的镜像键；配置里不是内置镜像时返回空串。"""
    url = configured_url()
    if not url:
        return DEFAULT_KEY
    norm = _norm(url)
    return next((m.key for m in MIRRORS if m.url and _norm(m.url) == norm), "")


def _norm(url: str) -> str:
    return url.strip().rstrip("/").lower()


def apply(key: str) -> bool:
    """把选中的镜像写进 pip 配置；成功返回 True。

    只动 index-url 这一项，其它键、注释与节顺序保持原样，
    这样用户手写的 extra-index-url、timeout 等不会被抹掉。
    """
    item = mirror(key)
    if item is None:
        return False
    path = config_path()
    lines, enc, newline = _read(path)
    new_lines = _strip_index(lines)
    if item.url:
        new_lines = _with_index(new_lines, item.url)
    elif not new_lines:
        return True       # 本来就是官方源，且没有配置文件可写

    body = newline.join(new_lines)
    if body:
        body += newline
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        enc_out = "utf-8" if enc == "utf-8-sig" else enc
        # 直接写字节：文本模式会把 \n 再翻成 \r\n，把已有的换行翻成 \r\r\n
        tmp.write_bytes(body.encode(enc_out, "replace"))
        os.replace(tmp, path)
    except (OSError, LookupError):
        return False
    return True
