class Config:
    # 应用信息
    APP_NAME = "Nkit"      # 程序名称（macOS 自绘顶栏/原生标题栏/任务栏统一显示此名）
    # 版本号（打包脚本读取此行，写入 exe/安装包版本资源）
    APP_VERSION = "1.0.0.0"
    APP_AUTHOR = "Lucrisect"
    APP_COPYRIGHT = "Copyright (c) 2026 Lucrisect"
    APP_REPO_URL = "https://github.com/Lucrisect/Nkit"

    # 更新清单托管于 GitHub Pages（首行为版本号，后跟哈希/下载地址/更新日志）
    UPDATE_URL = "https://lisseldee.github.io/version/nkit"
    # 插件清单：按块列出插件名称、版本、介绍、图片、下载地址、sha256 与安装方式
    PLUGIN_URL = "https://lisseldee.github.io/nkit/plugins"
