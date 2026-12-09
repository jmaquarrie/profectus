import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Capture, CourseDetail, PlanView } from "../api";
import { formatDate, LEVEL_LABEL } from "../courses";
import { Card } from "./Page";

const SKILL_LABEL: Record<string, string> = {
  conceptual: "Conceptual",
  procedural: "Procedural",
  language: "Language",
  creative: "Creative",
  physical: "Physical",
  mixed: "Mixed",
};
const FORMAT_LABEL: Record<string, string> = { audio: "Audio", reading: "Reading", video: "Video", hands_on: "Hands-on" };

// --- Kickoff ------------------------------------------------------------------------

export function KickoffChat({
  course,
  busy,
  onSend,
}: {
  course: CourseDetail;
  busy: boolean;
  onSend: (text: string) => Promise<boolean>;
}) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const transcript = course.kickoff?.transcript ?? [];
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [transcript.length, busy]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!text.trim() || busy) return;
    if (await onSend(text)) setText("");
  }

  return (
    <Card title="Conversation" className="chat">
      <div className="messages">
        {transcript.map((m, i) => (
          <div key={i} className={`bubble ${m.role === "user" ? "mine" : "theirs"}`}>
            {m.content}
          </div>
        ))}
        {busy && <div className="bubble theirs typing">Thinking…</div>}
        <div ref={end} />
      </div>
      <form className="composer" onSubmit={submit}>
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Type your answer…"
          aria-label="Message"
          disabled={busy}
          autoFocus
        />
        <button className="button" disabled={busy || !text.trim()}>
          Send
        </button>
      </form>
    </Card>
  );
}

function yesNo(v: boolean | null): string | null {
  return v === null ? null : v ? "Yes" : "No";
}

export function CapturePanel({ capture, sources }: { capture: Capture; sources?: number }) {
  const a = capture.availability;
  const m = capture.motivation;
  const rows: [string, string | null][] = [
    ["Goal", capture.goal],
    ["Done looks like", capture.definition_of_done],
    ["Skill type", capture.skill_type ? SKILL_LABEL[capture.skill_type] : null],
    [
      "Weekly capacity",
      a.days_per_week && a.minutes_per_session ? `${a.days_per_week} × ${a.minutes_per_session} min sessions` : null,
    ],
    ["Commute audio", yesNo(a.commute_audio)],
    [
      "Keeping on track",
      m.style ? (m.style === "streaks" ? "Streaks and points" : "Gentle nudges") : null,
    ],
    ["Formats", capture.formats.length ? capture.formats.map((f) => FORMAT_LABEL[f] ?? f).join(", ") : null],
    [
      "Real data you allow",
      capture.data_permissions_confirmed
        ? capture.data_permissions.length
          ? capture.data_permissions.join(", ")
          : "None"
        : null,
    ],
  ];
  if (sources !== undefined) rows.push(["Curriculum sources", `${sources} found`]);
  return (
    <Card title="Your course, so far">
      <dl className="facts">
        {rows.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd className={v ? "" : "muted"}>{v ?? "Not set yet"}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

// --- Topic map ------------------------------------------------------------------------

export function TopicMapCard({ course }: { course: CourseDetail }) {
  const tm = course.topic_map;
  const [open, setOpen] = useState(false);
  if (!tm) return null;
  const sourceById = new Map(tm.sources.map((s) => [s.id, s]));
  const shown = open ? tm.topics : tm.topics.slice(0, 10);
  return (
    <Card title="Your curriculum" subtitle={`${tm.topics.length} topics merged from ${tm.sources.length} sources, in teaching order`}>
      <ol className="topic-map">
        {shown.map((t) => (
          <li key={t.key}>
            <div className="topic-row">
              <span>{t.title}</span>
              <span className="weight" title={`${Math.round(t.agreement * 100)}% of sources agree`}>
                <span style={{ width: `${Math.round(t.weight * 100)}%` }} />
              </span>
            </div>
            <div className="muted small">
              {t.sources.map((id) => sourceById.get(id)?.title).filter(Boolean).join(" · ")}
            </div>
          </li>
        ))}
      </ol>
      {tm.topics.length > 10 && (
        <button type="button" className="link-button dark" onClick={() => setOpen(!open)}>
          {open ? "Show fewer" : `Show all ${tm.topics.length} topics`}
        </button>
      )}
      <h3>Why these sources</h3>
      <ul className="sources">
        {tm.sources.map((s) => (
          <li key={s.id}>
            <span className="tag">{s.kind}</span>{" "}
            {s.url ? (
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.title}
              </a>
            ) : (
              s.title
            )}
            <div className="muted small">{s.why_chosen}</div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

// --- Diagnostic -----------------------------------------------------------------------

export function DiagnosticForm({
  course,
  busy,
  onSubmit,
}: {
  course: CourseDetail;
  busy: boolean;
  onSubmit: (answers: Record<string, number | null>) => void;
}) {
  const items = course.diagnostic?.items ?? [];
  const [answers, setAnswers] = useState<Record<string, number | null>>({});
  const done = items.filter((it) => it.id in answers).length;

  return (
    <Card
      title="Where are you starting from?"
      subtitle={`${items.length} quick questions. Not sure? Choose "I don't know": it helps place you accurately.`}
    >
      <form
        className="diagnostic"
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(answers);
        }}
      >
        {items.map((it, n) => (
          <fieldset key={it.id}>
            <legend>
              <span className="muted small">
                {n + 1}. {it.topic_title}
              </span>
              <br />
              {it.prompt}
            </legend>
            {[...it.options.map((o, i) => [o, i] as const), ["I don't know", null] as const].map(([label, value]) => (
              <label key={String(value)} className={value === null ? "dont-know" : ""}>
                <input
                  type="radio"
                  name={it.id}
                  checked={it.id in answers && answers[it.id] === value}
                  onChange={() => setAnswers({ ...answers, [it.id]: value })}
                />
                {label}
              </label>
            ))}
          </fieldset>
        ))}
        <div className="form-footer">
          <span className="muted">
            {done} of {items.length} answered
          </span>
          <button className="button" disabled={busy || done < items.length}>
            Finish the diagnostic
          </button>
        </div>
      </form>
    </Card>
  );
}

export function DiagnosticResults({ course }: { course: CourseDetail }) {
  const results = course.diagnostic?.results ?? [];
  if (!results.length) return null;
  return (
    <Card title="Your starting levels" subtitle="Worked out from your answers, per topic">
      <ul className="levels">
        {results.map((r) => (
          <li key={r.topic_key}>
            <span>{r.topic_title}</span>
            <span className={`level ${r.level}`}>{LEVEL_LABEL[r.level] ?? r.level}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

// --- Plan -----------------------------------------------------------------------------

export function PlanReview({
  plan,
  busy,
  onRegenerate,
  onAccept,
}: {
  plan: PlanView;
  busy: boolean;
  onRegenerate: (feedback: string) => void;
  onAccept: () => void;
}) {
  const [feedback, setFeedback] = useState("");
  const p = plan.preview;
  return (
    <>
      <Card title={plan.plan.title} subtitle={`${LEVEL_LABEL[plan.level_from]} → ${LEVEL_LABEL[plan.level_to]}`} className="wide">
        <div className="stats">
          <div>
            <strong>{p.topics}</strong>
            <span>topics</span>
          </div>
          <div>
            <strong>{p.classes}</strong>
            <span>classes</span>
          </div>
          <div>
            <strong>{p.sessions_per_week} × {p.minutes_per_session} min</strong>
            <span>per week</span>
          </div>
          <div>
            <strong>{formatDate(p.forecast_gate_date)}</strong>
            <span>gate forecast</span>
          </div>
        </div>
        <p>{plan.plan.rationale}</p>
        {plan.warnings.length > 0 && (
          <ul className="warnings">
            {plan.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}
        <h3>Capstone</h3>
        <p>{plan.plan.capstone_brief}</p>
      </Card>
      <Card title="The road ahead" subtitle="Every topic in this milestone, with its objectives and planned classes">
        <ol className="plan-topics">
          {plan.plan.topics.map((t, i) => (
            <li key={i}>
              <details>
                <summary>
                  <span>{t.title}</span>
                  <span className="muted small">{t.classes.length} classes</span>
                </summary>
                {t.summary && <p className="muted">{t.summary}</p>}
                <ul>
                  {t.objectives.map((o, j) => (
                    <li key={j}>
                      <span className="tag">{o.bloom_level}</span> {o.statement}
                    </li>
                  ))}
                </ul>
                <ol className="muted">
                  {t.classes.map((c, j) => (
                    <li key={j}>{c.title}</li>
                  ))}
                </ol>
              </details>
            </li>
          ))}
        </ol>
      </Card>
      <Card title="Does this feel right?">
        <div className="journal-form">
          <textarea
            rows={3}
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            placeholder="Anything to change? e.g. more practice early on, skip something you know…"
            disabled={busy}
          />
          <div className="actions">
            <button className="button secondary" disabled={busy || !feedback.trim()} onClick={() => onRegenerate(feedback)}>
              Redo the plan with these changes
            </button>
            <button className="button" disabled={busy} onClick={onAccept}>
              Accept plan and start
            </button>
          </div>
        </div>
      </Card>
    </>
  );
}
