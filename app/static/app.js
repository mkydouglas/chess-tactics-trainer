const boardEl=document.querySelector('#board'), statusEl=document.querySelector('#status');
const sideToMoveEl = document.querySelector('#side-to-move');
const metadataFields = [...document.querySelectorAll('#game-details [name]')];
const glyph={K:'♚',Q:'♛',R:'♜',B:'♝',N:'♞',P:'♟',k:'♚',q:'♛',r:'♜',b:'♝',n:'♞',p:'♟'};
let squares=Array(64).fill(null), selected=null, chosen='P', flipped=false;
const choices=['K','Q','R','B','N','P','k','q','r','b','n','p'];
function showPiece(element, piece) {
  if (!piece) return;
  element.textContent = glyph[piece];
  element.classList.add(piece === piece.toUpperCase() ? 'white-piece' : 'black-piece');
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
function fen() {
  const rows = [];
  for (let rank = 7; rank >= 0; rank--) {
    const row = squares.slice(rank * 8, rank * 8 + 8);
    rows.push(row.map(piece => piece ?? '1').join('').replace(/1+/g, run => run.length));
  }
  return `${rows.join('/')} ${sideToMoveEl.value} - - 0 1`;
}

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
    } else if (glyph[character]) {
      squares[rank * 8 + file++] = character;
    }
  }
  render();
}
const palette = document.querySelector('#palette');
const pieceNames = { K: 'king', Q: 'queen', R: 'rook', B: 'bishop', N: 'knight', P: 'pawn' };

for (const piece of choices) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'piece-choice';
  showPiece(button, piece);
  button.textContent += '\uFE0E';

  const side = piece === piece.toUpperCase() ? 'White' : 'Black';
  button.title = `${side} ${pieceNames[piece.toUpperCase()]}`;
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
  const data = new FormData(event.currentTarget);
  statusEl.textContent = 'Reading file…';
  try {
    const response = await fetch('/api/recognize', { method: 'POST', body: data });
    const result = await response.json();
    if (!response.ok) throw Error(result.detail || 'Could not analyze file');
    loadFen(result.fen, result.side_to_move === null, result.metadata);
    statusEl.textContent = result.message;
  } catch (error) {
    statusEl.textContent = error.message;
  }
});
document.querySelector('#remove').onclick=()=>{if(selected!==null){squares[selected]=null;selected=null;render()}else statusEl.textContent='Select a piece on the board first.'};document.querySelector('#clear').onclick=()=>loadFen('8/8/8/8/8/8/8/8 w - - 0 1');document.querySelector('#start').onclick=()=>loadFen('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1');document.querySelector('#flip').onclick=()=>{flipped=!flipped;render()};
document.querySelector('#save').onclick = async () => {
  if (!sideToMoveEl.reportValidity()) return;
  const metadata = Object.fromEntries(metadataFields.map(field => [field.name, field.value.trim()]));
  try {
    const response = await fetch('/api/positions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fen: fen(), metadata }),
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.detail);
    statusEl.textContent = 'Position saved.';
    loadPositions();
  } catch (error) {
    statusEl.textContent = `Could not save: ${error.message}`;
  }
};
async function loadPositions() {
  const response = await fetch('/api/positions');
  const items = await response.json();
  const list = document.querySelector('#positions');
  list.innerHTML = '';
  for (const item of items) {
    const entry = document.createElement('li');
    const link = document.createElement('a');
    const players = [item.metadata?.white_player, item.metadata?.black_player].filter(Boolean);
    link.href = '#';
    link.textContent = players.length ? players.join(' – ') : item.fen;
    link.onclick = event => {
      event.preventDefault();
      loadFen(item.fen, false, item.metadata);
    };
    entry.append(link);
    list.append(entry);
  }
}
loadPositions();
