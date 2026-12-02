# Repository Guidelines

## Project Structure

- `app/main.py` contains FastAPI routes, SQLite persistence, and server-side move validation with python-chess.
- `app/board_regions.py`, `app/diagram.py`, and `app/turn.py` locate boards and read printed annotations. Recognition uses ChessTal and Tesseract.
- `app/templates/index.html` is the training home. `app/templates/editor.html` serves `/editor`. In `app/static/`, `home.js` drives training, `app.js` drives the editor, and `chessboard.js` shares board rendering helpers. Styles and the FreeSerif SVG sprite also live there.

## Local Development

- `python3 -m venv .venv` creates the virtual environment. Run `.venv/bin/python -m pip install -r requirements.txt` to install dependencies.
- `./run.sh` starts Uvicorn with reload at `http://127.0.0.1:8000`. See `README.md` for the Tesseract setup needed for text recognition.
- `CHESS_DB_PATH=/tmp/chess-tactics-check.sqlite3 ./run.sh --port 8001` starts a server with a separate database for testing.

## Coding Style

Use four spaces and `snake_case` for Python functions and variables. Use two spaces and `camelCase` in vanilla JavaScript modules. Reuse the shared board renderer and keep chess rules on the server. Training replays moves from the saved FEN through `POST /api/positions/{position_id}/play`. Keep that endpoint read-only with respect to saved positions.

## Testing

Verification uses syntax checks and browser smoke tests. Run `.venv/bin/python -m compileall -q app` and `node --input-type=module --check < app/static/home.js`. Repeat the JavaScript check for each changed module.

- Scanner changes should cover uploading, saving, and reopening a position. For batch changes, verify that each board keeps its own annotations.
- Training changes should cover legal captures, rejected moves, and restart. For game-end changes, verify that an ordinary check stays distinct from checkmate and that restart clears the mate highlight.

## Commits and Pull Requests

Follow the recent history with a short English subject in the imperative, such as `Add tactical theme home and legal move training`. Describe the behavior change and checks performed in the PR, link related issues when available, and include screenshots for visible changes. Keep local databases and sample uploads out of the commit.
