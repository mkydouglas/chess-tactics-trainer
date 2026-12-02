from __future__ import annotations

import io
import os
import sqlite3
import uuid
from pathlib import Path
from typing import Annotated, Literal

import chess
import fitz
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.board_regions import Bounds, annotation_region, locate_boards
from app.diagram import DiagramMetadata, PageHeader, correct_printed_piece_colors, read_annotations, read_page_header

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("CHESS_DB_PATH", ROOT / "positions.sqlite3"))
app = FastAPI(title="Chess Position Scanner")
app.mount("/static", StaticFiles(directory=ROOT / "app/static"), name="static")


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


with connect() as db:
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS positions (
        id TEXT PRIMARY KEY, fen TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        metadata TEXT NOT NULL DEFAULT '{}'
    )""")
    columns = {column["name"] for column in db.execute("PRAGMA table_info(positions)")}
    if "metadata" not in columns:
        db.execute("ALTER TABLE positions ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}'")


@app.get("/")
def home():
    return FileResponse(ROOT / "app/templates/index.html")


@app.get("/editor")
def editor():
    return FileResponse(ROOT / "app/templates/editor.html")


def image_from_upload(data: bytes, filename: str) -> Image.Image:
    if filename.lower().endswith(".pdf"):
        try:
            doc = fitz.open(stream=data, filetype="pdf")
            if not doc.page_count:
                raise ValueError("PDF has no pages")
            pix = doc[0].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        except Exception as exc:
            raise HTTPException(400, f"Could not read PDF: {exc}") from exc
    try:
        return Image.open(io.BytesIO(data)).convert("RGB")
    except Exception as exc:
        raise HTTPException(400, "Could not read image. Use PNG or JPG.") from exc


ImageCorner = Literal["a8", "a1", "h1"]
DEFAULT_TOP_LEFT: ImageCorner = "a8"


def detect_positions(
    image: Image.Image, top_left: ImageCorner = DEFAULT_TOP_LEFT
) -> list[dict]:
    """Run ChessTal on the in-memory image; disable all debug output to avoid saving uploads."""
    try:
        import cv2
        import numpy as np
        from chesstal import BoardSlicer, PieceRecognizer
    except ImportError as exc:
        raise HTTPException(
            503,
            "Recognition dependencies are missing. Install requirements.txt and restart the app.",
        ) from exc

    # ChessTal accepts an OpenCV BGR array. Passing no output directory prevents it
    # from writing cropped squares or debug images to disk.
    bgr = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    class BoardSlicerWithBounds(BoardSlicer):
        bounds: Bounds | None = None

        def detect_grid(self, scaled_image):
            horizontal, vertical = super().detect_grid(scaled_image)
            # ChessTal can upscale the image before locating the grid.
            height, width = scaled_image.shape[:2]
            self.bounds = (
                round(vertical[0] * image.width / width),
                round(horizontal[0] * image.height / height),
                round(vertical[-1] * image.width / width),
                round(horizontal[-1] * image.height / height),
            )
            return horizontal, vertical

    try:
        slicer = BoardSlicer(output_dir=None, debug=False)
        bounds = locate_boards(gray, slicer.finder)
        recognizer = PieceRecognizer()
        if len(bounds) < 2:
            slicer = BoardSlicerWithBounds(output_dir=None, debug=False)
            squares = slicer.slice_board_from_image(bgr)
            pieces = correct_printed_piece_colors(recognizer.classify_board(squares), squares)
            board_bounds = slicer.bounds
            page_header = read_page_header(gray, [board_bounds] if board_bounds else [])
            if page_header.bottom and board_bounds:
                left, top, right, bottom = board_bounds
                image = image.crop((0, page_header.bottom, image.width, image.height))
                board_bounds = (left, top - page_header.bottom, right, bottom - page_header.bottom)
            return [recognized_position(pieces, image, board_bounds, top_left, page_header)]

        page_header = read_page_header(gray, bounds)
        positions = []
        for left, top, right, bottom in bounds:
            squares = slicer.slice_board_from_image(bgr[top:bottom, left:right])
            pieces = correct_printed_piece_colors(recognizer.classify_board(squares), squares)
            x, y, x1, y1 = annotation_region(gray, (left, top, right, bottom), bounds)
            y = max(y, page_header.bottom)
            local_bounds = (left - x, top - y, right - x, bottom - y)
            region = image.crop((x, y, x1, y1))
            positions.append(recognized_position(pieces, region, local_bounds, top_left, page_header))
        return positions
    except FileNotFoundError as exc:
        raise HTTPException(503, "The ChessTal recognition model is not installed correctly.") from exc
    except Exception as exc:
        raise HTTPException(422, f"Could not recognize a chessboard in this file: {exc}") from exc


def recognized_position(
    pieces: dict[str, str], image: Image.Image, bounds: Bounds | None, top_left: ImageCorner, page_header: PageHeader
) -> dict:
    board = chess.Board(None)
    for square_name, piece in pieces.items():
        if len(piece) != 1 or piece not in "PNBRQKpnbrqk":
            continue
        square = chess.parse_square(square_name)
        # ChessTal labels the top-left tile a8 regardless of the source.
        if top_left == "a1":
            square = chess.square_mirror(square)
        elif top_left == "h1":
            square = chess.H8 - square
        board.set_piece_at(square, chess.Piece.from_symbol(piece))
    side_to_move, metadata = read_annotations(image, bounds) if bounds else (None, DiagramMetadata())
    metadata.difficulty = page_header.difficulty
    metadata.tactical_theme = page_header.tactical_theme
    board.turn = side_to_move != "b"
    turn_messages = {
        "w": "White to move detected.",
        "b": "Black to move detected.",
        None: "Side to move could not be read. Choose White or Black before saving.",
    }
    return {
        "fen": board.fen(),
        "confidence": 0.0,
        "side_to_move": side_to_move,
        "metadata": metadata,
        "message": f"{turn_messages[side_to_move]} Review the position before saving.",
    }


@app.post("/api/recognize")
async def recognize(
    file: UploadFile = File(...),
    top_left: Annotated[ImageCorner, Form()] = DEFAULT_TOP_LEFT,
):
    filename = file.filename or ""
    if not filename.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
        raise HTTPException(415, "Upload a PDF, PNG, or JPG file.")
    data = await file.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "File is too large (maximum 15 MB).")
    image = image_from_upload(data, filename)
    positions = await run_in_threadpool(detect_positions, image, top_left)
    return {**positions[0], "positions": positions}


class Position(BaseModel):
    fen: str
    metadata: DiagramMetadata = Field(default_factory=DiagramMetadata)


@app.post("/api/positions")
def save_position(position: Position):
    return store_positions([position])[0]


@app.post("/api/positions/batch")
def save_position_batch(positions: Annotated[list[Position], Field(min_length=1)]):
    return store_positions(positions)


def store_positions(positions: list[Position]):
    saved = []
    for position in positions:
        try:
            board = chess.Board(position.fen)
        except ValueError as exc:
            raise HTTPException(400, f"Invalid FEN: {exc}") from exc
        saved.append({"id": str(uuid.uuid4()), "fen": board.fen(), "metadata": position.metadata})
    with connect() as db:
        db.executemany(
            "INSERT INTO positions (id, fen, metadata) VALUES (?, ?, ?)",
            ((item["id"], item["fen"], item["metadata"].model_dump_json(exclude_defaults=True)) for item in saved),
        )
    return saved


@app.get("/api/positions")
def list_positions():
    with connect() as db:
        rows = db.execute("SELECT id, fen, created_at, metadata FROM positions ORDER BY created_at DESC").fetchall()
    return [{**dict(row), "metadata": DiagramMetadata.model_validate_json(row["metadata"])} for row in rows]


class PlayPosition(BaseModel):
    moves: list[str] = Field(default_factory=list)


@app.post("/api/positions/{position_id}/play")
def play_position(position_id: str, game: PlayPosition):
    with connect() as db:
        position = db.execute("SELECT fen FROM positions WHERE id = ?", (position_id,)).fetchone()
    if position is None:
        raise HTTPException(404, "Posição não encontrada.")

    board = chess.Board(position["fen"])
    if not board.is_valid():
        if game.moves:
            raise HTTPException(422, "A posição precisa ser revisada no editor antes de jogar.")
        return {
            "fen": board.fen(), "playable": False, "legal_moves": [], "check": False,
            "outcome": None, "checkmate_square": None,
        }

    outcome = board.outcome()
    for ply, uci in enumerate(game.moves, start=1):
        if outcome:
            raise HTTPException(400, "A partida já terminou.")
        try:
            move = board.parse_uci(uci)
            if not move:
                raise ValueError("Null move")
        except ValueError as exc:
            raise HTTPException(400, f"Lance inválido no turno {ply}.") from exc
        board.push(move)
        outcome = board.outcome()

    mated_king = board.king(board.turn) if outcome and outcome.termination == chess.Termination.CHECKMATE else None
    return {
        "fen": board.fen(),
        "playable": True,
        "legal_moves": [] if outcome else [move.uci() for move in board.legal_moves],
        "check": board.is_check(),
        "outcome": {"result": outcome.result(), "reason": outcome.termination.name} if outcome else None,
        "checkmate_square": chess.square_name(mated_king) if mated_king is not None else None,
    }
