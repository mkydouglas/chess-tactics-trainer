# Chess Tactics Trainer

A small FastAPI application for uploading chess board images/PDFs, recognizing a position locally with ChessTal, editing it on an interactive board, and saving confirmed positions as FEN in SQLite.

The board uses the second chess set, FreeSerif, from [Chess symbols.svg by Joaopaulo1511](https://commons.wikimedia.org/wiki/File:Chess_symbols.svg). The symbols were extracted into a local SVG sprite and given an opaque white backing on the white pieces. The adapted sprite is licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Run locally

Set up the virtual environment once:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start the server from the project directory:

```bash
./run.sh
```

Open http://127.0.0.1:8000. Uploads are processed in memory and are not written to disk. ChessTal runs locally; its CNN dependencies, including TensorFlow and OpenCV, may take time and disk space to install. Positions are stored in `positions.sqlite3`; set `CHESS_DB_PATH` to change the database location.

The home page groups saved positions by tactical theme. Positions without a theme appear under **Outros**. Choose a position to play legal moves for both sides, or open **Abrir editor** to scan or edit positions. Training moves do not change the saved setup.

## Recognition status

Recognition uses the open-source ChessTal CNN and board slicer. The first page of a PDF or uploaded image is processed in memory. Review the board before saving because recognition can misclassify pieces. Castling rights default to none. Uploaded files and recognition debug crops are not stored.

Upload a page with several separated, rectangular diagrams to scan them together. Use **Detected position** to review each diagram and **Save all positions** to save the remaining positions together. Each diagram keeps its own board, side to move, and game details.

When a page has a shared heading above a horizontal rule, the scanner reads the difficulty on the left and the tactical theme on the right. Both values are stored with each position. You can enter or correct them under **Game details** and apply the same values to the unsaved positions in the current upload.

Include the header and footer around a printed diagram. For layouts such as `pretas_jogam.jpg`, the scanner reads both player names, the location and date from the header, and the side to move and printed evaluation from the footer. `1. ?` indicates White to move and `1... ?` indicates Black to move. For example, `−+` records a decisive advantage for Black. You can edit the detected details before saving. The app stores them alongside the FEN and restores them when you reopen the position.

On Ubuntu or Debian, install [Tesseract OCR](https://tesseract-ocr.github.io/tessdoc/Installation.html) and its English data for text recognition.

```bash
sudo apt install tesseract-ocr tesseract-ocr-eng
```
