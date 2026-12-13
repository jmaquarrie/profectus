import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError, type TutorMode, type TutorSession } from "../api";
import { RichText } from "./practice";
import { ErrorNote } from "./Working";

const NOTE_LABEL = { gap: "Gap", misconception: "Misconception", strength: "Strength" } as const;

/**
 * The Tutor beside a class. Ask: questions about the material, answered Socratically.
 * Teach-back: the learner explains the idea to a curious newcomer, who notes gaps.
 * The Tutor sees the class material but never the check questions.
 */
export function TutorPanel({ courseId, classId }: { courseId: string; classId: string }) {
  const [mode, setMode] = useState<TutorMode>("ask");
  const [session, setSession] = useState<TutorSession | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [fresh, setFresh] = useState(false); // next message starts a new conversation
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    setSession(null);
    setError(null);
    setFresh(false);
    api
      .tutor(courseId, classId, mode)
      .then((s) => live && setSession(s))
      .catch((e: unknown) => live && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [courseId, classId, mode]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [session?.transcript.length, busy]);

  async function send(body: { message?: string; new?: boolean }) {
    setBusy(true);
    setError(null);
    try {
      setSession(await api.sendTutor(courseId, classId, { mode, ...(fresh ? { new: true } : {}), ...body }));
      setText("");
      setFresh(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (text.trim()) void send({ message: text.trim() });
  }

  const transcript = session?.transcript ?? [];
  const started = transcript.length > 0;
  return (
    <section className="card tutor">
      <div className="tutor-head">
        <h2>Tutor</h2>
        <div className="segmented" role="tablist">
          {(["ask", "teach_back"] as const).map((m) => (
            <button key={m} role="tab" aria-selected={mode === m} className={mode === m ? "on" : ""} disabled={busy} onClick={() => setMode(m)}>
              {m === "ask" ? "Ask" : "Teach-back"}
            </button>
          ))}
        </div>
      </div>
      <p className="card-subtitle">
        {mode === "ask"
          ? "Ask about anything in this class. The Tutor guides rather than just telling."
          : "Explain the idea to a curious newcomer. Gaps they spot go in your journal."}
      </p>

      <div className="transcript" aria-live="polite">
        {transcript.map((m, i) => (
          <div key={i} className={`bubble ${m.role === "user" ? "mine" : "theirs"}`}>
            <RichText text={m.content} />
          </div>
        ))}
        {busy && <div className="bubble theirs typing">Thinking…</div>}
        <div ref={end} />
      </div>

      {mode === "teach_back" && !started && !busy ? (
        <button className="button" onClick={() => void send({})}>
          Start teach-back
        </button>
      ) : (
        <form className="tutor-input" onSubmit={submit}>
          <textarea
            rows={3}
            value={text}
            placeholder={mode === "ask" ? "Ask a question…" : "Explain it in your own words…"}
            disabled={busy}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) submit(e);
            }}
          />
          <div className="row">
            <button className="button" disabled={busy || !text.trim()}>
              Send
            </button>
            {started && (
              <button type="button" className="button ghost" disabled={busy} onClick={() => {
                  // Teach-back opens a new round with the newcomer's greeting; Ask waits for a question.
                  if (mode === "teach_back") void send({ new: true });
                  else {
                    setFresh(true);
                    setSession((s) => s && { ...s, transcript: [], notes: [] });
                  }
                }}
              >
                New conversation
              </button>
            )}
          </div>
        </form>
      )}
      <ErrorNote error={error} />

      {session && session.notes.length > 0 && (
        <div className="tutor-notes">
          <h3>Noticed</h3>
          <ul>
            {session.notes.map((n, i) => (
              <li key={i}>
                <span className={`tag ${n.kind}`}>{NOTE_LABEL[n.kind]}</span> {n.note}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
