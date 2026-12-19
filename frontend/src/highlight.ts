// Finds where a quote sits on a PDF page, so we can mark it.

export type Item = { str: string };
export type Span = { item: number; from: number; to: number };

// Letters and digits only. PDFs and quotes often disagree about spaces and dashes.
const keep = /[\p{L}\p{N}]/u;

export function findQuote(items: Item[], quote: string): Span[] {
  const where: { item: number; at: number }[] = [];
  let page = "";
  items.forEach((item, index) => {
    [...item.str].forEach((letter, at) => {
      if (!keep.test(letter)) return;
      const lower = letter.toLowerCase();
      page += lower;
      for (let n = 0; n < lower.length; n++) where.push({ item: index, at });
    });
  });
  const wanted = [...quote].filter((c) => keep.test(c)).join("").toLowerCase();
  if (wanted.length < 8) return [];
  let start = page.indexOf(wanted);
  let length = wanted.length;
  if (start < 0) {
    // The sentence may run onto the next page. Mark the part that is on this one.
    length = Math.min(40, wanted.length);
    start = page.indexOf(wanted.slice(0, length));
    if (start < 0) return [];
    while (start + length < page.length && page[start + length] === wanted[length]) length++;
  }
  const spans: Span[] = [];
  for (const { item, at } of where.slice(start, start + length)) {
    const last = spans[spans.length - 1];
    if (last?.item === item) last.to = at + 1;
    else spans.push({ item, from: at, to: at + 1 });
  }
  return spans;
}
