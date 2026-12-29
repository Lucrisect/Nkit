# Nkit

<div align="center">
<img src="https://img.shields.io/badge/Version-R1.0.0.0-a4552e?style=flat-square&labelColor=3b3b3b" alt="Version"> <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-a4552e?style=flat-square&labelColor=3b3b3b" alt="Platform"> <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-a4552e?style=flat-square&labelColor=3b3b3b" alt="License"></a> <img src="https://img.shields.io/badge/Stack-Python%20%2F%20PySide6%20%2F%20Nuitka-a4552e?style=flat-square&labelColor=3b3b3b" alt="Stack"> <img src="https://img.shields.io/badge/Languages-%E4%B8%AD%E6%96%87%20%2F%20English-a4552e?style=flat-square&labelColor=3b3b3b" alt="Languages">
</div>

**Nkit is a local utility for developers.**

It brings everyday development chores into one place: check system resources, repository status and commit activity on the Workbench; manage remotes, pushes and pulls for local Git repositories; set your global Git identity and pip index mirror; and use toolbox tools such as MSIX icon generation, TCP blocking and GitHub download acceleration. Core operations run locally and data stays on your machine.

[简体中文](README.md) · [English](README.en.md) · [Changelog](CHANGELOG.md) · [GitHub](https://github.com/Lucrisect/Nkit) · [EULA](EULA.md) · [Privacy Policy](PRIVACY.md)

## Features

### Workbench

- Live **system resources** (CPU, memory, GPU, VRAM, disk and network, plotted over the last 60 seconds); click the pin at the top-right of a card to keep that metric on the Workbench.
- Summarises registered repository sources, pending and diverged status, and shows **commit activity** (commits in the last year, active days and current streak).
- While TCP blocking is running, shows its status, connected device count and last refresh time.
- When no repositories are added yet, it points you to the Repos page.

### System

- **Status**: all six system resource charts in full, plus the current OS name, version and architecture.
- **Environment**: switch the pip index mirror (official PyPI / TUNA / Aliyun / USTC / Tencent / Huawei) with one click; the choice is written to your user pip config file and applies to new `pip` commands immediately. Warnings appear when `PIP_INDEX_URL` overrides the file or a custom index is in use.

### Git management

- **Config**: view and edit the global `git config --global` user name and email — click a value to edit it.
- **Repos**: register repositories or folders (drag and drop works too); Nkit scans them for Git repositories and lists each source's type, repository count and scan progress; click an entry to open **repository details**.
- **Repository details**:
  - Overview of the current branch, working tree, remotes and bulk push targets;
  - Remote management: add / change URL / remove remotes; click a row to toggle it as a bulk push target, star it to set the upstream remote of the current branch;
  - Push, pull (`--ff-only`) and fetch (`git fetch --prune`); inspect and delete locally stored remote branch refs (the remote is untouched);
  - Open the repository folder in Explorer and reload local state.
- **Push**: aggregates every source registered on the Repos page, filters by remote and pushes in bulk, showing unpushed commit counts and the current branch. When verification for sensitive actions is on, pushing asks for Windows Hello confirmation first.

### Extensions

- **Toolbox**:
  - **GitHub downloader**: paste a GitHub file or release link, choose an accelerator, then copy the prefixed link or open it in your browser;
  - **MSIX icon generator**: drop a PNG and generate all 40 Store packaging icon sizes at once;
  - **TCP block**: detects hotspot virtual adapters and connected devices; tick devices or enter target MACs to start blocking their traffic through your hotspot, and restore automatically on stop or exit.
- **Plugins**: browse, install, update and uninstall extension tools from the plugin manifest; the detail page shows a preview image, version and install location. Downloads are verified with SHA-256 and install records stay local.

### Settings, About and Acknowledgements

- **General**: UI language (Follow system / 简体中文 / English, applied immediately); behaviour on close (Quit / Minimize to tray); launch at startup (creates an at-logon scheduled task and starts in the tray).
- **Appearance**: interface style (macOS / Win11) and colour mode (Follow system / Light / Dark).
- **Security**: verification for sensitive actions (Beta); turning it off requires Windows Hello verification.
- **About**: app icon and version, author, license, email, runtime and config file path; buttons for Check for Updates, Send Feedback, Open Config Folder and Copy Version Info.
- **Acknowledgements**: a first-level Settings category right below About; lists developers / collaborators / sponsors in groups (maintained in `src/core/credits.py`; click a card to open its homepage).
- The categories in the left Settings rail (General / Appearance / Security / About / Acknowledgements) are separate pages: clicking one enters that page while the rail stays put, and the right-hand content area (including the category heading) plays a horizontal slide-out / slide-in transition.

## Getting started

- Requires Windows 10 / 11 x64.
- Download the latest `Nkit_Setup.exe` from [GitHub Releases](https://github.com/Lucrisect/Nkit/releases), run the installer, then launch Nkit from the Start menu or the desktop shortcut.
- Nkit is distributed as a built exe — no Python installation is needed. Git features require Git to be installed and available on `PATH`.
- Starting TCP blocking asks for administrator rights (used to modify the hotspot adapter's neighbour table).

## Controls

| Context | Controls |
| --- | --- |
| Main window | The left rail switches pages grouped as Navigation / System / Git / Extensions; Settings stays at the bottom-left. When minimised to tray, restore from the tray menu. |
| Add repository | On the Repos page choose a repository or folder, or drag a folder into the window; every Git repository found is listed. |
| Repository details | Open a repository from the Repos page; the top buttons fetch all or reload; go back with the top-left button or `Esc`. |
| Push | On the Push page pick a remote, review the commits to push and push; complete the Windows Hello prompt when verification is enabled. |
| Settings | Pick General / Appearance / Security / About / Acknowledgements on the left — each is its own page with a slide transition on the content area. |
| Toolbox | Pick a tool to enter; MSIX accepts a dropped or chosen PNG; stopping TCP blocking restores blocked devices automatically. |

## Local data and network

Everything is stored under `~/.nkit/` (`%USERPROFILE%\.nkit\` on Windows):

| Path | Contents |
| --- | --- |
| `config.json` | UI language, style and colour mode, exit behaviour, verification, GitHub accelerator, device notifications, registered repo sources and installed plugin records |
| `commits.json` | Cached commit activity stats (read from local `git log` only, no network) |
| `plugins/` | Downloaded plugin cache |
| `updates/` | Temporary update package download directory, cleared at startup |

Nkit has no accounts and does not collect or upload personal information or usage data. Network access is used only for update checks, the plugin manifest / preview images / plugin downloads, and the Git remote operations and external links you initiate. See the [Privacy Policy](PRIVACY.md) for details.

## Project layout

```text
Nkit.py               Entry point: single instance, tray, icon and elevated helper mode
requirements.txt      Runtime and build dependencies
icon.ico / icon.png   Application icon
src/ui/               PySide6 main window, Settings (with About & Acknowledgements), feature pages and shared widgets
src/core/             Config, Git repos, system monitor, commit activity, pip mirrors, MSIX icons, TCP block, plugins, updates, theme, i18n and credits
.github/              GitHub Actions release workflow and issue template
build/                Nuitka build script, Inno Setup installer script and installer license page
LICENSE               Full license text (GPL-3.0)
EULA.md / PRIVACY.md  End-user agreement and privacy policy (Chinese)
```

Maintaining the credits list: edit `PEOPLE` in `src/core/credits.py`. Each entry takes `group` (`developer` / `collaborator` / `sponsor`), `name`, and optional `handle`, `url` and `note`; the UI lays out entries by group automatically.

## Credits and license

- Built with [Python](https://www.python.org/), [PySide6 / Qt](https://www.qt.io/) and [Nuitka](https://nuitka.net/), plus Pillow, psutil and winrt; each component keeps its own open-source license.
- Released by Lucrisect under the **GNU General Public License v3.0 or later**; see [LICENSE](LICENSE) and the [EULA](EULA.md). The full credits list lives in the app under Settings → Acknowledgements.
