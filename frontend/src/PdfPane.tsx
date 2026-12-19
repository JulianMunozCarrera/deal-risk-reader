import { useEffect, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import type { Report } from "./api";
import { findQuote, type Item } from "./highlight";

pdfjs.GlobalWorkerOptions.workerSrc = worker;

export type Target = { year: number; page: number; quote?: string };
type Props = { reports: Report[]; target: Target; onMove: (target: Target) => void; onClose: () => void };
type Mark = { left: number; top: number; width: number; height: number };

export default function PdfPane({ reports, target, onMove, onClose }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const [doc, setDoc] = useState<{ year: number; file: pdfjs.PDFDocumentProxy } | null>(null);
  const [marks, setMarks] = useState<Mark[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const report = reports.find((r) => r.year === target.year);

  useEffect(() => {
    let stop = false;
    setState("loading");
    const task = pdfjs.getDocument({ url: `/api/pdf/${target.year}` });
    task.promise.then(
      (file) => !stop && setDoc({ year: target.year, file }),
      () => !stop && setState("failed"),
    );
    return () => {
      stop = true;
      setDoc(null); // a closed file can not be read again
      void task.destroy();
    };
  }, [target.year]);

  useEffect(() => {
    if (!doc || doc.year !== target.year || !canvas.current || !frame.current) return;
    let stop = false;
    let drawing: pdfjs.RenderTask | undefined;
    setMarks([]);
    setState("loading");
    (async () => {
      const page = await doc.file.getPage(Math.min(Math.max(1, target.page), doc.file.numPages));
      if (stop || !canvas.current || !frame.current) return;
      const natural = page.getViewport({ scale: 1 });
      const view = page.getViewport({ scale: frame.current.clientWidth / natural.width });
      const sharp = Math.min(window.devicePixelRatio || 1, 2);
      // Draw on a fresh canvas, then copy. Two drawings can never fight over the same one.
      const draft = document.createElement("canvas");
      draft.width = Math.floor(view.width * sharp);
      draft.height = Math.floor(view.height * sharp);
      drawing = page.render({ canvas: draft, viewport: view, transform: [sharp, 0, 0, sharp, 0, 0] });
      await drawing.promise;
      if (stop || !canvas.current) return;
      canvas.current.width = draft.width;
      canvas.current.height = draft.height;
      canvas.current.getContext("2d")?.drawImage(draft, 0, 0);
      if (target.quote) {
        const text = await page.getTextContent();
        const items = text.items.filter((i): i is (typeof text.items)[number] & { str: string; transform: number[]; width: number } => "str" in i);
        const found = findQuote(items as Item[], target.quote).map(({ item, from, to }) => {
          const { str, transform, width } = items[item];
          const [left, bottom] = view.convertToViewportPoint(transform[4], transform[5]);
          const wide = width * view.scale;
          const high = Math.hypot(transform[2], transform[3]) * view.scale;
          return {
            left: ((left + (wide * from) / str.length) / view.width) * 100,
            top: ((bottom - high * 0.95) / view.height) * 100,
            width: ((wide * (to - from)) / str.length / view.width) * 100,
            height: ((high * 1.25) / view.height) * 100,
          };
        });
        if (!stop) {
          setMarks(found);
          const top = found.length ? (found[0].top / 100) * view.height : 0;
          frame.current?.parentElement?.scrollTo({ top: Math.max(0, top - 140) });
        }
      }
      if (!stop) setState("ready");
    })().catch((e) => { if (!stop) { console.error(e); setState("failed"); } });
    return () => {
      stop = true;
      drawing?.cancel();
    };
  }, [doc, target]);

  const pages = doc?.year === target.year ? doc.file.numPages : undefined;
  const go = (page: number) => onMove({ year: target.year, page });

  return (
    <aside className="pdf" aria-label="The report">
      <div className="pdf-bar">
        <div className="years" role="group" aria-label="Which report">
          {reports.map((r) => (
            <button key={r.year} aria-pressed={r.year === target.year} onClick={() => onMove({ year: r.year, page: target.page })}>
              {r.year}
            </button>
          ))}
        </div>
        <div className="pager">
          <button onClick={() => go(target.page - 1)} disabled={target.page <= 1} aria-label="Page before">
            ‹
          </button>
          <span aria-live="polite">
            Page {target.page}
            {pages && <span className="total"> of {pages}</span>}
          </span>
          <button onClick={() => go(target.page + 1)} disabled={!!pages && target.page >= pages} aria-label="Next page">
            ›
          </button>
        </div>
        <button className="close" onClick={onClose}>
          Close
        </button>
      </div>
      <div className="pdf-scroll">
        {state === "failed" && (
          <p className="note">
            This page could not be opened here.{" "}
            <a href={`${report?.url}#page=${target.page}`} target="_blank" rel="noreferrer">
              Open it on the company's own site
            </a>
            .
          </p>
        )}
        {/* This stays on the page after a failure, so the next click can try again. */}
        <div className="paper" hidden={state === "failed"} ref={frame} aria-busy={state === "loading"}>
            <canvas ref={canvas} role="img" aria-label={`${report?.company} ${target.year} report, page ${target.page}`} />
            {marks.map((m, i) => (
              <i key={i} className="mark" style={{ left: `${m.left}%`, top: `${m.top}%`, width: `${m.width}%`, height: `${m.height}%` }} />
            ))}
        </div>
      </div>
    </aside>
  );
}
