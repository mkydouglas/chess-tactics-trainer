const boardEl=document.querySelector('#board'), statusEl=document.querySelector('#status');
const sideToMoveEl = document.querySelector('#side-to-move');
const metadataFields = [...document.querySelectorAll('#game-details [name]')];
const importsEl = document.querySelector('#imported-positions');
const importSelect = document.querySelector('#imported-position');
const saveButton = document.querySelector('#save');
const saveAllButton = document.querySelector('#save-all');
const analyzeButton = document.querySelector('#analyze-file');
const applyClassificationButton = document.querySelector('#apply-classification');
let imports = [], activeImport = null;
const pieceNames = { K: 'king', Q: 'queen', R: 'rook', B: 'bishop', N: 'knight', P: 'pawn' };
const svgNamespace = 'http://www.w3.org/2000/svg';
let squares=Array(64).fill(null), selected=null, chosen='P', flipped=false;
const choices=['K','Q','R','B','N','P','k','q','r','b','n','p'];

function pieceLabel(piece) {
  const kind = piece.toUpperCase();
  return `${piece === kind ? 'White' : 'Black'} ${pieceNames[kind]}`;
}

function showPiece(element, piece) {
  if (!piece) return;

  const icon = document.createElementNS(svgNamespace, 'svg');
  const reference = document.createElementNS(svgNamespace, 'use');
  const kind = piece.toUpperCase();
  const side = piece === kind ? 'white' : 'black';
  icon.classList.add('piece-icon');
  icon.setAttribute('role', 'img');
  icon.setAttribute('aria-label', pieceLabel(piece));
  reference.setAttribute('href', `/static/chess-pieces.svg?v=2#${side}-${pieceNames[kind]}`);
  icon.append(reference);
  element.append(icon);
}

function render() {
  boardEl.innerHTML = '';
  for (let visualIndex = 0; visualIndex < 64; visualIndex++) {
    const rankDescending = (7 - Math.floor(visualIndex / 8)) * 8 + visualIndex % 8;
    const index = flipped ? 63 - rankDescending : rankDescending;
    const rank = Math.floor(index / 8), file = index % 8;
    const square = document.createElement('div');
    square.className = `square ${(rank + file) % 2 ? 'light' : 'dark'}`;
    if (selected === index) square.classList.add('selected');
    square.dataset.i = index;
    showPiece(square, squares[index]);
    square.draggable = Boolean(squares[index]);
    square.addEventListener('click', () => clickSquare(index));
    square.addEventListener('dragstart', event => event.dataTransfer.setData('text/plain', String(index)));
    square.addEventListener('dragover', event => event.preventDefault());
    square.addEventListener('drop', event => {
      event.preventDefault();
      const from = Number(event.dataTransfer.getData('text/plain'));
      squares[index] = squares[from];
      squares[from] = null;
      selected = null;
      render();
    });
    boardEl.append(square);
  }
}
function clickSquare(i){if(selected!==null){if(selected!==i){squares[i]=squares[selected];squares[selected]=null}selected=null}else if(squares[i])selected=i;else squares[i]=chosen;render()}
function fen(side) {
  const rows = [];
  for (let rank = 7; rank >= 0; rank--) {
    const row = squares.slice(rank * 8, rank * 8 + 8);
    rows.push(row.map(piece => piece ?? '1').join('').replace(/1+/g, run => run.length));
  }
  return `${rows.join('/')} ${side} - - 0 1`;
}

function editorPosition() {
  const side = sideToMoveEl.value || null;
  return {
    fen: fen(side ?? 'w'),
    side_to_move: side,
    metadata: Object.fromEntries(metadataFields.map(field => [field.name, field.value.trim()])),
  };
}

function playerNames(metadata) {
  return [metadata?.white_player, metadata?.black_player].filter(Boolean).join(' – ');
}

function importLabel(position, index) {
  const players = playerNames(position.metadata);
  return players ? `${index + 1}. ${players}` : `Position ${index + 1}`;
}

function keepImportEdits() {
  if (activeImport === null) return;
  const previous = imports[activeImport];
  const current = editorPosition();
  if (previous.fen === current.fen && previous.side_to_move === current.side_to_move &&
      metadataFields.every(field => (previous.metadata?.[field.name] ?? '') === current.metadata[field.name])) return;
  imports[activeImport] = current;
  importSelect.options[activeImport + 1].textContent = importLabel(current, activeImport);
}

function showImport(index) {
  const position = imports[index];
  activeImport = index;
  applyClassificationButton.hidden = false;
  importSelect.value = String(index);
  loadFen(position.fen, position.side_to_move === null, position.metadata);
  const turnMessage = position.side_to_move === null ? ' Choose a side to move before saving.' : '';
  statusEl.textContent = `Position ${index + 1} of ${imports.length}.${turnMessage}`;
}

function openPosition(value, metadata) {
  keepImportEdits();
  activeImport = null;
  applyClassificationButton.hidden = true;
  importSelect.value = '';
  loadFen(value, false, metadata);
}

function loadRecognition(result) {
  const positions = result.positions ?? [result];
  imports = positions.length > 1 ? positions : [];
  activeImport = null;
  applyClassificationButton.hidden = true;
  importSelect.replaceChildren(new Option('Select a position', ''));
  importsEl.hidden = imports.length === 0;
  if (imports.length === 0) {
    const [position] = positions;
    loadFen(position.fen, position.side_to_move === null, position.metadata);
    statusEl.textContent = position.message;
    return;
  }
  imports.forEach((position, index) => importSelect.add(new Option(importLabel(position, index), index)));
  showImport(0);
  statusEl.textContent = `${imports.length} positions detected. Review each one before saving.`;
}

importSelect.addEventListener('change', () => {
  keepImportEdits();
  if (importSelect.value !== '') {
    showImport(Number(importSelect.value));
  } else if (activeImport !== null) {
    importSelect.value = String(activeImport);
  }
});

applyClassificationButton.onclick = () => {
  if (activeImport === null || saveButton.disabled) return;
  keepImportEdits();
  const { difficulty, tactical_theme } = imports[activeImport].metadata;
  const pending = imports.filter(position => !position.saved);
  for (const position of pending) {
    position.metadata = { ...position.metadata, difficulty, tactical_theme };
  }
  statusEl.textContent = pending.length
    ? 'Difficulty and tactical theme applied to unsaved positions.'
    : 'All imported positions are already saved.';
};

function loadFen(value, sideToMoveMissing = false, metadata = {}) {
  const [placement, side] = value.split(' ');
  sideToMoveEl.value = sideToMoveMissing ? '' : side;
  for (const field of metadataFields) field.value = metadata[field.name] ?? '';
  squares = Array(64).fill(null);
  selected = null;
  let rank = 7, file = 0;
  for (const character of placement) {
    if (character === '/') {
      rank--;
      file = 0;
    } else if (/[1-8]/.test(character)) {
      file += Number(character);
    } else if (pieceNames[character.toUpperCase()]) {
      squares[rank * 8 + file++] = character;
    }
  }
  render();
}
const palette = document.querySelector('#palette');
for (const piece of choices) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'piece-choice';
  showPiece(button, piece);
  button.title = pieceLabel(piece);
  button.setAttribute('aria-label', button.title);
  button.setAttribute('aria-pressed', piece === chosen);
  button.onclick = () => {
    chosen = piece;
    palette.querySelector('[aria-pressed="true"]').setAttribute('aria-pressed', 'false');
    button.setAttribute('aria-pressed', 'true');
  };
  palette.append(button);
}
render();
document.querySelector('#upload-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (analyzeButton.disabled) return;
  const data = new FormData(event.currentTarget);
  statusEl.textContent = 'Reading file…';
  analyzeButton.disabled = true;
  try {
    const response = await fetch('/api/recognize', { method: 'POST', body: data });
    const result = await response.json();
    if (!response.ok) throw Error(result.detail || 'Could not analyze file');
    loadRecognition(result);
  } catch (error) {
    statusEl.textContent = error.message;
  } finally {
    analyzeButton.disabled = false;
  }
});
document.querySelector('#remove').onclick=()=>{if(selected!==null){squares[selected]=null;selected=null;render()}else statusEl.textContent='Select a piece on the board first.'};document.querySelector('#clear').onclick=()=>openPosition('8/8/8/8/8/8/8/8 w - - 0 1');document.querySelector('#start').onclick=()=>openPosition('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1');document.querySelector('#flip').onclick=()=>{flipped=!flipped;render()};

async function savePositions(positions, batch) {
  saveButton.disabled = true;
  saveAllButton.disabled = true;
  try {
    const payload = positions.map(({ fen, metadata }) => ({ fen, metadata }));
    const response = await fetch(batch ? '/api/positions/batch' : '/api/positions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(batch ? payload : payload[0]),
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.detail);
    positions.forEach(position => { position.saved = true; });
    statusEl.textContent = positions.length === 1 ? 'Position saved.' : `${positions.length} positions saved.`;
    loadPositions();
  } catch (error) {
    statusEl.textContent = `Could not save: ${error.message}`;
  } finally {
    saveButton.disabled = false;
    saveAllButton.disabled = false;
  }
}

saveButton.onclick = () => {
  if (saveButton.disabled || !sideToMoveEl.reportValidity()) return;
  keepImportEdits();
  const position = activeImport === null ? editorPosition() : imports[activeImport];
  if (position.saved) {
    statusEl.textContent = 'This position is already saved.';
    return;
  }
  return savePositions([position], false);
};

saveAllButton.onclick = () => {
  if (saveAllButton.disabled) return;
  keepImportEdits();
  const missingTurn = imports.findIndex(position => !position.saved && position.side_to_move === null);
  if (missingTurn !== -1) {
    showImport(missingTurn);
    sideToMoveEl.reportValidity();
    return;
  }
  const pending = imports.filter(position => !position.saved);
  if (pending.length === 0) {
    statusEl.textContent = 'All imported positions are already saved.';
    return;
  }
  return savePositions(pending, true);
};
async function loadPositions() {
  const response = await fetch('/api/positions');
  const items = await response.json();
  const list = document.querySelector('#positions');
  list.innerHTML = '';
  for (const item of items) {
    const entry = document.createElement('li');
    const link = document.createElement('a');
    link.href = '#';
    link.textContent = playerNames(item.metadata) || item.fen;
    link.onclick = event => {
      event.preventDefault();
      openPosition(item.fen, item.metadata);
    };
    entry.append(link);
    list.append(entry);
  }
}
loadPositions();
