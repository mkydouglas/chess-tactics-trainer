# Chess Tactics Trainer

A local FastAPI app for scanning printed chess diagrams, reviewing them in an editor, and playing through saved positions by tactical theme. SQLite stores each board as FEN alongside its game details.

The board uses the second chess set, FreeSerif, from [Chess symbols.svg by Joaopaulo1511](https://commons.wikimedia.org/wiki/File:Chess_symbols.svg). The symbols were extracted into a local SVG sprite and given an opaque white backing on the white pieces. The adapted sprite is licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Run locally

Create a virtual environment and install the Python dependencies.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Install [Tesseract OCR](https://tesseract-ocr.github.io/tessdoc/Installation.html) and its English data for text recognition. On Ubuntu or Debian, run the following command.

```bash
sudo apt install tesseract-ocr tesseract-ocr-eng
```

Start the server from the project directory.

```bash
./run.sh
```

Open http://127.0.0.1:8000. The app stores positions in `positions.sqlite3` by default. Set `CHESS_DB_PATH` to use a different SQLite file. ChessTal runs locally and installs TensorFlow and OpenCV as dependencies.

## Training and editor

- The home page (`/`) groups saved positions by tactical theme. Positions without a theme appear under **Outros**. Select a position and play legal moves for both sides by clicking or dragging pieces. Checkmate announces the winner and highlights the defeated king’s square in red. **Reiniciar posição** restores the original FEN, which stays saved throughout training.
- **Abrir editor** opens `/editor` to scan a file or set up a position manually. Review the pieces, side to move, and game details before saving. If a saved setup is invalid for play, the training board shows it with a message to review it in the editor. Saving a correction creates a new position.

## Diagram recognition

The editor accepts PNG, JPG, JPEG, and PDF files up to 15 MB. It processes images or the first page of a PDF in memory. ChessTal recognizes the board and pieces. Castling rights default to none for scanned positions.

Upload a page with several separated, rectangular diagrams to scan them together. Use **Detected position** to review each diagram and **Save all positions** to save the remaining positions together. Each diagram keeps its own board, side to move, and game details.

When a page has a shared heading above a horizontal rule, the scanner reads the difficulty on the left and the tactical theme on the right. Both values are stored with each position. You can enter or correct them under **Game details** and apply the same values to the unsaved positions in the current upload.

Include the text above and below each diagram. The scanner reads player names, location, and date above the board, and looks for the side to move and printed evaluation below it. `1. ?` indicates White to move, `1... ?` indicates Black to move, and `−+` indicates a decisive advantage for Black. Correct any misread fields in the editor before saving.
