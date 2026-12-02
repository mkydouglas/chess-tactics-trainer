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

from app.diagram import DiagramMetadata, correct_printed_piece_colors, read_annotations
from app.turn import SideToMove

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


def detect_position(
    image: Image.Image, top_left: ImageCorner = DEFAULT_TOP_LEFT
) -> tuple[str, SideToMove | None, DiagramMetadata]:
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
    rgb = np.asarray(image.convert("RGB"))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    class BoardSlicerWithBounds(BoardSlicer):
        bounds: tuple[int, int, int, int] | None = None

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

    slicer = BoardSlicerWithBounds(output_dir=None, debug=False)
    try:
        squares = slicer.slice_board_from_image(bgr)
        pieces = PieceRecognizer().classify_board(squares)
    except FileNotFoundError as exc:
        raise HTTPException(503, "The ChessTal recognition model is not installed correctly.") from exc
    except Exception as exc:
        raise HTTPException(422, f"Could not recognize a chessboard in this file: {exc}") from exc

    pieces = correct_printed_piece_colors(pieces, squares)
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
    side_to_move, metadata = read_annotations(image, slicer.bounds) if slicer.bounds else (None, DiagramMetadata())
    board.turn = side_to_move != "b"
    return board.fen(), side_to_move, metadata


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
    fen, side_to_move, metadata = await run_in_threadpool(detect_position, image, top_left)
    turn_messages = {
        "w": "White to move detected.",
        "b": "Black to move detected.",
        None: "Side to move could not be read. Choose White or Black before saving.",
    }
    return {
        "fen": fen,
        "confidence": 0.0,
        "side_to_move": side_to_move,
        "metadata": metadata,
        "message": f"{turn_messages[side_to_move]} Review the position before saving.",
    }


class Position(BaseModel):
    fen: str
    metadata: DiagramMetadata = Field(default_factory=DiagramMetadata)


@app.post("/api/positions")
def save_position(position: Position):
    try:
        board = chess.Board(position.fen)
    except ValueError as exc:
        raise HTTPException(400, f"Invalid FEN: {exc}") from exc
    position_id = str(uuid.uuid4())
    with connect() as db:
        db.execute(
            "INSERT INTO positions (id, fen, metadata) VALUES (?, ?, ?)",
            (position_id, board.fen(), position.metadata.model_dump_json(exclude_defaults=True)),
        )
    return {"id": position_id, "fen": board.fen(), "metadata": position.metadata}


@app.get("/api/positions")
def list_positions():
    with connect() as db:
        rows = db.execute("SELECT id, fen, created_at, metadata FROM positions ORDER BY created_at DESC").fetchall()
    return [{**dict(row), "metadata": DiagramMetadata.model_validate_json(row["metadata"])} for row in rows]
