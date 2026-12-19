import { expect, test } from "vitest";
import { findQuote } from "./highlight";
import { redline } from "./redline";

const join = (kind: string, pieces: ReturnType<typeof redline>) =>
  pieces
    .filter((p) => p.kind === "same" || p.kind === kind)
    .map((p) => p.text)
    .join(" ");

test("a redline holds both sentences in full", () => {
  const before = "Costs may rise if fuel prices go up.";
  const after = "Costs will rise if fuel and wage prices go up.";
  const pieces = redline(before, after);
  expect(join("out", pieces)).toBe(before);
  expect(join("in", pieces)).toBe(after);
  expect(pieces.filter((p) => p.kind === "out").map((p) => p.text)).toEqual(["may"]);
});

test("equal sentences have no changes", () => {
  expect(redline("one two", "one two")).toEqual([{ kind: "same", text: "one two" }]);
});

test("a quote is found across lines and odd spaces", () => {
  const items = [{ str: "The Company\u2019s de" }, { str: "bt may rise. " }, { str: "Other text" }];
  expect(findQuote(items, "Company's debt may rise")).toEqual([
    { item: 0, from: 4, to: 16 },
    { item: 1, from: 0, to: 11 },
  ]);
});

test("a quote that is not there marks nothing", () => {
  expect(findQuote([{ str: "Nothing to see on this page" }], "our debt doubled this year")).toEqual([]);
});

test("a sentence that runs onto the next page is marked up to the end of this one", () => {
  const items = [{ str: "The bank could lose its licence if rules change and" }];
  const found = findQuote(items, "The bank could lose its licence if rules change and fines go up");
  expect(found).toEqual([{ item: 0, from: 0, to: 51 }]);
});
