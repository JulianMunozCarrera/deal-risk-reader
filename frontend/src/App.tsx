import { lazy, Suspense, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ask, DEMO, getComparison, getInfo, getScorecard, type Comparison, type Info, type Label, type Reply, type Row, type Scorecard } from "./api";
import { redline } from "./redline";
import type { Target } from "./PdfPane";

// The PDF code is big, so it loads on its own. The demo has no PDF and leaves it out.
const PdfPane = import.meta.env.MODE === "demo" ? null : lazy(() => import("./PdfPane"));

type Open = (target: Target) => void;
const LABELS: Record<Label, string> = {
  new: "New this year",
  gone: "Gone",
  changed: "Changed",
  reworded: "Small edits",
  same: "Same",
};

export default function App() {
  const [info, setInfo] = useState<Info | null>(null);
  const [problem, setProblem] = useState("");
  const [tab, setTab] = useState<"changes" | "ask" | "risks">("changes");
  const [target, setTarget] = useState<Target | null>(null);

  useEffect(() => {
    getInfo().then(setInfo, (e: Error) => setProblem(e.message));
  }, []);

  if (problem) return <p className="note page">{problem}</p>;
  if (!info) return <p className="note page">Loading the reports…</p>;

  const open: Open = (next) => {
    if (DEMO) {
      const report = info.reports.find((r) => r.year === next.year);
      window.open(`${report?.url}#page=${next.page}`, "_blank", "noreferrer");
    } else setTarget(next);
  };
  const newest = info.reports[info.reports.length - 1];
  const tabs = [["changes", "What changed"], ...(DEMO ? [] : [["ask", "Ask"]]), ["risks", "All risks"]] as [typeof tab, string][];

  return (
    <div className={target ? "layout with-pdf" : "layout"}>
      <main>
        <header>
          <h1>Deal Risk Reader</h1>
          <p>
            What changed in the business risks of {newest.company} between its {info.reports[0].year} and {newest.year} annual reports. Every line has a page number, so you can check it.
          </p>
        </header>
        <nav aria-label="Sections">
          {tabs.map(([key, label]) => (
            <button key={key} aria-current={tab === key} onClick={() => setTab(key)}>
              {label}
            </button>
          ))}
        </nav>
        {tab === "changes" && <Changes open={open} />}
        {tab === "ask" && <Ask info={info} open={open} />}
        {tab === "risks" && <Risks info={info} open={open} />}
        <footer>
          <p>
            This is a reading aid, not investment advice. It only shows what a company chose to write. The full reports are on the company's site:{" "}
            {info.reports.map((r, i) => (
              <span key={r.year}>
                {i > 0 && ", "}
                <a href={r.url} target="_blank" rel="noreferrer">
                  {r.company} {r.year}
                </a>
              </span>
            ))}
            . Student project by Julian Munoz, not connected to {newest.company}. <a href="https://github.com/JulianMunozCarrera/deal-risk-reader">Code</a>
          </p>
        </footer>
      </main>
      {target && PdfPane && (
        <Suspense fallback={<aside className="pdf"><p className="note">Opening the report…</p></aside>}>
          <PdfPane reports={info.reports} target={target} onMove={setTarget} onClose={() => setTarget(null)} />
        </Suspense>
      )}
    </div>
  );
}

function PageLink({ year, page, quote, open, children }: { year: number; page: number; quote?: string; open: Open; children?: ReactNode }) {
  return (
    <button className="page-link" onClick={() => open({ year, page, quote })} aria-label={`Open the ${year} report on page ${page}`}>
      {children ?? `${year}, p. ${page}`}
    </button>
  );
}

function useLoad<T>(load: () => Promise<T>, key: unknown): { data?: T; problem?: string } {
  const [value, setValue] = useState<{ key: unknown; data?: T; problem?: string }>({ key: null });
  useEffect(() => {
    let stop = false;
    load().then(
      (data) => !stop && setValue({ key, data }),
      (e: Error) => !stop && setValue({ key, problem: e.message }),
    );
    return () => {
      stop = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return value.key === key ? value : {};
}

function Changes({ open }: { open: Open }) {
  const { data, problem } = useLoad<Comparison>(getComparison, "compare");
  if (problem) return <p className="note">{problem}</p>;
  if (!data) return <p className="note">Comparing the two reports…</p>;

  const count = (label: Label) => data.rows.filter((r) => r.label === label).length;
  const big = data.rows.filter((r) => r.label === "new" || r.label === "gone" || r.label === "changed");
  const small = data.rows.filter((r) => r.label === "reworded");
  const same = data.rows.filter((r) => r.label === "same");
  return (
    <section>
      <p className="lead">
        {data.rows.length} named risks. {count("new")} new, {count("gone")} gone, {count("changed")} changed, {count("reworded")} with small edits, and {count("same")} that match word for word.
      </p>
      <p className="legend">
        <del>Red was removed.</del> <ins>Blue was added.</ins>
      </p>
      {big.map((row) => (
        <Change key={row.label + row.name} row={row} data={data} open={open} />
      ))}
      {small.length > 0 && <h2 className="group">Small edits</h2>}
      {small.map((row) => (
        <Change key={row.name} row={row} data={data} open={open} />
      ))}
      <h2 className="group">Word for word the same</h2>
      <ul className="same">
        {same.map((row) => (
          <li key={row.name}>
            <span>{row.name}</span>
            <span className="pages">
              <PageLink year={data.old} page={row.old_page!} open={open} /> <PageLink year={data.new} page={row.new_page!} open={open} />
            </span>
          </li>
        ))}
      </ul>
      <p className="note">
        "New" means new in this annual report. The company says this list is only a part of its risks, and that the full list is in another filing, its Annual Information Form. Dates that moved forward one year are not counted as changes. Page numbers count from the first page of the PDF, so they are higher than the ones printed on the page.
      </p>
    </section>
  );
}

const FIRST = 3;

function Change({ row, data, open }: { row: Row; data: Comparison; open: Open }) {
  const [all, setAll] = useState(false);
  const lines = [
    ...row.removed.map((s) => ({ key: `out${s.text}`, page: s.page, year: data.old, quote: s.text, body: <del>{s.text}</del> })),
    ...row.added.map((s) => ({ key: `in${s.text}`, page: s.page, year: data.new, quote: s.text, body: <ins>{s.text}</ins> })),
    ...row.reworded.map((pair) => ({
      key: `re${pair.new.text}`,
      page: pair.new.page,
      year: data.new,
      quote: pair.new.text,
      body: redline(pair.old.text, pair.new.text).map((piece, i) =>
        piece.kind === "same" ? <span key={i}>{piece.text} </span> : piece.kind === "out" ? <span key={i}><del>{piece.text}</del> </span> : <span key={i}><ins>{piece.text}</ins> </span>,
      ),
    })),
  ];
  const shown = all ? lines : lines.slice(0, FIRST);
  return (
    <article className="change">
      <div className="title">
        <h2>{row.name}</h2>
        {row.label !== "reworded" && <span className={`label ${row.label}`}>{LABELS[row.label]}</span>}
      </div>
      {row.old_name && <p className="soft">Called "{row.old_name}" in {data.old}.</p>}
      {row.judgement && (
        <p className="judgement">
          <strong>{{ worse: "Looks worse.", better: "Looks better.", unclear: "Hard to say." }[row.judgement.direction]}</strong> {row.judgement.summary}
        </p>
      )}
      {shown.map((line) => (
        <div className="line" key={line.key}>
          <PageLink year={line.year} page={line.page} quote={line.quote} open={open} />
          <p>{line.body}</p>
        </div>
      ))}
      {lines.length > FIRST && (
        <button className="more" onClick={() => setAll(!all)}>
          {all ? "Show less" : `Show ${lines.length - FIRST} more`}
        </button>
      )}
    </article>
  );
}

function Ask({ info, open }: { info: Info; open: Open }) {
  const years = info.reports.map((r) => r.year);
  const [year, setYear] = useState(years[years.length - 1]);
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState<(Reply & { year: number; question: string }) | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async (text: string, from: number) => {
    setBusy(true);
    setProblem("");
    setReply(null);
    try {
      setReply({ ...(await ask(text, from)), year: from, question: text });
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(false);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (question.trim().length > 2 && !busy) void send(question.trim(), year);
  };
  const starters = info.examples.length ? info.examples : [{ question: "How could a cyber attack hurt the company?", year }, { question: "What does it say about tariffs?", year }];

  return (
    <section>
      <form onSubmit={submit}>
        <label htmlFor="question">Ask about one report</label>
        <div className="ask">
          <select aria-label="Report year" value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
          <input id="question" value={question} maxLength={300} onChange={(e) => setQuestion(e.target.value)} placeholder="What could stop stores from getting stock?" />
          <button className="send" disabled={busy || question.trim().length < 3}>
            Ask
          </button>
        </div>
      </form>
      {!reply && !busy && !problem && (
        <div className="starters">
          {starters.map((s) => (
            <button key={s.question} onClick={() => { setQuestion(s.question); setYear(s.year); void send(s.question, s.year); }}>
              {s.question}
            </button>
          ))}
        </div>
      )}
      <div aria-live="polite">
        {busy && <p className="note">Reading the {year} report…</p>}
        {problem && <p className="note problem">{problem}</p>}
        {reply && <Answer reply={reply} open={open} />}
      </div>
    </section>
  );
}

function Answer({ reply, open }: { reply: Reply & { year: number; question: string }; open: Open }) {
  if (reply.mode === "passages")
    return (
      <>
        <p className="lead">{reply.passages?.length ? "Closest passages in the report. Written answers are switched off on this copy." : "No passage in this report uses those words."}</p>
        {reply.passages?.map((p) => (
          <article className="change" key={p.page + p.text.slice(0, 40)}>
            <div className="line">
              <PageLink year={reply.year} page={p.page} quote={p.text.split(/(?<=[.!?])\s/)[0]} open={open} />
              <p>{p.text.length > 420 ? `${p.text.slice(0, 420)}…` : p.text}</p>
            </div>
          </article>
        ))}
      </>
    );
  if (!reply.found) return <p className="lead">{reply.message || "I could not find that in this report."}</p>;
  return (
    <article className="change">
      {reply.claims.map((claim) => (
        <div className="claim" key={claim.text}>
          <p>{claim.text}</p>
          {claim.citations.map((c) => (
            <div className="line" key={c.quote}>
              <PageLink year={reply.year} page={c.page} quote={c.quote} open={open} />
              <p className="soft">"{c.quote}"</p>
            </div>
          ))}
        </div>
      ))}
      {reply.dropped > 0 && (
        <p className="note">
          {reply.dropped} {reply.dropped === 1 ? "claim was" : "claims were"} left out, because the quote was not really on the page.
        </p>
      )}
    </article>
  );
}

function Risks({ info, open }: { info: Info; open: Open }) {
  const years = info.reports.map((r) => r.year);
  const [year, setYear] = useState(years[years.length - 1]);
  const { data, problem } = useLoad<Scorecard>(() => getScorecard(year), year);
  const scored = data?.risks.some((r) => r.score);
  const list = scored ? [...data!.risks].sort((a, b) => (b.score?.seriousness ?? 0) - (a.score?.seriousness ?? 0)) : data?.risks;
  return (
    <section>
      <div className="years wide" role="group" aria-label="Report year">
        {years.map((y) => (
          <button key={y} aria-pressed={y === year} onClick={() => setYear(y)}>
            {y}
          </button>
        ))}
      </div>
      {problem && <p className="note">{problem}</p>}
      {!data && !problem && <p className="note">Loading the risks…</p>}
      {data && <p className="lead">{scored ? `${data.risks.length} risks, the most serious first. The score is the model's opinion of the text, from 1 to 5.` : `${data.risks.length} risks, in the order the company lists them.`}</p>}
      <ul className="same">
        {list?.map((risk) => (
          <li key={risk.name + risk.page}>
            <span>
              {risk.name}
              {risk.score && <span className="soft reason">{risk.score.reason}</span>}
            </span>
            <span className="pages">
              {risk.score && <span className="score" aria-label={`${risk.score.seriousness} out of 5`}>{risk.score.seriousness}/5</span>}
              <PageLink year={year} page={risk.score?.quote_page ?? risk.page} quote={risk.score?.quote ?? risk.name} open={open} />
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
