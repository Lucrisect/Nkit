# Nkit

<div align="center">
<img src="https://img.shields.io/badge/%E7%89%88%E6%9C%AC-R1.0.0.0-a4552e?style=flat-square&labelColor=3b3b3b" alt="版本"> <img src="https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-Windows%2010%2F11-a4552e?style=flat-square&labelColor=3b3b3b" alt="平台"> <a href="LICENSE"><img src="https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-GPL--3.0-a4552e?style=flat-square&labelColor=3b3b3b" alt="许可证"></a> <img src="https://img.shields.io/badge/%E6%8A%80%E6%9C%AF%E6%A0%88-Python%20%2F%20PySide6%20%2F%20Nuitka-a4552e?style=flat-square&labelColor=3b3b3b" alt="技术栈"> <img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87%20%2F%20English-a4552e?style=flat-square&labelColor=3b3b3b" alt="语言">
</div>

**Nkit 是一个面向开发者的本机辅助管理工具。**

它把分散在日常开发中的事务集中到一处：在工作台查看系统资源、仓库状态与提交热力，管理本机 Git 仓库的远程 / 推送 / 拉取，配置全局 Git 身份与 pip 镜像源，并在工具箱里提供 MSIX 图标生成、TCP 压制与 GitHub 下载加速；核心操作在本机完成，数据保存在本机。

[简体中文](README.md) · [English](README.en.md) · [更新日志](CHANGELOG.md) · [GitHub](https://github.com/Lucrisect/Nkit) · [用户协议](EULA.md) · [隐私政策](PRIVACY.md)

## 功能特性

### 工作台

- 展示**系统资源**实时占用（CPU、内存、显卡、显存、磁盘、网络，过去 60 秒折线），点卡片右上角的大头针可把指标固定到工作台。
- 汇总已登记的仓库来源数量、未推送与不一致的仓库状态；展示**提交热力**（近一年提交数、有提交天数与连续天数）。
- 运行 TCP 压制时显示压制状态、下挂设备数与最近刷新时间。
- 还没有添加仓库时会提示到「仓库」页添加仓库或文件夹。

### 系统

- **状态**：全量展示六项系统资源，并显示当前系统名称、版本与架构。
- **环境**：一键切换 pip 镜像源（默认 PyPI / 清华 / 阿里 / 中科大 / 腾讯 / 华为），写入当前用户的 pip 配置文件，新开的 `pip` 命令立即生效；会提示 `PIP_INDEX_URL` 覆盖与自定义源。

### Git 管理

- **配置**：查看并修改全局 `git config --global` 的用户名与邮箱，点击数值即可编辑。
- **仓库**：登记仓库或文件夹（支持直接拖入窗口），程序会扫描其中的 Git 仓库，列表显示各来源的类型、仓库数量与扫描进度；点条目进入**仓库详情**。
- **仓库详情**：
  - 概览当前分支、工作区、远程数量与批量推送目标；
  - 远程管理：添加 / 修改地址 / 删除远程，点击条目切换批量推送目标，星标设置当前分支的上游远程；
  - 推送、拉取（`--ff-only`）与抓取（`git fetch --prune`），查看并清理本地保存的远程分支引用（不动远端）；
  - 在资源管理器中打开仓库目录、重新读取本地状态。
- **推送**：汇总「仓库」页登记的所有来源，按远程筛选后批量推送，显示未推送提交数与当前分支；开启敏感操作二次校验时推送前会通过 Windows Hello 验证身份。

### 拓展

- **工具箱**：
  - **GitHub 下载器**：粘贴 GitHub 文件或 Release 链接，选择加速链后套用前缀，可复制链接或在浏览器中打开；
  - **MSIX 图标生成**：拖入一张 PNG，一次生成 40 张符合商店打包规范的图标尺寸；
  - **TCP 压制**：识别本机热点虚拟网卡与下挂设备，勾选设备或手动填写目标 MAC 后开始压制，阻断指定设备经本机热点上网；停止或退出时自动恢复。
- **插件**：从插件清单浏览、安装、更新与卸载扩展工具，详情页展示预览图、版本与安装位置；安装包经 SHA-256 校验，安装记录保存在本机。

### 设置、关于与致谢

- **常规**：界面语言（跟随系统 / 简体中文 / English，立即切换）；退出时行为（退出程序 / 缩到托盘）；开机自启（创建登录时计划任务，启动后驻留托盘）。
- **个性化**：界面风格（macOS 风格 / Win11 系统风格）与深浅色模式（跟随系统 / 浅色 / 深色）。
- **安全**：敏感操作二次校验（Beta），关闭时需通过 Windows Hello 验证。
- **关于**：应用图标与版本、作者、开源协议、邮箱、运行环境、配置文件路径；提供检查更新、发送反馈、打开配置目录与复制版本信息。
- **致谢**：与「关于」同级的设置分类（排在关于下方），按开发者 / 合作者 / 赞助者分组展示名单（名单在 `src/core/credits.py` 中维护，点击卡片可打开对应主页）。
- 设置左侧的分类（常规 / 个性化 / 安全 / 关于 / 致谢）各自是一张独立页面：点击即切入该分类页，左侧分类栏保持不动，右侧内容区（含分类标题）做横向滑出 / 滑入的局部过渡。

## 快速开始

- 支持 Windows 10 / 11 x64。
- 前往 [GitHub Releases](https://github.com/Lucrisect/Nkit/releases) 下载最新的 `Nkit_Setup.exe`，运行安装程序后从开始菜单或桌面快捷方式启动。
- Nkit 以 exe 形式发行，无需安装 Python；使用 Git 相关功能需要本机已安装 Git 并加入 `PATH`。
- TCP 压制在开始时会请求管理员权限（用于修改热点网卡的邻居表记录）。

## 操作说明

| 场景 | 操作 |
| --- | --- |
| 主界面 | 左侧导航按「导航 / 系统 / Git / 拓展」分组切换页面，设置入口固定在左下角；窗口缩到托盘后可从托盘菜单恢复。 |
| 添加仓库 | 在「仓库」页选择仓库或文件夹，或直接把目录拖入窗口；扫描到多个仓库时会一并列出。 |
| 仓库详情 | 在「仓库」页点开一个仓库；顶部按钮可抓取全部或重新读取；返回列表可点左上角或按 `Esc`。 |
| 推送 | 在「推送」页选择远程，确认待推送提交后推送；开启二次校验时按系统提示完成 Windows Hello 验证。 |
| 设置 | 左侧选择「常规 / 个性化 / 安全 / 关于 / 致谢」分类，各分类是独立页面；切换时右侧内容区滑动过渡。 |
| 工具箱 | 选一个工具进入；MSIX 图标生成支持点击或拖入 PNG；TCP 压制停止后自动恢复被压制的设备。 |

## 本地数据与联网

数据目录为 `~/.nkit/`（Windows 下即 `%USERPROFILE%\.nkit\`）：

| 路径 | 内容 |
| --- | --- |
| `config.json` | 界面语言、风格与深浅色、退出行为、二次校验、GitHub 加速链、设备通知、已登记仓库来源与已安装插件记录等 |
| `commits.json` | 提交热力统计缓存（只读本地 `git log`，不联网） |
| `plugins/` | 插件下载缓存 |
| `updates/` | 更新安装包临时下载目录，启动时清空 |

程序不设账号，也不收集或上传个人信息与使用数据。联网只用于检查更新、插件清单 / 预览图 / 插件下载，以及你发起的 Git 远程操作与外部链接；详见 [隐私政策](PRIVACY.md)。

## 项目结构

```text
Nkit.py               入口：单实例、托盘、图标与提权助手模式
requirements.txt      运行与构建依赖
icon.ico / icon.png   程序图标
src/ui/               PySide6 主窗口、设置（含关于与致谢）、各功能页与通用控件
src/core/             配置、Git 仓库、系统监控、提交热力、pip 镜像源、MSIX 图标、TCP 压制、插件、更新、主题、i18n 与致谢名单
.github/              GitHub Actions 发布流水线与 issue 模板
build/                Nuitka 构建脚本、Inno Setup 安装包脚本与安装协议页
LICENSE               许可证全文（GPL-3.0）
EULA.md / PRIVACY.md  用户协议与隐私政策
```

维护致谢名单：编辑 `src/core/credits.py` 的 `PEOPLE`，每项填写 `group`（`developer` / `collaborator` / `sponsor`）、`name`，以及可选的 `handle`、`url`、`note`；界面会按分组自动排版。

## 致谢与许可

- 使用 [Python](https://www.python.org/)、[PySide6 / Qt](https://www.qt.io/)、[Nuitka](https://nuitka.net/) 构建，另使用 Pillow、psutil、winrt 等组件，各自遵循其开源许可。
- 本项目基于 **GNU General Public License v3.0 or later** 发布，版权归属 Lucrisect，详见 [LICENSE](LICENSE) 与 [用户协议](EULA.md)；完整致谢名单见程序内「设置 → 致谢」。
