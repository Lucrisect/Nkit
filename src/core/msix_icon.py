"""
MSIX 图标生成
按微软商店打包规范把一张 PNG 生成 40 张不同尺寸与边框规格的图标。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

# 文件名模板, 画布宽, 画布高, 图标宽, 图标高, 是否留内边距
ICON_SPECS = (
    ("StoreLogo.scale-100", 50, 50, 37, 37, True),
    ("StoreLogo.scale-125", 63, 63, 47, 47, True),
    ("StoreLogo.scale-150", 75, 75, 56, 56, True),
    ("StoreLogo.scale-200", 100, 100, 75, 75, True),
    ("StoreLogo.scale-400", 200, 200, 150, 150, True),
    ("{name}-Square44x44Logo.scale-100", 44, 44, 33, 33, True),
    ("{name}-Square44x44Logo.scale-125", 55, 55, 41, 41, True),
    ("{name}-Square44x44Logo.scale-150", 66, 66, 49, 49, True),
    ("{name}-Square44x44Logo.scale-200", 88, 88, 66, 66, True),
    ("{name}-Square44x44Logo.scale-400", 176, 176, 132, 132, True),
    ("{name}-Square44x44Logo.targetsize-16", 16, 16, 16, 16, False),
    ("{name}-Square44x44Logo.targetsize-16_altform-unplated", 16, 16, 16, 16, False),
    ("{name}-Square44x44Logo.targetsize-24", 24, 24, 24, 24, False),
    ("{name}-Square44x44Logo.targetsize-24_altform-unplated", 24, 24, 24, 24, False),
    ("{name}-Square44x44Logo.targetsize-32", 32, 32, 32, 32, False),
    ("{name}-Square44x44Logo.targetsize-32_altform-unplated", 32, 32, 32, 32, False),
    ("{name}-Square44x44Logo.targetsize-48", 48, 48, 48, 48, False),
    ("{name}-Square44x44Logo.targetsize-48_altform-unplated", 48, 48, 48, 48, False),
    ("{name}-Square44x44Logo.targetsize-256", 256, 256, 256, 256, False),
    ("{name}-Square44x44Logo.targetsize-256_altform-unplated",
     256, 256, 256, 256, False),
    ("{name}-Square71x71Logo.scale-100", 71, 71, 35, 35, True),
    ("{name}-Square71x71Logo.scale-125", 89, 89, 44, 44, True),
    ("{name}-Square71x71Logo.scale-150", 107, 107, 53, 53, True),
    ("{name}-Square71x71Logo.scale-200", 142, 142, 71, 71, True),
    ("{name}-Square71x71Logo.scale-400", 284, 284, 142, 142, True),
    ("{name}-Square150x150Logo.scale-100", 150, 150, 75, 75, True),
    ("{name}-Square150x150Logo.scale-125", 188, 188, 94, 94, True),
    ("{name}-Square150x150Logo.scale-150", 225, 225, 112, 112, True),
    ("{name}-Square150x150Logo.scale-200", 300, 300, 150, 150, True),
    ("{name}-Square150x150Logo.scale-400", 600, 600, 300, 300, True),
    ("{name}-Square310x310Logo.scale-100", 310, 310, 155, 155, True),
    ("{name}-Square310x310Logo.scale-125", 388, 388, 194, 194, True),
    ("{name}-Square310x310Logo.scale-150", 465, 465, 232, 232, True),
    ("{name}-Square310x310Logo.scale-200", 620, 620, 310, 310, True),
    ("{name}-Square310x310Logo.scale-400", 1240, 1240, 620, 620, True),
    ("{name}-Wide310x150Logo.scale-100", 310, 150, 75, 75, True),
    ("{name}-Wide310x150Logo.scale-125", 388, 188, 94, 94, True),
    ("{name}-Wide310x150Logo.scale-150", 465, 225, 112, 112, True),
    ("{name}-Wide310x150Logo.scale-200", 620, 300, 150, 150, True),
    ("{name}-Wide310x150Logo.scale-400", 1240, 600, 300, 300, True),
)


def generate_icon(source_img, total_w: int, total_h: int,
                  icon_w: int, icon_h: int, has_padding: bool):
    """把源图缩放到目标规格：留边距时居中贴进透明画布，超采样后缩小降锯齿。"""
    from PIL import Image

    scale = 4
    canvas = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))
    if has_padding:
        sw, sh = icon_w * scale, icon_h * scale
        super_canvas = Image.new("RGBA", (total_w * scale, total_h * scale), (0, 0, 0, 0))
        icon = source_img.resize((sw, sh), Image.Resampling.LANCZOS)
        super_canvas.paste(icon, ((total_w * scale - sw) // 2, (total_h * scale - sh) // 2),
                           icon)
        canvas = super_canvas.resize((total_w, total_h), Image.Resampling.LANCZOS)
    else:
        canvas = source_img.resize((total_w * scale, total_h * scale),
                                   Image.Resampling.LANCZOS)
        canvas = canvas.resize((total_w, total_h), Image.Resampling.LANCZOS)
    return canvas


def generate_icons(source_path: str, name_prefix: str, output_dir: str) -> int:
    """在输出目录生成 Assets 文件夹与全部图标，返回生成数量。"""
    from PIL import Image

    source = Image.open(source_path).convert("RGBA")
    assets = Path(output_dir) / "Assets"
    assets.mkdir(parents=True, exist_ok=True)
    for template, total_w, total_h, icon_w, icon_h, padding in ICON_SPECS:
        filename = template.replace("{name}", name_prefix) + ".png"
        icon = generate_icon(source, total_w, total_h, icon_w, icon_h, padding)
        icon.save(assets / filename, "PNG", dpi=(96, 96))
    return len(ICON_SPECS)


class IconWorker(QThread):
    """后台生成图标，避免大批量缩放阻塞界面。"""

    done = Signal(int, str)   # 数量, Assets 目录
    failed = Signal(str)

    def __init__(self, source_path: str, name_prefix: str, output_dir: str, parent=None):
        super().__init__(parent)
        self._source = source_path
        self._prefix = name_prefix
        self._output = output_dir

    def run(self):
        try:
            count = generate_icons(self._source, self._prefix, self._output)
            self.done.emit(count, str(Path(self._output) / "Assets"))
        except Exception as exc:
            self.failed.emit(str(exc))
