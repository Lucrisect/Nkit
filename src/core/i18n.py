"""
界面文案国际化
中文原文为键，支持中英文热切换。
Copyright (c) 2026 Lucrisect.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

from PySide6.QtCore import QLocale

from . import store

LANG_ZH = "zh_CN"
LANG_EN = "en_US"
LANG_SYSTEM = "system"
LANGUAGES = (LANG_ZH, LANG_EN, LANG_SYSTEM)

# 中文原文 → 英文，缺少条目时回退中文原文
_EN: dict[str, str] = {
    # ---- 常规 / 导航 ----
    "导航": "Navigation",
    "首页": "Home",
    "仓库": "Repos",
    "推送": "Push",
    "仓库列表": "Repository list",
    "来源列表": "Source list",
    "拉取": "Pull",
    "设置": "Settings",
    "关于": "About",
    "配置": "Config",
    "全局 Git 用户身份，点击数值即可修改":
        "Global Git identity — click a value to edit",
    "常规": "General",
    "通用": "General",
    "显示语言": "Language",
    "个性化": "Appearance",
    "界面风格": "Interface style",
    "深浅色模式": "Color mode",
    "安全": "Security",
    "敏感操作二次校验（Beta）": "Verification for sensitive actions (Beta)",
    "关闭": "Off",
    "开启": "On",
    "简体中文": "简体中文",
    "跟随系统": "System",
    "macOS 风格": "macOS",
    "Win11 系统风格": "Win11",
    "浅色": "Light",
    "深色": "Dark",
    "个性化外观与行为": "Appearance and behaviour",
    "自定义功能待填充": "Custom feature placeholder",
    "内容占位区 — 可在此放入自定义功能模块":
        "Placeholder area — custom modules can go here",

    # ---- 首页 / 工作台 ----
    "工作台": "Workbench",
    "系统": "System",
    "当前状态一览，各功能从左侧进入":
        "Current status overview; open features from the sidebar",
    "系统资源实时占用，点右上角大头针固定到工作台":
        "Live resource usage — pin a metric to your workbench",
    "暂无关注项": "Nothing to show",
    "系统资源": "System resources",
    "过去 60 秒": "Last 60s",
    "内存": "Memory",
    "显卡": "GPU",
    "显存": "VRAM",
    "磁盘": "Disk",
    "网络": "Network",
    "读": "Read",
    "写": "Write",
    "下行": "Down",
    "上行": "Up",
    "不可用": "Unavailable",
    "仓库总数": "Repositories",
    "不一致": "Diverged",
    "状态": "Status",
    "还没有添加": "Not added yet",
    "到「仓库」页添加仓库或文件夹": "Add repositories or folders on the Sources page",
    "待推送": "Pending",
    "本地/远程不一致": "Diverged",
    "未配置远程": "No remote",
    "还没有添加仓库，到「仓库」页添加仓库或文件夹":
        "No repositories yet. Add repositories or folders on the Repos page.",
    "正在扫描 {n} 个来源…": "Scanning sources ({n})…",
    "{sources} 个来源 · 共 {repos} 个仓库":
        "Sources: {sources} · Repos: {repos}",
    "用户配置": "User configuration",
    "用户名": "Username",
    "邮箱": "Email",
    "未配置": "Not set",
    "点击数值即可修改": "Click a value to edit",
    "修改后写入全局配置：git config --global <键> <值>":
        "Changes are written globally: git config --global <key> <value>",
    "内容不能为空，未修改": "Value cannot be empty; unchanged",
    "已保存": "Saved",
    "保存失败，请检查 git 是否可用":
        "Save failed. Check that git is available.",
    "环境": "Environment",
    "包管理器与开发工具的全局配置，选择后立即生效":
        "Global settings for package managers and developer tools; applied on click",
    "pip 镜像源": "pip index mirror",
    "用户身份": "Identity",
    "当前 index-url": "Current index-url",
    "写入位置": "Config file",
    "（官方默认）": " (official default)",
    "选择后立即写入配置文件，新开的 pip 命令即刻生效":
        "Written to the config file on click; new pip commands use it right away",
    "当前是自定义源，未被内置选项覆盖":
        "Custom index — not covered by the built-in options",
    "默认": "PyPI",
    "清华": "TUNA",
    "阿里": "Aliyun",
    "中科大": "USTC",
    "腾讯": "Tencent",
    "华为": "Huawei",
    "环境变量 PIP_INDEX_URL 正在覆盖配置，切换不会生效":
        "PIP_INDEX_URL overrides this config file, so switching has no effect",
    "当前为自定义源：{url}": "Custom index: {url}",
    "写入失败，请检查配置文件是否可写":
        "Write failed. Check that the config file is writable.",
    "已切换到{label}源，新开的 pip 命令即刻生效":
        "Switched to {label}; new pip commands use it right away",
    "已恢复官方默认源": "Restored the official default index",

    # ---- 仓库页 ----
    "添加仓库": "Add repository",
    "还没有添加仓库": "No repositories added",
    "选择仓库或文件夹添加，也可直接把目录拖入窗口":
        "Choose a repository or folder, or drag a folder into the window",
    "添加仓库或目录（也可直接拖入），推送页会汇总显示其中的所有仓库":
        "Add repositories or folders (or drag them in); the Push page aggregates every repository inside",
    "尚未添加仓库或目录": "No repositories or folders added",
    "正在扫描 · 已添加 {n} 项": "Scanning · {n} items",
    "已添加 {n} 项": "Items added: {n}",
    "目录": "Folder",
    "扫描中…": "Scanning…",
    "{n} 个仓库": "Repos: {n}",
    "选择仓库或文件夹": "Select a repository or folder",
    "打开仓库详情：配置远程、推送与拉取":
        "Open repository details: remotes, push and pull",

    # ---- 推送页 ----
    "汇总「仓库」页登记的所有来源":
        "All sources from the Repos page",
    "还没有仓库": "No repositories yet",
    "选择一个目录，扫描其中所有 Git 仓库":
        "Choose a folder to scan for Git repositories",
    "选择目录": "Choose folder",
    "刷新": "Refresh",
    "未推送": "Not pushed",
    "已同步": "Up to date",
    "未配置远程仓库": "No remote configured",
    "{remote} · 新分支": "{remote} · new branch",
    "正在扫描目录…": "Scanning folders…",
    "正在查找其中的 Git 仓库": "Looking for Git repositories",
    "没有找到 Git 仓库": "No Git repositories found",
    "换一个目录试试，其中不含含 .git 的文件夹":
        "Try another folder; this one has no folders containing .git",
    "还没有添加仓库目录": "No repository folders added",
    "到「仓库」页添加仓库或文件夹后再回来":
        "Add repositories or folders on the Repos page, then come back",
    "尚未添加仓库目录": "No repository folders added",
    "{sources} 个来源 · {repos} 个仓库":
        "Sources: {sources} · Repos: {repos}",
    "推送到": "Push to",
    "没有需要推送的远程": "No remotes to push to",
    "即将推送 {n} 个提交": "About to push {n} commits",
    "当前分支：{branch}": "Current branch: {branch}",
    "选择操作以继续": "Choose an action to continue",
    "正在推送到 {remote}…": "Pushing to {remote}…",
    "正在等待系统身份验证…": "Waiting for system verification…",
    "Nkit：请验证身份以继续推送":
        "Nkit: verify your identity to continue pushing",
    "验证调用失败：{err}": "Verification call failed: {err}",
    "{msg}，可重新验证或取消": "{msg}. Verify again or cancel.",
    "验证通过，正在推送到 {remote}…": "Verified. Pushing to {remote}…",
    "无法启动 git，请确认已安装并加入 PATH":
        "Unable to start git. Make sure it is installed and in PATH.",
    "git 命令执行超时": "git command timed out",
    "推送成功，{remote}/{branch} 已更新":
        "Push succeeded. {remote}/{branch} updated.",
    "推送失败：{reason}": "Push failed: {reason}",
    "未知错误": "Unknown error",

    # ---- 仓库详情 ----
    "仓库详情": "Repository details",
    "返回": "Back",
    "返回仓库列表（Esc）": "Back to repository list (Esc)",
    "从「仓库」页点开一个仓库":
        "Open a repository from the Repos page",
    "未加载仓库": "No repository loaded",
    "状态": "Status",
    "无法读取该仓库": "Cannot read repository",
    "无法读取该仓库：目录不存在或不是 git 仓库":
        "Cannot read this repository: the folder is missing or not a git repository",
    "当前分支": "Current branch",
    "工作区": "Working tree",
    "有未提交改动": "Uncommitted changes",
    "干净": "Clean",
    "批量推送目标": "Bulk push targets",
    "游离 HEAD · {n} 个远程": "Detached HEAD · Remotes: {n}",
    "分支 {branch} · {n} 个远程 · 推送目标 {targets}":
        "Branch {branch} · Remotes: {n} · Targets: {targets}",
    "打开目录": "Open folder",
    "在资源管理器中打开仓库目录":
        "Open the repository folder in Explorer",
    "抓取全部": "Fetch all",
    "git fetch --prune（刷新所有远程的领先/落后统计）":
        "git fetch --prune (refresh ahead/behind for all remotes)",
    "重新读取本地状态（不发网络请求）":
        "Reload local state (no network requests)",
    "远程仓库": "Remotes",
    "点击条目=批量推送目标，星标=当前分支上游远程":
        "Click a row = bulk push target, star = upstream remote of the branch",
    "点击条目加入或移出批量推送目标":
        "Click the row to add or remove it from bulk push targets",
    "添加远程": "Add remote",
    "当前分支上游远程（点击星标可取消）":
        "Upstream remote of the current branch (click the star to clear)",
    "点击星标设为当前分支上游远程":
        "Click the star to set as the upstream remote of the current branch",
    "当前处于游离 HEAD，无法设置上游":
        "Detached HEAD: cannot set an upstream",
    "设置上游远程失败：{err}":
        "Failed to set the upstream remote: {err}",
    "已将 {name} 设为当前分支上游远程":
        "Set {name} as the upstream remote of the current branch",
    "已取消上游远程": "Cleared the upstream remote",
    "推送全部目标": "Push all targets",
    "选中远程即可推送、拉取；圆点用于批量推送目标":
        "Select a remote to push or pull; dots mark bulk push targets",
    "还没有远程仓库。点击右上角「添加远程」填写名称与地址，之后就能在这里推送、拉取。":
        "No remotes yet. Click “Add remote” at the top right, enter a name and URL, "
        "and you can push and pull here.",
    "抓取": "Fetch",
    "编辑": "Edit",
    "删除": "Delete",
    "推送当前分支到该远程": "Push the current branch to this remote",
    "git pull --ff-only（只允许快进）": "git pull --ff-only (fast-forward only)",
    "修改远程地址": "Change the remote URL",
    "移除该远程（需再次点击确认）":
        "Remove this remote (click again to confirm)",
    "名称，例如 origin": "Name, e.g. origin",
    "地址，例如 https://github.com/user/repo.git":
        "URL, e.g. https://github.com/user/repo.git",
    "取消": "Cancel",
    "保存": "Save",
    "远程名称只能包含字母、数字、点、下划线与连字符":
        "Remote names may only contain letters, digits, dots, underscores and hyphens",
    "请填写远程地址": "Enter the remote URL",
    "更新失败：{err}": "Update failed: {err}",
    "已更新 {name} 的地址": "Updated the URL of {name}",
    "已存在名为 {name} 的远程": "A remote named {name} already exists",
    "添加失败：{err}": "Failed to add: {err}",
    "已添加远程 {name}": "Added remote {name}",
    "再次点击「删除」以移除远程 {name}":
        "Click “Delete” again to remove remote {name}",
    "删除失败：{err}": "Failed to delete: {err}",
    "已移除远程 {name}": "Removed remote {name}",
    "远程分支引用": "Remote branch refs",
    "仅删除本地保存的引用，不影响远端仓库":
        "Removes only local refs; the remote repository is untouched",
    "没有本地保存的远程分支引用。":
        "No remote branch refs stored locally.",
    "删除本地保存的该远程分支引用（不动远端）":
        "Delete this locally stored remote branch ref (remote untouched)",
    "再次点击「删除」以移除本地引用 {ref}":
        "Click “Delete” again to remove local ref {ref}",
    "已移除本地引用 {ref}": "Removed local ref {ref}",
    "不是有效的远程分支引用": "Not a valid remote branch ref",
    "无法打开目录": "Cannot open the folder",
    "当前处于游离 HEAD，无法推送": "Cannot push in detached HEAD state",
    "还没有选择批量推送目标": "No bulk push targets selected",
    "Nkit：请验证身份以继续推送":
        "Nkit: verify your identity to continue pushing",
    "{msg}，可重新推送": "{msg}. You can push again.",
    "推送完成，推送目标已全部更新":
        "Push complete. All targets are updated.",
    "正在推送到 {name}…": "Pushing to {name}…",
    "推送到 {name} 失败：{reason}": "Failed to push to {name}: {reason}",
    "正在抓取 {name}…": "Fetching {name}…",
    "抓取失败：{err}": "Fetch failed: {err}",
    "抓取完成，远端状态已更新": "Fetch complete. Remote status updated.",
    "当前处于游离 HEAD，无法拉取": "Cannot pull in detached HEAD state",
    "正在从 {name} 拉取 {branch}…": "Pulling {branch} from {name}…",
    "已从 {name} 拉取 {branch}": "Pulled {branch} from {name}",
    "拉取失败：{err}": "Pull failed: {err}",
    "正在执行 git 操作，请稍候":
        "A git operation is running. Please wait.",
    "远端有新的提交，请先拉取": "The remote has new commits. Pull first.",
    "没有推送权限，请检查凭据": "No push permission. Check your credentials.",

    # ---- 设置分类副标题 ----
    "语言、退出与开机自启": "Language, exit and autostart",
    "界面风格与深浅色模式": "Interface style and colour mode",
    "敏感操作二次校验": "Verification for sensitive actions",

    # ---- 致谢 ----
    "致谢": "Acknowledgements",
    "开发者 · 合作者 · 赞助者": "Developers · Collaborators · Sponsors",
    "开发者": "Developers",
    "合作者": "Collaborators",
    "赞助者": "Sponsors",

    # ---- 关于 ----
    "应用信息与运行环境": "Application information and runtime",
    "版本 {version}": "Version {version}",
    "开发者辅助管理工具，把日常开发事务集中到一处。":
        "A developer utility that keeps everyday development tasks in one place.",
    "所有操作均在本机执行，不收集使用数据，支持后台常驻与资源监控。":
        "Everything runs locally. No usage data is collected; background tray and "
        "resource monitoring included.",
    "作者": "Author",
    "开源协议": "License",
    "运行环境": "Runtime",
    "Windows 10 / 11 · 64 位": "Windows 10 / 11 · 64-bit",
    "打开链接": "Open link",
    "点击打开链接可前往项目仓库": "Click Open link to visit the project repository",
    "检查更新": "Check for updates",
    "检查更新中…": "Checking for updates…",
    "已是最新版本（{version}）": "You're up to date ({version})",
    "检查更新失败：{err}": "Update check failed: {err}",
    "Nkit：关闭敏感操作二次校验需要验证身份":
        "Nkit: verify your identity to disable verification for sensitive actions",
    "{msg}，保护保持开启": "{msg}. Protection remains on.",
    "应用 · {name}": "Application · {name}",

    # ---- 更新对话框 ----
    "{name} 更新": "{name} Update",
    "发现新版本 {version}": "New version {version} available",
    "当前版本 {version}": "Current version {version}",
    "更新内容": "What's new",
    "暂无更新说明": "No release notes",
    "下载后会自动校验安装包并启动安装程序，安装期间程序将退出。":
        "The installer is verified automatically after download and then launched. "
        "Nkit will exit during installation.",
    "立即更新": "Update now",
    "正在连接下载地址…": "Connecting to download server…",
    "正在下载… {percent}%": "Downloading… {percent}%",
    "正在下载…": "Downloading…",
    "正在校验安装包…": "Verifying installer…",
    "正在启动安装程序…": "Starting installer…",
    "重试": "Retry",
    "更新清单为空": "Update manifest is empty",
    "无法解析更新清单中的版本号":
        "Cannot parse the version in the update manifest",
    "更新清单未提供下载地址":
        "Update manifest does not provide a download URL",
    "更新清单缺少合法的 win_sha256（需 64 位十六进制）":
        "Update manifest is missing a valid win_sha256 (64 hex digits)",
    "无法获取更新清单: {err}": "Failed to fetch update manifest: {err}",
    "无法下载安装包: {err}": "Failed to download installer: {err}",
    "安装包大小不符: 期望 {expected}，实际 {actual}":
        "Installer size mismatch: expected {expected}, got {actual}",
    "安装包校验失败（sha256 不匹配）":
        "Installer verification failed (sha256 mismatch)",
    "已取消下载": "Download cancelled",

    # ---- 系统验证 ----
    "验证通过": "Verification passed",
    "验证失败": "Verification failed",
    "验证过程出错": "Verification failed",
    "已取消验证": "Verification cancelled",
    "系统未提供可用的验证设备":
        "No verification device is available on this system",
    "当前用户尚未配置 Windows Hello":
        "Windows Hello is not configured for this user",
    "Windows Hello 已被系统策略禁用":
        "Windows Hello is disabled by system policy",
    "验证设备正忙，请稍后重试":
        "The verification device is busy. Try again later.",
    "验证失败次数过多": "Too many failed verification attempts",
    "验证调用失败：{err}": "Verification call failed: {err}",
    "验证窗口调用失败（hr={hr}）":
        "Failed to open verification window (hr={hr})",
    "获取异步状态接口失败（hr={hr}）":
        "Failed to get async status interface (hr={hr})",
    "读取验证状态失败（hr={hr}）":
        "Failed to read verification status (hr={hr})",
    "读取验证结果失败（hr={hr}）":
        "Failed to read verification result (hr={hr})",

    # ---- TCP 压制 ----
    "TCP": "TCP",
    "压制": "Block",
    "TCP压制": "TCP Block",
    "TCP 压制": "TCP Block",
    "阻断指定设备经本机热点上网":
        "Block selected devices from using the hotspot",
    "下挂实时设备": "Live devices",
    "设备变更通知": "Device notifications",
    "终端日志": "Terminal log",
    "目标设备 MAC": "Target MAC",
    "已停止": "Stopped",
    "压制中 · {n} 台生效": "Blocking · {n} active",
    "添加": "Add",
    "开始压制": "Start",
    "停止压制": "Stop",
    "手动指定目标（可选，可添加多个 MAC）":
        "Manual targets (optional, multiple MACs allowed)",
    "序号": "No.",
    "设备": "Device",
    "随机 MAC": "Random MAC",
    "未知设备": "Unknown device",
    "压制中": "Blocked",
    "正常": "Normal",
    "未发现在线设备": "No online devices found",
    "开": "On",
    "关": "Off",

    # ---- TCP 日志 ----
    "就绪：勾选下方在线设备，或手动填写目标 MAC，然后开始压制。":
        "Ready: check a device below or enter a target MAC, then start.",
    "MAC 格式不正确：应为 12 位十六进制，如 a0-02-a5-50-d3-7c。":
        "Invalid MAC: 12 hex digits expected, e.g. a0-02-a5-50-d3-7c.",
    "{mac} 已在手动目标中。": "{mac} is already a manual target.",
    "已手动加入目标 {mac}。": "Added manual target {mac}.",
    "已移除手动目标 {mac}。": "Removed manual target {mac}.",
    "正在重新扫描热点下挂设备…": "Rescanning hotspot devices…",
    "没有目标：请先勾选下挂设备，或手动添加要压制的 MAC。":
        "No targets: check a device or add a target MAC first.",
    "开始压制，共 {n} 个目标 MAC。": "Blocking started, {n} target MAC(s).",
    "正在停止压制，恢复被压制的设备…":
        "Stopping and restoring blocked devices…",
    "已停止压制，恢复 {n} 条邻居记录。":
        "Blocking stopped, {n} neighbor record(s) restored.",
    "压制线程异常：{err}": "Blocking thread error: {err}",
    "已压制 {ip}（{mac}）": "Blocked {ip} ({mac})",
    "记录被刷新，重新压制 {ip}（{mac}）":
        "Record refreshed, re-blocking {ip} ({mac})",
    "已取消压制 {ip}（{mac}）": "Unblocked {ip} ({mac})",
    "已清理 {n} 条上次运行遗留的死 MAC 记录。":
        "Cleaned {n} stale dead-MAC record(s) from a previous run.",
    "压制 {ip} 失败，请确认压制助手已获得管理员权限。":
        "Failed to block {ip}; make sure the helper has administrator rights.",
    "启动压制助手被取消，无法开始压制。":
        "Starting the helper was cancelled; blocking did not start.",
    "压制助手连接超时，请重试。": "Timed out connecting to the helper. Try again.",
    "压制助手已断开，请重新开始压制。":
        "The helper disconnected. Start blocking again.",

    # ---- 首页 TCP 卡片 ----
    "运行状态": "Status",
    "热点设备": "Hotspot devices",
    "已压制": "Blocked",
    "最近刷新": "Last update",

    # ---- 托盘 / 设置 / 自启 ----
    "显示主界面": "Show window",
    "退出程序": "Quit",
    "程序已最小化到托盘，压制仍在后台运行。":
        "Minimized to tray; blocking keeps running in the background.",
    "设备上线": "Device connected",
    "设备下线": "Device disconnected",
    "退出时行为": "On window close",
    "缩到托盘": "Minimize to tray",
    "开机自启": "Launch at startup",
    "开机自启设置失败，请检查计划任务。":
        "Failed to update the startup task.",

    # ---- 拓展 / 工具箱 ----
    "拓展": "Extensions",
    "工具箱": "Toolbox",
    "拓展功能集合，选一个工具开始": "A set of extra tools — pick one to start",
    "可用工具": "Available tools",
    "GitHub 下载器": "GitHub downloader",
    "粘贴链接，自动套用加速前缀后交给浏览器下载":
        "Paste a link, apply an accelerator prefix and download in your browser",
    "粘贴 GitHub 链接，套用加速前缀后交给浏览器下载":
        "Paste a GitHub link, apply an accelerator prefix and open it in your browser",
    "加速链": "Accelerator",
    "下载链接": "Download link",
    "粘贴 GitHub 文件或 Release 下载链接":
        "Paste a GitHub file or release download link",
    "支持 github.com、raw.githubusercontent.com 等下载链接":
        "Works with github.com, raw.githubusercontent.com and similar links",
    "复制链接": "Copy link",
    "浏览器打开": "Open in browser",
    "已复制到剪贴板": "Copied to clipboard",
    "已在浏览器中打开": "Opened in your browser",
    "请粘贴有效的 GitHub 链接": "Paste a valid GitHub link first",
    "插件列表": "Plugin list",
    "MSIX 图标生成": "MSIX icon generator",
    "拖入一张 PNG，一次生成 40 张 MSIX 打包图标":
        "Drop a PNG to generate 40 MSIX packaging icons at once",
    "按商店打包规范生成全套尺寸图标":
        "Generate the full icon set required by the Store package spec",
    "拖拽 PNG 图片到此处": "Drop a PNG image here",
    "也可以点击选择图片": "or click to choose an image",
    "点击或拖入可更换图片": "Click or drop another image to replace",
    "选择 PNG 图片": "Choose a PNG image",
    "已选择: {name}": "Selected: {name}",
    "提示：选择较大尺寸的源图片效果最佳":
        "Tip: larger source images produce better results",
    "文件名前缀": "File name prefix",
    "如: myapp": "e.g. myapp",
    "清除": "Clear",
    "选择保存位置并生成图标": "Choose location and generate icons",
    "等待中…": "Waiting…",
    "转换中…": "Converting…",
    "请先拖入 PNG 图片": "Please drop a PNG image first",
    "请输入文件名前缀": "Please enter a file name prefix",
    "成功生成 {count} 张图标 · 保存至: {path}":
        "Generated {count} icons · Saved to: {path}",
    "生成失败: {error}": "Generation failed: {error}",

    # ---- 插件 ----
    "插件": "Plugins",
    "安装与更新扩展工具，安装状态保存在本机":
        "Install and update extended tools; install state is stored locally",
    "正在获取插件清单…": "Fetching plugin list…",
    "暂无可用插件": "No plugins available",
    "共 {count} 个插件": "{count} plugins",
    "版本 {version}": "Version {version}",
    "可更新": "Update available",
    "已安装": "Installed",
    "未安装": "Not installed",
    "图片加载中…": "Loading image…",
    "暂无预览图": "No preview image",
    "图片加载失败": "Failed to load image",
    "插件详情": "Plugin details",
    "版本 {version} · {status}": "Version {version} · {status}",
    "安装位置: {path}": "Install location: {path}",
    "安装": "Install",
    "更新到 {version}": "Update to {version}",
    "卸载": "Uninstall",
    "再次点击确认卸载": "Click again to confirm",
    "正在下载并安装…": "Downloading and installing…",
    "正在下载…": "Downloading…",
    "正在下载 {percent}%": "Downloading {percent}%",
    "正在安装…（如弹出提示请允许管理员权限）":
        "Installing… (allow the administrator prompt if it appears)",
    "正在卸载…（如弹出提示请允许管理员权限）":
        "Uninstalling… (allow the administrator prompt if it appears)",
    "正在卸载…": "Uninstalling…",
    "操作失败: {err}": "Operation failed: {err}",
    "操作成功": "Done",
    "无法获取插件清单: {err}": "Failed to fetch plugin list: {err}",
    "插件清单未提供下载地址": "The plugin manifest has no download URL",
    "无法下载插件: {err}": "Failed to download the plugin: {err}",
    "已取消下载": "Download cancelled",
    "插件校验失败（sha256 不匹配）":
        "Plugin verification failed (sha256 mismatch)",
    "已取消管理员授权": "Administrator authorization was cancelled",
    "无法请求管理员权限（错误码 {code}）":
        "Failed to request administrator permission (error {code})",
    "当前系统不支持自动提权": "Automatic elevation is not supported on this system",
    "等待管理员操作超时": "Timed out waiting for the administrator operation",
    "源文件校验失败": "Source file verification failed",
    "目标不是文件": "Target is not a file",
    "未知的插件操作": "Unknown plugin operation",
    # ---- 提交热力 ----
    "提交活动": "Commit activity",
    "正在统计提交…": "Counting commits…",
    "近一年 {total} 次提交 · {active} 天有提交":
        "{total} commits in the last year · {active} days",
    "连续 {days} 天": "{days}-day streak",
    "{count} 次提交": "{count} commits",
    "无提交": "no commits",
    "少": "Less",
    "多": "More",
}

_current = LANG_ZH
_mode = LANG_SYSTEM


def detect_system_language() -> str:
    """按系统界面语言返回 zh_CN 或 en_US。"""
    try:
        chinese = QLocale.system().language() == QLocale.Language.Chinese
    except Exception:
        chinese = False
    return LANG_ZH if chinese else LANG_EN


def resolve(mode: str | None) -> str:
    """把语言模式解析为实际生效的语言。"""
    if mode == LANG_SYSTEM:
        return detect_system_language()
    return mode if mode in (LANG_ZH, LANG_EN) else detect_system_language()


def initialize() -> str:
    """启动时初始化：配置缺失或非法时默认「跟随系统」并写入一次。"""
    global _mode, _current
    mode = store.get("language")
    if mode not in LANGUAGES:
        mode = LANG_SYSTEM
        store.set_value("language", mode)
    _mode = mode
    _current = resolve(mode)
    return _current


def set_language(mode: str) -> str:
    """切换语言模式并写回配置，返回实际生效的语言。"""
    global _mode, _current
    if mode not in LANGUAGES:
        mode = detect_system_language()
    _mode = mode
    _current = resolve(mode)
    store.set_value("language", mode)
    return _current


def language() -> str:
    return _current


def mode() -> str:
    return _mode


def is_english() -> bool:
    return _current == LANG_EN


def tr(text: str, **kwargs) -> str:
    """翻译一段中文原文；带参数时按 str.format 插值。"""
    out = _EN.get(text, text) if _current == LANG_EN else text
    return out.format(**kwargs) if kwargs else out


def language_label(value: str) -> str:
    """语言选项在设置里的显示名称。"""
    if value == LANG_ZH:
        return "简体中文"
    if value == LANG_EN:
        return "English"
    return tr("跟随系统")
