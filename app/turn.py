import io
import re
import shutil
import subprocess
import unicodedata
from typing import Literal

from PIL import Image, ImageOps, ImageStat


SideToMove = Literal["w", "b"]


def side_from_notation(text: str) -> SideToMove | None:
    sides: set[SideToMove] = set()
    for line in unicodedata.normalize("NFKC", text).splitlines():
        marker = re.fullmatch(r"[1-9][0-9]*\s*(\.(?:\s*\.\s*\.)?)\s*\?", line.strip())
        if marker:
            sides.add("b" if marker[1].count(".") == 3 else "w")
    return sides.pop() if len(sides) == 1 else None


def footer_start(region: Image.Image, estimated_edge: int, square: int) -> int:
    # Grid rows cover much more of the crop's width than the notation does.
    last_row = region.crop((0, region.height - 1, region.width, region.height))
    background = ImageStat.Stat(last_row).median[0]
    low, high = max(0, background - 24), min(256, background + 25)
    search_end = min(region.height, estimated_edge + square // 4)
    for row in range(search_end - 1, -1, -1):
        histogram = region.crop((0, row, region.width, row + 1)).histogram()
        if sum(histogram[low:high]) < 0.7 * region.width:
            return row + 1
    return 0


def ocr_footer(tesseract: str, footer: Image.Image, mode: str) -> str:
    buffer = io.BytesIO()
    ImageOps.expand(footer, border=12, fill=255).save(buffer, format="PNG")
    result = subprocess.run(
        [tesseract, "stdin", "stdout", "-l", "eng", "--psm", mode],
        input=buffer.getvalue(),
        capture_output=True,
        check=True,
        timeout=3,
    )
    return result.stdout.decode("utf-8", errors="replace")


def read_side_to_move(
    image: Image.Image, board_bounds: tuple[int, int, int, int]
) -> SideToMove | None:
    tesseract = shutil.which("tesseract")
    if tesseract is None:
        return None

    left, top, right, bottom = board_bounds
    square = max(1, round((bottom - top) / 8))
    # Look for a short notation line near the board's lower-left corner.
    x0 = max(0, left - square // 2)
    x1 = min(right, left + 4 * square)
    y0 = max(top, bottom - square // 2)
    y1 = min(image.height, bottom + 2 * square)
    if x1 <= x0 or y1 <= y0:
        return None

    region = image.crop((x0, y0, x1, y1)).convert("L")
    estimated_edge = bottom - y0
    refined_edge = footer_start(region, estimated_edge, square)
    scale = min(4, 120 / square)
    for start in dict.fromkeys((refined_edge, estimated_edge, 0)):
        if start >= region.height:
            continue
        footer = ImageOps.autocontrast(region.crop((0, start, region.width, region.height)))
        if ImageStat.Stat(footer).median[0] < 128:
            footer = ImageOps.invert(footer)
        ink = footer.point(lambda pixel: 255 if pixel < 175 else 0)
        text_bounds = ink.getbbox()
        if text_bounds is None:
            continue
        binary = ImageOps.invert(ink.crop(text_bounds))
        for variant, mode in ((footer, "6"), (binary, "6"), (footer, "7")):
            size = (max(1, round(variant.width * scale)), max(1, round(variant.height * scale)))
            try:
                text = ocr_footer(tesseract, variant.resize(size, Image.Resampling.LANCZOS), mode)
            except (OSError, subprocess.SubprocessError):
                return None
            side = side_from_notation(text)
            if side is not None:
                return side
    return None
