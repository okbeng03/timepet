"""把 device-frontend/src/assets/oubu.png 逐状态追踪为 Konva 可用的 SVG 路径数据。

用法（在仓库根目录）：
    python3 -m pip install --target .tmp/pydeps vtracer pillow
    PYTHONPATH=.tmp/pydeps python3 scripts/vectorize_oubu_pet.py

输出：device-frontend/src/components/oubu_sprite.ts
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import vtracer
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "device-frontend/src/assets/oubu.png"
OUTPUT = ROOT / "device-frontend/src/components/oubu_sprite.ts"

# 视觉稿是 3×2 网格；统一缩放到 1080×720 后按状态裁剪（已避开顶部状态标签）。
REFERENCE_SIZE = (1080, 720)
CROPS = {
    "idle": (0, 76, 360, 360),
    "listening": (360, 76, 720, 360),
    "thinking": (720, 76, 1080, 360),
    "speaking": (0, 428, 360, 720),
    "happy": (360, 428, 720, 720),
    "sad": (720, 428, 1080, 720),
}
OPEN_EYE_STATES = {"idle", "listening", "thinking"}

# 眼睛浅黄与背景、银色过于接近，直接追踪会被合并；先换成画面中不存在的洋红标记色再映射回来。
EYE_COLOR = (253, 244, 204)
EYE_MARKER = (255, 0, 255)
EYE_TOLERANCE = 26
EYE_MARKER_TOLERANCE = 90

TRACE_CONFIG = dict(
    max_colors=24,
    color_precision=8,
    layer_difference=32,
    filter_speckle=6,
    path_precision=1,
    corner_threshold=120,
    mode="spline",
    hierarchical="cutout",
)

WORK_DIR = ROOT / ".tmp/oubu-vectorize"


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#%02X%02X%02X" % rgb


def color_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return sum(abs(a[i] - b[i]) for i in range(3))


def mark_eye_pixels(image: Image.Image) -> Image.Image:
    """把眼睛浅黄像素替换为标记色，避免被背景/银色吞掉。"""
    marked = image.copy()
    pixels = marked.load()
    width, height = marked.size
    for y in range(height):
        for x in range(width):
            if color_distance(pixels[x, y], EYE_COLOR) < EYE_TOLERANCE:
                pixels[x, y] = EYE_MARKER
    return marked


def parse_bbox(data: str) -> tuple[float, float, float, float] | None:
    """解析 vtracer 输出的 M/L/C/Z 路径，返回包围盒。"""
    tokens = re.findall(r"[MLCZmlcz]|-?\d*\.?\d+", data)
    index = 0
    x = y = 0.0
    start_x = start_y = 0.0
    xs: list[float] = []
    ys: list[float] = []
    command = None
    while index < len(tokens):
        token = tokens[index]
        if re.fullmatch(r"[MLCZmlcz]", token):
            command = token
            index += 1
            if command in "Zz":
                x, y = start_x, start_y
            continue
        if command == "M":
            x, y = float(tokens[index]), float(tokens[index + 1])
            start_x, start_y = x, y
            command = "L"
            index += 2
        elif command == "m":
            x += float(tokens[index])
            y += float(tokens[index + 1])
            start_x, start_y = x, y
            command = "l"
            index += 2
        elif command == "L":
            x, y = float(tokens[index]), float(tokens[index + 1])
            index += 2
        elif command == "l":
            x += float(tokens[index])
            y += float(tokens[index + 1])
            index += 2
        elif command == "C":
            for step in range(3):
                xs.append(float(tokens[index + step * 2]))
                ys.append(float(tokens[index + step * 2 + 1]))
            x, y = float(tokens[index + 4]), float(tokens[index + 5])
            index += 6
        elif command == "c":
            for step in range(3):
                xs.append(x + float(tokens[index + step * 2]))
                ys.append(y + float(tokens[index + step * 2 + 1]))
            x += float(tokens[index + 4])
            y += float(tokens[index + 5])
            index += 6
        else:
            index += 1
        xs.append(x)
        ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def is_greenish(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    return g > r and g > b and (g - min(r, b)) > 12


def is_artifact(bbox: tuple[float, float, float, float], rgb: tuple[int, int, int]) -> bool:
    """剔除追踪器在地面区域产生的细碎伪影（视觉稿该处是纯地面）。"""
    min_x, min_y, max_x, max_y = bbox
    width = max_x - min_x
    height = max_y - min_y
    if min_y >= 244 and is_greenish(rgb):
        return True
    if min_y >= 249 and height <= 6 and width <= 40:
        return True
    return False


def trace_state(name: str, crop: Image.Image) -> list[dict[str, str]]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    source = WORK_DIR / f"{name}.png"
    svg = WORK_DIR / f"{name}.svg"
    crop.save(source)
    vtracer.convert_file(str(source), str(svg), vtracer.Config(**TRACE_CONFIG))

    root = ET.parse(svg).getroot()
    paths: list[dict[str, str]] = []
    dropped = 0
    for element in root.iter():
        if not element.tag.endswith("path"):
            continue
        data = element.get("d")
        fill = element.get("fill")
        if not data or not fill or not fill.startswith("#"):
            continue
        rgb = hex_to_rgb(fill)
        bbox = parse_bbox(data)
        if bbox is None:
            continue
        if is_artifact(bbox, rgb):
            dropped += 1
            continue
        if name in OPEN_EYE_STATES and color_distance(rgb, EYE_MARKER) < EYE_MARKER_TOLERANCE:
            rgb = EYE_COLOR
        paths.append({"data": data, "fill": rgb_to_hex(rgb)})
    print(f"  {name}: {len(paths)} paths, dropped {dropped} artifacts")
    return paths


def render_typescript(frames: dict[str, tuple[int, int, list[dict[str, str]]]]) -> str:
    lines = [
        "/**",
        " * 欧布宠物六态矢量数据：由 scripts/vectorize_oubu_pet.py 从视觉稿追踪生成。",
        " * 请勿手工编辑；修改视觉稿后重新运行脚本。",
        " */",
        "",
        'import type { PetState } from "./pet_sprite";',
        "",
        "export interface OubuVectorPath {",
        "  readonly data: string;",
        "  readonly fill: string;",
        "}",
        "",
        "export interface OubuVectorFrame {",
        "  readonly width: number;",
        "  readonly height: number;",
        "  readonly paths: readonly OubuVectorPath[];",
        "}",
        "",
        "/** 由视觉稿配色识别的可动画装饰路径；白色底为首路径，不在此列。 */",
        "export const OUBU_DECOR_FILLS: Partial<Record<PetState, readonly string[]>> = {",
        "  listening: ['#FDC554'],",
        "  thinking: ['#4782D3'],",
        "  speaking: ['#86C4E9', '#71B4E2'],",
        "  happy: ['#FCBF37'],",
        "  sad: ['#92D0EC', '#B0E1F3'],",
        "};",
        "",
        "export const OUBU_FRAMES: Record<PetState, OubuVectorFrame> = {",
    ]
    for name, (width, height, paths) in frames.items():
        lines.append(f"  {name}: {{")
        lines.append(f"    width: {width},")
        lines.append(f"    height: {height},")
        lines.append("    paths: [")
        for path in paths:
            lines.append(f"      {{ data: {path['data']!r}, fill: '{path['fill']}' }},")
        lines.append("    ],")
        lines.append("  },")
    lines.append("};")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    source = Image.open(SOURCE).convert("RGB").resize(REFERENCE_SIZE, Image.Resampling.LANCZOS)
    frames: dict[str, tuple[int, int, list[dict[str, str]]]] = {}
    for name, box in CROPS.items():
        crop = source.crop(box)
        if name in OPEN_EYE_STATES:
            crop = mark_eye_pixels(crop)
        frames[name] = (crop.width, crop.height, trace_state(name, crop))

    OUTPUT.write_text(render_typescript(frames), encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
