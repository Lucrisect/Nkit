"""
本地提交热力
扫各个仓库的提交日期，供工作台的「提交热力」使用。

只读本地 git（`log --all`），不发网络请求；结果按仓库落盘缓存，refs 没变
就复用，避免每次回到工作台都重走一遍历史。日期按提交自带的时区偏移归格，
和 GitHub 的算法一致——用 UTC 取日会让跨零点的提交错一天。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Signal

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_TIMEOUT = 20.0                 # 单个仓库的上限：巨仓也不能卡住整轮统计
_PATH = Path.home() / ".nkit" / "commits.json"
_ISO = "%aI"                    # 作者日期，带 +08:00 这类偏移


@dataclass(frozen=True)
class Heat:
    """一张热力图的数据与摘要。days 的键是带本地时区的自然日。"""

    days: dict = field(default_factory=dict)      # {date: 当天提交数}
    total: int = 0                                # 提交总数
    active: int = 0                               # 有提交的天数
    streak: int = 0                               # 当前连续天数（昨天也算在连续性里）
    longest: int = 0                              # 最长连续天数
    by_repo: dict = field(default_factory=dict)   # {date: {仓库名: 当天提交数}}

    def count(self, day: dt.date) -> int:
        return self.days.get(day, 0)

    def repos_on(self, day: dt.date) -> list[tuple[str, int]]:
        """当天有提交的仓库，提交多的在前；同数按名字排，顺序稳定。"""
        row = self.by_repo.get(day) or {}
        return sorted(row.items(), key=lambda kv: (-kv[1], kv[0].lower()))


# ---------------- 解析 ----------------

def parse_dates(text: str, since: dt.date | None = None,
                today: dt.date | None = None) -> dict:
    """把 `%aI` 的行解析成 {日期: 次数}。

    - 按提交自带偏移取日，不用 UTC；
    - 未来时间戳（时钟错了的提交）钳到今天，免得格子里出现「明天」；
    - 早于 since 的丢弃，缓存因此不会随历史无限长。
    """
    today = today or dt.date.today()
    days: dict = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            stamp = dt.datetime.fromisoformat(line)
        except ValueError:
            continue
        day = stamp.date()
        if day > today:
            day = today
        if since is not None and day < since:
            continue
        days[day] = days.get(day, 0) + 1
    return days


def summarize(days: dict, today: dt.date | None = None,
              by_repo: dict | None = None) -> Heat:
    """按日计数算出总数、活跃天数与连续天数。"""
    today = today or dt.date.today()
    ordered = sorted(d for d, n in days.items() if n > 0)
    total = sum(days.values())
    longest = run = 0
    prev = None
    for day in ordered:
        run = run + 1 if prev is not None and (day - prev).days == 1 else 1
        longest = max(longest, run)
        prev = day
    # 当前连续：从今天或昨天往前数，今天还没提交不该把火苗掐掉
    streak = 0
    cursor = today if today in days else today - dt.timedelta(days=1)
    while days.get(cursor, 0) > 0:
        streak += 1
        cursor -= dt.timedelta(days=1)
    return Heat(days=dict(days), total=total, active=len(ordered),
                streak=streak, longest=longest, by_repo=dict(by_repo or {}))


# ---------------- 读 git ----------------

def _git(repo: Path, *args: str, timeout: float = _TIMEOUT) -> str | None:
    """执行 git 子命令并返回 stdout；失败（含无 git）返回 None。"""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=_CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def refs_signature(repo: Path) -> str:
    """所有 ref 指向的 commit 集合指纹：它不变，提交历史就没有新增。"""
    out = _git(repo, "for-each-ref", "--format=%(objectname)")
    if out is None:
        return ""
    digest = hashlib.sha1()
    for line in sorted({x.strip() for x in out.splitlines() if x.strip()}):
        digest.update(line.encode())
    return digest.hexdigest()[:16]


def repo_days(repo: Path, since: dt.date | None = None) -> dict:
    """单个仓库的 {日期字符串: 次数}；缓存要能直接进 JSON，所以键是 ISO 文本。"""
    args = ["log", "--all", f"--pretty=format:{_ISO}"]
    if since is not None:
        args.insert(1, f"--since={since.isoformat()}")
    out = _git(repo, *args)
    return {day.isoformat(): n for day, n in parse_dates(out or "", since=since).items()}


# ---------------- 缓存 ----------------

def _load_cache() -> dict:
    try:
        data = json.loads(_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"v": 1, "repos": {}}
    if not isinstance(data, dict) or not isinstance(data.get("repos"), dict):
        return {"v": 1, "repos": {}}
    return data


def _save_cache(data: dict) -> None:
    """原子写：写一半被杀掉也不会留下半个 JSON；写不成只当没有缓存。"""
    try:
        _PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = _PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, _PATH)
    except (OSError, TypeError, ValueError):
        pass


def _merge(entries, since: dt.date | None) -> tuple[dict, dict]:
    """把各仓库的 {ISO: 次数} 合并成（按日总数, 按日分仓库数）。

    缓存本来就是「每个仓库一份按天计数」，所以拆出「当天哪些仓库在提交」
    不需要多扫一次 git，只是把合并结果多记一层。
    """
    merged: dict = {}
    by_repo: dict = {}
    for name, days in entries:
        for key, count in (days or {}).items():
            try:
                day = dt.date.fromisoformat(key)
            except (TypeError, ValueError):
                continue
            if since is not None and day < since:
                continue
            count = int(count)
            merged[day] = merged.get(day, 0) + count
            if count > 0:
                row = by_repo.setdefault(day, {})
                row[name] = row.get(name, 0) + count
    return merged, by_repo


def collect(repos: list[Path], since: dt.date | None = None,
            use_cache: bool = True) -> Heat:
    """统计一批仓库；refs 未变的仓库直接吃缓存，只对变动过的仓库跑 git。"""
    cache = _load_cache() if use_cache else {"v": 1, "repos": {}}
    old = cache.get("repos") or {}
    fresh: dict = {}
    for repo in repos:
        key = str(repo)
        signature = refs_signature(repo)
        entry = old.get(key)
        if (signature and isinstance(entry, dict) and entry.get("refs") == signature
                and isinstance(entry.get("days"), dict)):
            fresh[key] = entry
            continue
        fresh[key] = {"refs": signature, "days": repo_days(repo, since)}
    if use_cache:
        cache["repos"] = fresh          # 顺带清掉已经不存在的仓库
        _save_cache(cache)
    # 悬停要说「哪个仓库」，取目录名即可；两个同名仓库的计数会并到一起，
    # 但这只影响气泡里的署名，不影响总数
    entries = [(Path(key).name or key, e.get("days")) for key, e in fresh.items()]
    days, by_repo = _merge(entries, since)
    return summarize(days, by_repo=by_repo)


# ---------------- 服务 ----------------

class ContribService(QObject):
    """全局提交统计：一个后台线程，工作台订阅结果。

    扫描在 Python 线程里跑（和 hwinfo 一样），结果通过信号回到 GUI 线程。
    """

    ready = Signal(object)          # Heat

    def __init__(self, parent=None):
        super().__init__(parent)
        self._heat: Heat | None = None
        self._sig = None
        self._thread: threading.Thread | None = None

    def heat(self) -> Heat | None:
        return self._heat

    def scanning(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def ensure(self, repos, since: dt.date, force: bool = False) -> bool:
        """仓库与起始日都没变时返回 True（结果已在手），否则起一次后台统计。"""
        sig = (tuple(str(p) for p in repos), since)
        if not force and sig == self._sig:
            return self._heat is not None
        if self.scanning():
            return False
        self._sig = sig
        self._thread = threading.Thread(
            target=self._run, args=(list(repos), since, force), daemon=True)
        self._thread.start()
        return False

    def _run(self, repos, since: dt.date, force: bool):
        try:
            heat = collect(repos, since, use_cache=not force)
        except Exception:
            heat = Heat()
        self._heat = heat
        self.ready.emit(heat)


_service: ContribService | None = None


def contrib_service() -> ContribService:
    global _service
    if _service is None:
        _service = ContribService()
    return _service
