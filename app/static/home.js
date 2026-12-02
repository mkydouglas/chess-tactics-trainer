import { playerNames, showPiece, squareColor, squareIndex, squaresFromFen } from './chessboard.js';

const themesView = document.querySelector('#themes-view');
const themeView = document.querySelector('#theme-view');
const themeTitle = document.querySelector('#theme-title');
const themeWall = document.querySelector('#theme-wall');
const positionList = document.querySelector('#theme-positions');
const boardEl = document.querySelector('#play-board');
const gameTitle = document.querySelector('#game-title');
const statusEl = document.querySelector('#game-status');
const resetButton = document.querySelector('#reset-game');
const promotion = document.querySelector('#promotion');
const promotionChoices = document.querySelector('#promotion-choices');
const pieceNames = { k: 'Rei', q: 'Dama', r: 'Torre', b: 'Bispo', n: 'Cavalo', p: 'Peão' };
const drawReasons = {
  STALEMATE: 'Empate por afogamento.',
  INSUFFICIENT_MATERIAL: 'Empate por material insuficiente.',
  SEVENTYFIVE_MOVES: 'Empate pela regra dos 75 lances.',
  FIVEFOLD_REPETITION: 'Empate por repetição quíntupla.',
};

let activeGame = null;
let activeThemeButton = null;
let selectedSquare = null;

async function request(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(typeof error.detail === 'string' ? error.detail : 'Não foi possível carregar os dados.');
  }
  return response.json();
}

async function loadThemes() {
  const status = document.querySelector('#themes-status');
  try {
    const positions = await request('/api/positions');
    const themes = new Map();
    for (const position of positions) {
      const name = position.metadata?.tactical_theme?.trim() || 'Outros';
      const key = name.toLocaleLowerCase('pt-BR');
      if (!themes.has(key)) themes.set(key, { name: key === 'outros' ? 'Outros' : name, positions: [] });
      themes.get(key).positions.push(position);
    }

    const collator = new Intl.Collator('pt-BR');
    const ordered = [...themes.values()].sort((a, b) => collator.compare(a.name, b.name));
    for (const theme of ordered) {
      const entry = document.createElement('li');
      const button = document.createElement('button');
      const name = document.createElement('span');
      const count = document.createElement('span');
      button.type = 'button';
      button.className = 'theme-card';
      name.textContent = theme.name;
      count.textContent = theme.positions.length === 1 ? '1 posição' : `${theme.positions.length} posições`;
      button.append(name, count);
      button.addEventListener('click', () => openTheme(theme, button));
      entry.append(button);
      themeWall.append(entry);
    }
    status.hidden = ordered.length > 0;
    status.textContent = 'As posições salvas no editor aparecerão aqui.';
  } catch {
    status.textContent = 'Não foi possível carregar os temas.';
  }
}

function openTheme(theme, button) {
  activeThemeButton = button;
  themeTitle.textContent = theme.name;
  themesView.hidden = true;
  themeView.hidden = false;
  positionList.replaceChildren();

  for (const [index, position] of theme.positions.entries()) {
    const item = document.createElement('li');
    const option = document.createElement('button');
    const title = playerNames(position.metadata) || `Posição ${index + 1}`;
    option.type = 'button';
    option.className = 'position-option';
    option.textContent = title;
    if (position.metadata?.difficulty) {
      const detail = document.createElement('small');
      detail.textContent = position.metadata.difficulty;
      option.append(detail);
    }
    option.addEventListener('click', () => openPosition(position, title, option));
    item.append(option);
    positionList.append(item);
    if (index === 0) openPosition(position, title, option);
  }
  themeTitle.focus();
}

function openPosition(position, title, button) {
  if (promotion.open) promotion.close();
  positionList.querySelector('[aria-current]')?.removeAttribute('aria-current');
  button.setAttribute('aria-current', 'true');
  gameTitle.textContent = title;
  selectedSquare = null;
  activeGame = { id: position.id, fen: position.fen, moves: [], legalMoves: [], checkmateSquare: null, pending: false };
  statusEl.classList.remove('checkmate-status');
  statusEl.textContent = 'Carregando posição…';
  renderBoard();
  updateGame(activeGame, []);
}

document.querySelector('#back-to-themes').addEventListener('click', () => {
  if (promotion.open) promotion.close();
  activeGame = null;
  selectedSquare = null;
  themeView.hidden = true;
  themesView.hidden = false;
  activeThemeButton?.focus();
});

function gameStatus(state) {
  if (!state.playable) return 'Esta posição precisa ser revisada no editor antes de jogar.';
  if (state.outcome?.reason === 'CHECKMATE') {
    const winner = state.outcome.result === '1-0' ? 'brancas' : 'pretas';
    return `Xeque-mate! Vitória das ${winner}.`;
  }
  if (state.outcome) return drawReasons[state.outcome.reason] || 'Partida encerrada.';
  const side = state.fen.split(' ')[1] === 'w' ? 'Brancas' : 'Pretas';
  return `${side} jogam${state.check ? ' · Xeque' : ''}.`;
}

async function updateGame(game, moves) {
  if (!game || game.pending) return;
  game.pending = true;
  resetButton.disabled = true;
  try {
    const state = await request(`/api/positions/${encodeURIComponent(game.id)}/play`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ moves }),
    });
    if (game !== activeGame) return;
    game.fen = state.fen;
    game.legalMoves = state.legal_moves;
    game.checkmateSquare = state.checkmate_square;
    game.moves = moves;
    selectedSquare = null;
    statusEl.classList.toggle('checkmate-status', Boolean(game.checkmateSquare));
    statusEl.textContent = gameStatus(state);
  } catch (error) {
    if (game === activeGame) {
      statusEl.classList.remove('checkmate-status');
      statusEl.textContent = error.message;
    }
  } finally {
    game.pending = false;
    if (game === activeGame) {
      resetButton.disabled = false;
      renderBoard();
    }
  }
}

resetButton.addEventListener('click', () => updateGame(activeGame, []));

function squareName(index) {
  return `${'abcdefgh'[index % 8]}${Math.floor(index / 8) + 1}`;
}

function squareLabel(name, piece) {
  if (!piece) return name;
  return `${name} — ${pieceNames[piece.toLowerCase()]} (${piece === piece.toUpperCase() ? 'brancas' : 'pretas'})`;
}

function renderBoard() {
  const focusedSquare = boardEl.contains(document.activeElement) ? document.activeElement.dataset.square : null;
  const pieces = squaresFromFen(activeGame.fen);
  const movable = new Set(activeGame.legalMoves.map(move => move.slice(0, 2)));
  const selectedMoves = selectedSquare ? activeGame.legalMoves.filter(move => move.startsWith(selectedSquare)) : [];
  const targets = new Set(selectedMoves.map(move => move.slice(2, 4)));
  const squares = [];
  for (let visualIndex = 0; visualIndex < 64; visualIndex++) {
    const index = squareIndex(visualIndex);
    const name = squareName(index);
    const piece = pieces[index];
    const square = document.createElement('button');
    square.type = 'button';
    square.className = `square ${squareColor(index)}`;
    square.dataset.square = name;
    const isMated = name === activeGame.checkmateSquare;
    const label = squareLabel(name, piece);
    square.setAttribute('aria-label', isMated ? `${label} em xeque-mate` : label);
    square.setAttribute('aria-pressed', String(name === selectedSquare));
    if (isMated) square.classList.add('checkmate-square');
    if (name === selectedSquare) square.classList.add('selected');
    if (targets.has(name)) square.classList.add(piece ? 'capture-target' : 'move-target');
    showPiece(square, piece, true);
    square.draggable = movable.has(name);
    square.addEventListener('click', () => selectSquare(name, movable));
    square.addEventListener('dragstart', event => event.dataTransfer.setData('text/plain', name));
    square.addEventListener('dragover', event => event.preventDefault());
    square.addEventListener('drop', event => {
      event.preventDefault();
      tryMove(event.dataTransfer.getData('text/plain'), name);
    });
    squares.push(square);
  }
  boardEl.replaceChildren(...squares);
  if (focusedSquare) squares.find(square => square.dataset.square === focusedSquare)?.focus({ preventScroll: true });
}

function selectSquare(name, movable) {
  if (activeGame.pending) return;
  if (selectedSquare && tryMove(selectedSquare, name)) return;
  selectedSquare = selectedSquare !== name && movable.has(name) ? name : null;
  renderBoard();
}

function tryMove(from, to) {
  const game = activeGame;
  if (!game || game.pending || !/^[a-h][1-8]$/.test(from)) return false;
  const matches = game.legalMoves.filter(move => move.startsWith(from + to));
  if (matches.length === 0) return false;
  if (matches[0].length === 4) {
    updateGame(game, [...game.moves, matches[0]]);
  } else {
    promotionChoices.replaceChildren();
    const whiteToMove = game.fen.split(' ')[1] === 'w';
    for (const move of matches) {
      const piece = move[4];
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'piece-choice';
      button.setAttribute('aria-label', pieceNames[piece]);
      showPiece(button, whiteToMove ? piece.toUpperCase() : piece, true);
      button.addEventListener('click', () => {
        promotion.close();
        updateGame(game, [...game.moves, move]);
      });
      promotionChoices.append(button);
    }
    promotion.showModal();
  }
  return true;
}

loadThemes();
