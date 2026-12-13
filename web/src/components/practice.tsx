import { useState, type FormEvent, type ReactNode } from "react";
import { api, type AnswerResult, type AnswerSource, type QuestionItem } from "../api";

// --- Text -----------------------------------------------------------------------------
// Generated text supports paragraphs, "- " bullets and **bold** only. It is rendered as
// React text nodes, never as HTML.

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? <strong key={i}>{part.slice(2, -2)}</strong> : part,
  );
}

export function RichText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];
  let para: string[] = [];
  const flush = () => {
    if (para.length) blocks.push(<p key={blocks.length}>{inline(para.join(" "))}</p>);
    if (bullets.length)
      blocks.push(
        <ul key={blocks.length}>
          {bullets.map((b, i) => (
            <li key={i}>{inline(b)}</li>
          ))}
        </ul>,
      );
    para = [];
    bullets = [];
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) {
      flush();
    } else if (/^[-•*] /.test(line)) {
      if (para.length) {
        blocks.push(<p key={blocks.length}>{inline(para.join(" "))}</p>);
        para = [];
      }
      bullets.push(line.slice(2));
    } else {
      if (bullets.length) flush();
      para.push(line);
    }
  }
  flush();
  return <div className="rich">{blocks}</div>;
}

// --- Questions --------------------------------------------------------------------------

type Props = {
  courseId: string;
  item: QuestionItem;
  source: AnswerSource;
  classId?: string | null;
  number?: number;
  onAnswered?: (result: AnswerResult) => void;
};

export function Question({ courseId, item, source, classId, number, onAnswered }: Props) {
  const [result, setResult] = useState<AnswerResult | null>(item.result);
  const [choice, setChoice] = useState<number | null>(null);
  const [value, setValue] = useState("");
  const [flipped, setFlipped] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [started] = useState(() => Date.now());

  async function send(response: unknown) {
    setBusy(true);
    setError(null);
    try {
      const r = await api.answer(courseId, item.id, {
        response,
        source,
        class_id: classId ?? null,
        duration_s: Math.round((Date.now() - started) / 1000),
      });
      setResult(r);
      onAnswered?.(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save your answer");
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (item.kind === "mcq" && choice !== null) void send(choice);
    if (item.kind === "numeric" && value.trim()) void send(value.trim());
  }

  const answered = result !== null;
  const status = !answered ? "" : result.correct ? "right" : result.dont_know ? "unknown" : "wrong";

  return (
    <div className={`question ${status}`}>
      <div className="question-prompt">
        {number !== undefined && <span className="question-number">{number}</span>}
        <span>{item.kind === "flashcard" ? <strong>{item.prompt}</strong> : item.prompt}</span>
      </div>

      {item.kind === "flashcard" ? (
        answered || flipped ? (
          <>
            <div className="flash-back">{result?.back ?? <em>…</em>}</div>
            {!answered && (
              <div className="row">
                <button type="button" className="button" disabled={busy} onClick={() => void send(true)}>
                  I knew it
                </button>
                <button type="button" className="button secondary" disabled={busy} onClick={() => void send(false)}>
                  Not yet
                </button>
              </div>
            )}
          </>
        ) : (
          <button type="button" className="button secondary" onClick={() => setFlipped(true)}>
            Show the answer
          </button>
        )
      ) : (
        <form onSubmit={submit}>
          {item.kind === "mcq" ? (
            <div className="options">
              {item.options?.map((opt, i) => {
                const picked = answered ? result.response === i : choice === i;
                const correct = answered && result.correct_index === i;
                return (
                  <label key={i} className={`option ${picked ? "picked" : ""} ${correct ? "correct" : ""}`}>
                    <input
                      type="radio"
                      name={`q-${item.id}`}
                      checked={picked}
                      disabled={answered || busy}
                      onChange={() => setChoice(i)}
                    />
                    {opt}
                  </label>
                );
              })}
            </div>
          ) : (
            <div className="numeric">
              <input
                inputMode="decimal"
                aria-label="Your answer"
                value={answered ? String(result.response ?? "") : value}
                disabled={answered || busy}
                onChange={(e) => setValue(e.target.value)}
                placeholder="Your answer"
              />
              {item.unit && <span className="muted">{item.unit}</span>}
            </div>
          )}
          {!answered && (
            <div className="row">
              <button className="button" disabled={busy || (item.kind === "mcq" ? choice === null : !value.trim())}>
                Check
              </button>
              <button type="button" className="link-button" disabled={busy} onClick={() => void send(null)}>
                I don't know yet
              </button>
            </div>
          )}
        </form>
      )}

      {answered && item.kind !== "flashcard" && (
        <div className="feedback">
          <strong>{result.correct ? "Correct." : result.dont_know ? "No problem: here's the answer." : "Not quite."}</strong>{" "}
          {item.kind === "numeric" && !result.correct && <>The answer is {result.display}. </>}
          {item.kind === "mcq" && !result.correct && result.correct_index !== undefined && (
            <>The answer is “{item.options?.[result.correct_index]}”. </>
          )}
          {result.explanation}
          {result.misconception && !result.correct && (
            <div className="misconception">Added to your mistakes journal: {result.misconception}</div>
          )}
        </div>
      )}
      {answered && item.kind === "flashcard" && (
        <div className="feedback">{result.correct ? "Nice. It will come back later." : "It will come back soon for another go."}</div>
      )}
      {error && <p className="error-note">{error}</p>}
    </div>
  );
}

export function score(items: QuestionItem[], results: Record<string, AnswerResult>): { done: number; right: number } {
  let done = 0;
  let right = 0;
  for (const it of items) {
    const r = results[it.id] ?? it.result;
    if (r) {
      done += 1;
      if (r.correct) right += 1;
    }
  }
  return { done, right };
}
