from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from chesstal.board_finder import BoardFinder


Bounds = tuple[int, int, int, int]


def overlap(start: int, end: int, other_start: int, other_end: int) -> int:
    return max(0, min(end, other_end) - max(start, other_start))


def locate_boards(gray: np.ndarray, finder: BoardFinder) -> list[Bounds]:
    import cv2

    height, width = gray.shape
    scale = min(1, 2400 / max(width, height))
    small = gray
    if scale < 1:
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        small = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
    # The inside of the printed frame gives the grid's edges. Confirm the
    # alternating squares so other rectangular content cannot become a board.
    _, ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    accepted: list[Bounds] = []
    for mask in (ink, cv2.Canny(small, 60, 160)):
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if min(w, h) < 64 or not 0.85 <= w / h <= 1.15:
                continue
            if cv2.contourArea(contour) < 0.75 * w * h:
                continue
            if any(
                overlap(x, x + w, x0, x1) * overlap(y, y + h, y0, y1)
                >= 0.75 * min(w * h, (x1 - x0) * (y1 - y0))
                for x0, y0, x1, y1 in accepted
            ):
                continue
            vertical = [x + round(w * index / 8) for index in range(9)]
            horizontal = [y + round(h * index / 8) for index in range(9)]
            if finder.checker_score(small, horizontal, vertical) >= 2.5:
                accepted.append((x, y, x + w, y + h))

    # Group outlines with overlapping heights before ordering from left to right.
    rows: list[list[Bounds]] = []
    for box in sorted(accepted, key=lambda box: box[1]):
        if not rows:
            rows.append([])
        elif overlap(box[1], box[3], rows[-1][0][1], rows[-1][0][3]) < (box[3] - box[1]) / 2:
            rows.append([])
        rows[-1].append(box)
    return [
        tuple(round(coordinate / scale) for coordinate in box)
        for row in rows for box in sorted(row)
    ]


def vertical_separator(gray: np.ndarray, top: int, bottom: int, left: int, right: int) -> int:
    import numpy as np

    gap = gray[top:bottom, left:right].astype(np.int16)
    if not gap.size:
        return (top + bottom) // 2
    background = np.median(gap)
    blank = (np.abs(gap - background) > 35).mean(axis=1) < 0.015
    edges = np.flatnonzero(np.diff(np.r_[False, blank, False]))
    if not edges.size:
        return (top + bottom) // 2
    starts, ends = edges[::2], edges[1::2]
    longest = int(np.argmax(ends - starts))
    return top + int(starts[longest] + ends[longest]) // 2


def annotation_region(gray: np.ndarray, board: Bounds, boards: list[Bounds]) -> Bounds:
    left, top, right, bottom = board
    square = max(1, round((bottom - top) / 8))
    height, width = gray.shape
    x0, x1 = max(0, left - square), min(width, right + square)
    y0, y1 = max(0, top - 6 * square), min(height, bottom + 2 * square)
    above = below = None

    for other_left, other_top, other_right, other_bottom in boards:
        if overlap(top, bottom, other_top, other_bottom) >= (bottom - top) / 2:
            if x0 < other_right <= left:
                x0 = (other_right + left) // 2
            elif right <= other_left < x1:
                x1 = (right + other_left) // 2

        shared_left, shared_right = max(left, other_left), min(right, other_right)
        if shared_right - shared_left < (right - left) / 2:
            continue
        if y0 - 2 * square <= other_bottom <= top and (above is None or other_bottom > above[0]):
            above = other_bottom, shared_left, shared_right
        if bottom <= other_top <= y1 + 6 * square and (below is None or other_top < below[0]):
            below = other_top, shared_left, shared_right

    if above is not None:
        edge, shared_left, shared_right = above
        y0 = max(y0, vertical_separator(gray, edge, top, shared_left, shared_right))
    if below is not None:
        edge, shared_left, shared_right = below
        y1 = min(y1, vertical_separator(gray, bottom, edge, shared_left, shared_right))
    return x0, y0, x1, y1
