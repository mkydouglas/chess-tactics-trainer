from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PIL import Image, ImageOps, ImageStat
from pydantic import BaseModel, Field

from app.board_regions import Bounds
from app.turn import SideToMove, footer_start, ocr_footer, read_side_to_move, side_from_notation

if TYPE_CHECKING:
    import numpy as np


EVALUATIONS = ("=", "+=", "=+", "±", "∓", "+-", "-+")
DASHES = str.maketrans("‐‑–—−", "-----")
DATE = re.compile(
    r"(?<!\d)(?:(?:18|19|20)\d{2}-\d{2}-\d{2}|(?:\d{1,2}[./-]\d{1,2}[./-])?(?:18|19|20)\d{2})(?!\d)"
)


class DiagramMetadata(BaseModel):
    white_player: str = Field(default="", max_length=160)
    black_player: str = Field(default="", max_length=160)
    location: str = Field(default="", max_length=160)
    date: str = Field(default="", max_length=64)
    evaluation: str = Field(default="", max_length=16)
    difficulty: str = Field(default="", max_length=80)
    tactical_theme: str = Field(default="", max_length=160)


@dataclass(frozen=True)
class PageHeader:
    bottom: int = 0
    difficulty: str = ""
    tactical_theme: str = ""


def read_page_header(gray: np.ndarray, boards: list[Bounds]) -> PageHeader:
    import numpy as np

    if not boards:
        return PageHeader()
    first = min(boards, key=lambda bounds: bounds[1])
    square = max(1, round((first[3] - first[1]) / 8))
    left = min(bounds[0] for bounds in boards)
    right = max(bounds[2] for bounds in boards)
    above = gray[:max(0, first[1] - square // 2), left:right]
    if not above.size:
        return PageHeader()

    ink = above < np.percentile(above, 75) - 40
    rules = ink.mean(axis=1) >= 0.7
    edges = np.flatnonzero(np.diff(np.r_[False, rules, False]))
    split = (right - left) // 2
    for start, end in zip(edges[::2], edges[1::2], strict=True):
        if start < square // 2 or end - start > max(4, square // 4):
            continue
        top = max(0, start - 2 * square)
        # Require text on both sides of a wide rule before treating it as a shared heading.
        if not all(0.002 <= region.mean() < 0.45 for region in (ink[top:start, :split], ink[top:start, split:])):
            continue

        padding = square // 2
        region = Image.fromarray(gray[top:start, max(0, left - padding):right + padding])
        middle = (left + right) // 2 - max(0, left - padding)
        heading_left = region.crop((0, 0, middle, region.height))
        heading_right = region.crop((middle, 0, region.width, region.height))
        tesseract = shutil.which("tesseract")
        scale = max(1, min(3, 72 / square))
        difficulty = " ".join(read_region(tesseract, heading_left, "7", scale).split())
        tactical_theme = " ".join(read_region(tesseract, heading_right, "7", scale).split())
        tactical_theme = re.sub(r"^[a-z0-9][.)]?\s+(?=[A-Z])", "", tactical_theme)
        return PageHeader(
            bottom=int(end),
            difficulty=difficulty[:80] if any(char.isalpha() for char in difficulty) else "",
            tactical_theme=tactical_theme[:160] if any(char.isalpha() for char in tactical_theme) else "",
        )
    return PageHeader()


def parse_header(text: str) -> DiagramMetadata:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    metadata = DiagramMetadata()
    player_lines = []
    for line in lines:
        date = DATE.search(line)
        if date:
            metadata.location = line[:date.start()].strip(" ,–—-")[:160]
            metadata.date = date[0]
            break
        if any(letter.isalpha() for letter in line):
            player_lines.append(line)

    # OCR can read a short exercise number on its own line as a letter.
    if len(player_lines) > 1 and re.fullmatch(r"[,; ]*[A-Za-z][,; ]*", player_lines[0]):
        player_lines.pop(0)
    players = " ".join(player_lines)
    names = re.fullmatch(r"(.+?)\s*(?:[–—−]|\s-\s)\s*(.+)", players)
    if names and all(any(char.isalpha() for char in name) for name in names.groups()):
        metadata.white_player, metadata.black_player = (name.strip()[:160] for name in names.groups())
    return metadata


def parse_evaluation(text: str) -> str:
    symbol = "".join(unicodedata.normalize("NFKC", text).translate(DASHES).split())
    symbol = {"+/=": "+=", "=/+": "=+", "⩲": "+=", "⩱": "=+", "+/-": "±", "-/+": "∓"}.get(symbol, symbol)
    return symbol if symbol in EVALUATIONS else ""


def ink_components(image: Image.Image, threshold: int = 175):
    import cv2
    import numpy as np

    gray = ImageOps.autocontrast(image)
    if ImageStat.Stat(gray).median[0] < 128:
        gray = ImageOps.invert(gray)
    ink = (np.asarray(gray) < threshold).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink)
    return ink, sorted(tuple(map(int, part)) for part in stats[1:] if part[4] >= 2)


def side_from_printed_marker(image: Image.Image) -> SideToMove | None:
    # The small dots survive even in scans where OCR reads the whole marker as a letter.
    _, parts = ink_components(image)
    tall = [part for part in parts if part[3] >= 5]
    if len(tall) < 2:
        return None

    digit = tall[-2]
    question = tall[-1]
    size = digit[3]
    if digit[2] > size * 0.85 or not size * 0.5 <= question[3] <= size * 1.3:
        return None

    baseline = digit[1] + size
    dots = [
        part for part in parts
        if max(part[2], part[3]) <= size * 0.4 and abs(part[1] + part[3] - baseline) <= size * 0.25
    ]
    question_has_dot = any(
        question[0] <= x + width and x <= question[0] + question[2]
        and y >= question[1] + question[3] - 1
        for x, y, width, _, _ in dots
    )
    if not question_has_dot:
        return None

    punctuation = [x for x, _, width, _, _ in dots if digit[0] + digit[2] <= x < question[0] - width]
    if len(punctuation) == 3:
        first, middle, last = punctuation
        if abs((middle - first) - (last - middle)) <= size * 0.25:
            return "b"
    return "w" if len(punctuation) == 1 else None


def decisive_evaluation_from_ink(image: Image.Image) -> str:
    if image.height < 2 or image.width < 2:
        return ""
    for threshold in (175, 155):
        ink, parts = ink_components(image, threshold)
        if len(parts) != 2:
            continue
        plus, dash = sorted(parts, key=lambda part: part[3], reverse=True)
        x, y, width, height, _ = plus
        dash_x, dash_y, dash_width, dash_height, _ = dash
        if height < 5 or not 0.65 <= width / height <= 1.4:
            continue
        if dash_height > height / 3 or not 0.6 <= dash_width / width <= 1.5:
            continue
        if abs((y + height / 2) - (dash_y + dash_height / 2)) > height / 4:
            continue
        if not (x + width <= dash_x or dash_x + dash_width <= x):
            continue
        cross = ink[y:y + height, x:x + width]
        if cross.sum(axis=0).max() >= 0.8 * height and cross.sum(axis=1).max() >= 0.7 * width:
            return "+-" if x < dash_x else "-+"
    return ""


def read_region(tesseract: str | None, region: Image.Image, mode: str, scale: float) -> str:
    if tesseract is None or region.height < 2 or region.width < 2:
        return ""
    size = (round(region.width * scale), round(region.height * scale))
    try:
        return ocr_footer(tesseract, region.resize(size, Image.Resampling.LANCZOS), mode)
    except (OSError, subprocess.SubprocessError):
        return ""


def read_annotations(
    image: Image.Image, bounds: tuple[int, int, int, int]
) -> tuple[SideToMove | None, DiagramMetadata]:
    left, top, right, bottom = bounds
    square = max(1, round((bottom - top) / 8))
    x0, x1 = max(0, left - square // 2), min(image.width, right + square // 2)
    if x1 <= x0:
        return None, DiagramMetadata()
    footer_top = max(top, bottom - square // 2)
    header_bottom = min(bottom, top + square // 2)
    gray = image.convert("L")
    footer = gray.crop((x0, footer_top, x1, min(image.height, bottom + 2 * square)))
    header = ImageOps.flip(gray.crop((x0, max(0, top - 6 * square), x1, header_bottom)))
    if not footer.height or not header.height:
        return None, DiagramMetadata()

    # Follow the grid edge through a printed frame before cropping the text.
    footer_edge = footer_start(footer, bottom - footer_top, square)
    header_edge = footer_start(header, header_bottom - top, square)
    footer = footer.crop((0, footer_edge, footer.width, footer.height))
    header = ImageOps.flip(header.crop((0, header_edge, header.width, header.height)))
    split = footer.width // 2
    turn_region = footer.crop((0, 0, split, footer.height))
    evaluation_region = footer.crop((split, 0, footer.width, footer.height))

    tesseract = shutil.which("tesseract")
    scale = max(1, min(5, 100 / square))
    metadata = parse_header(read_region(tesseract, header, "6", scale))
    side = side_from_printed_marker(turn_region) if turn_region.height and turn_region.width else None
    if side is None:
        side = side_from_notation(read_region(tesseract, turn_region, "7", scale))
    if side is None:
        side = read_side_to_move(image, bounds)

    metadata.evaluation = parse_evaluation(read_region(tesseract, evaluation_region, "7", scale))
    if not metadata.evaluation:
        full_footer = read_region(tesseract, footer, "7", scale).strip().split()
        if full_footer:
            metadata.evaluation = parse_evaluation(full_footer[-1])
    if not metadata.evaluation:
        metadata.evaluation = decisive_evaluation_from_ink(evaluation_region)
    return side, metadata


def correct_printed_piece_colors(pieces, tiles):
    import cv2
    import numpy as np

    gray_tiles = {}
    corner_texture = ([], [])
    corner_brightness = ([], [])
    for tile in tiles:
        name, image = tile["id"], tile["image"]
        if not image.size:
            return pieces
        small = cv2.resize(image, (32, 32), interpolation=cv2.INTER_AREA)
        if float(np.ptp(small, axis=2).mean()) > 12:
            return pieces
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray_tiles[name] = gray
        # Take the square background from each corner, away from the piece center.
        corners = (gray[3:9, 3:9], gray[3:9, -9:-3], gray[-9:-3, 3:9], gray[-9:-3, -9:-3])
        parity = (ord(name[0]) + int(name[1])) % 2
        corner_texture[parity].append(min(patch.std() for patch in corners))
        corner_brightness[parity].append(np.median(corners))

    # This correction applies to monochrome diagrams with alternating hatched squares.
    texture = sorted(float(np.median(group)) for group in corner_texture)
    tone = sorted(float(np.median(group)) for group in corner_brightness)
    # Rasterizing a PDF can soften the hatch lines while preserving their contrast to the flat squares.
    if texture[1] < 8 or texture[0] > texture[1] / 3 or tone[1] - tone[0] < 35:
        return pieces

    corrected = pieces.copy()
    for name, piece in pieces.items():
        if not piece:
            continue
        ink = float((gray_tiles[name][7:-7, 8:-8] < 55).mean())
        if ink < 0.18:
            corrected[name] = piece.upper()
        elif ink > 0.35:
            corrected[name] = piece.lower()
    return corrected
