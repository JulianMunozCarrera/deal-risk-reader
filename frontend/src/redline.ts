// Word by word difference between two sentences, like the redline a lawyer reads.

export type Piece = { kind: "same" | "out" | "in"; text: string };

export function redline(before: string, after: string): Piece[] {
  const a = before.split(/\s+/).filter(Boolean);
  const b = after.split(/\s+/).filter(Boolean);
  // best[i][j] is how many words the rest of a and the rest of b have in common
  const best = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      best[i][j] = a[i] === b[j] ? best[i + 1][j + 1] + 1 : Math.max(best[i + 1][j], best[i][j + 1]);

  const pieces: Piece[] = [];
  const add = (kind: Piece["kind"], word: string) => {
    const last = pieces[pieces.length - 1];
    if (last?.kind === kind) last.text += ` ${word}`;
    else pieces.push({ kind, text: word });
  };
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      add("same", a[i]);
      i++;
      j++;
    } else if (j >= b.length || (i < a.length && best[i + 1][j] >= best[i][j + 1])) add("out", a[i++]);
    else add("in", b[j++]);
  }
  return pieces;
}
