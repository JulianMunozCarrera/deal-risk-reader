// Talks to the server. In the demo there is no server, so it reads saved files instead.

export const DEMO = import.meta.env.MODE === "demo";

export type Report = { company: string; year: number; url: string };
export type Sentence = { page: number; text: string };
export type Label = "new" | "gone" | "changed" | "reworded" | "same";
export type Row = {
  label: Label;
  name: string;
  old_name: string | null;
  old_page: number | null;
  new_page: number | null;
  added: Sentence[];
  removed: Sentence[];
  reworded: { old: Sentence; new: Sentence }[];
  judgement?: { direction: "worse" | "better" | "unclear"; summary: string } | null;
};
export type Comparison = { company: string; old: number; new: number; rows: Row[] };
export type Risk = {
  name: string;
  page: number;
  score?: { type: string; seriousness: number; reason: string; quote: string; quote_page: number } | null;
};
export type Scorecard = { company: string; year: number; risks: Risk[] };
export type Claim = { text: string; citations: { page: number; quote: string }[] };
export type Reply = {
  mode?: "answer" | "passages";
  found: boolean;
  claims: Claim[];
  dropped: number;
  message?: string;
  passages?: { page: number; section: string; text: string }[];
};
export type Info = { reports: Report[]; can_answer: boolean; examples: { question: string; year: number }[] };

async function read<T>(path: string, options?: RequestInit): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(path, options);
  } catch {
    throw new Error("No connection. Check your internet and try again.");
  }
  if (!reply.ok) {
    const body = await reply.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Something went wrong. Please try again.");
  }
  return reply.json();
}

const at = (live: string, saved: string) => (DEMO ? `./data/${saved}` : live);

export const getInfo = () => read<Info>(at("/api/info", "info.json"));
export const getComparison = () => read<Comparison>(at("/api/compare", "compare.json"));
export const getScorecard = (year: number) => read<Scorecard>(at(`/api/scorecard/${year}`, `risks_${year}.json`));
export const ask = (question: string, year: number) =>
  read<Reply>("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, year }),
  });
