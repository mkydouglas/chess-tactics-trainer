const pieceNames = { K: 'king', Q: 'queen', R: 'rook', B: 'bishop', N: 'knight', P: 'pawn' };
const svgNamespace = 'http://www.w3.org/2000/svg';

export function pieceLabel(piece) {
  const kind = piece.toUpperCase();
  return `${piece === kind ? 'White' : 'Black'} ${pieceNames[kind]}`;
}

export function showPiece(element, piece, decorative = false) {
  if (!piece) return;

  const icon = document.createElementNS(svgNamespace, 'svg');
  const reference = document.createElementNS(svgNamespace, 'use');
  const kind = piece.toUpperCase();
  const side = piece === kind ? 'white' : 'black';
  icon.classList.add('piece-icon');
  if (decorative) {
    icon.setAttribute('aria-hidden', 'true');
  } else {
    icon.setAttribute('role', 'img');
    icon.setAttribute('aria-label', pieceLabel(piece));
  }
  reference.setAttribute('href', `/static/chess-pieces.svg?v=2#${side}-${pieceNames[kind]}`);
  icon.append(reference);
  element.append(icon);
}

export function squaresFromFen(fen) {
  const squares = Array(64).fill(null);
  const [placement] = fen.split(' ');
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
  return squares;
}

export function squareIndex(visualIndex, flipped = false) {
  const rankDescending = (7 - Math.floor(visualIndex / 8)) * 8 + visualIndex % 8;
  return flipped ? 63 - rankDescending : rankDescending;
}

export function squareColor(index) {
  return (Math.floor(index / 8) + index % 8) % 2 ? 'light' : 'dark';
}

export function playerNames(metadata) {
  return [metadata?.white_player, metadata?.black_player].filter(Boolean).join(' – ');
}
