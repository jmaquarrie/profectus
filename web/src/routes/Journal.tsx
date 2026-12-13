import { useEffect, useState, type FormEvent } from "react";
import { api, type CourseTutorNote, type JournalEntry, type Mistake } from "../api";
import { Card, Empty, PageHeader } from "../components/Page";
import { ErrorNote } from "../components/Working";
import { formatDate } from "../courses";
import { useCurrentCourse } from "../useCurrentCourse";

const PROMPT = "How do you feel you're progressing, and what's getting in the way?";

function answerText(m: Mistake): string {
  if (m.kind === "mcq" && m.options && typeof m.your_answer === "number") return m.options[m.your_answer] ?? "";
  return String(m.your_answer ?? "");
}

function rightText(m: Mistake): string {
  if (m.kind === "mcq" && m.options && m.correct_index !== undefined) return m.options[m.correct_index] ?? "";
  return m.display ?? m.back ?? "";
}

export function Journal() {
  const { course } = useCurrentCourse();
  const [entries, setEntries] = useState<JournalEntry[]>([]);
  const [mistakes, setMistakes] = useState<Mistake[]>([]);
  const [body, setBody] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showResolved, setShowResolved] = useState(false);
  const [notes, setNotes] = useState<CourseTutorNote[]>([]);

  useEffect(() => {
    if (!course) return;
    api.journal(course.id).then(setEntries, (e) => setError(e.message));
    api.mistakes(course.id).then(setMistakes, (e) => setError(e.message));
    api.tutorNotes(course.id).then(setNotes, (e) => setError(e.message));
  }, [course]);

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!course || !body.trim()) return;
    setSaving(true);
    try {
      const entry = await api.addJournal(course.id, { prompt: PROMPT, body });
      setEntries([entry, ...entries]);
      setBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't save");
    } finally {
      setSaving(false);
    }
  }

  const open = mistakes.filter((m) => !m.resolved_at);
  const shown = showResolved ? mistakes : open;
  const byTag = new Map<string, Mistake[]>();
  for (const m of shown) {
    const tag = m.misconception ?? "Untagged slips";
    byTag.set(tag, [...(byTag.get(tag) ?? []), m]);
  }

  return (
    <>
      <PageHeader eyebrow={course ? `Reflection · ${course.title}` : "Reflection"} title="Journal" />
      <ErrorNote error={error} />
      <div className="grid-2">
        <Card title="This week's prompt" subtitle={PROMPT}>
          <form className="journal-form" onSubmit={save}>
            <textarea rows={6} placeholder="Write a few lines…" value={body} onChange={(e) => setBody(e.target.value)} disabled={!course} />
            <button className="button secondary" disabled={!course || saving || !body.trim()}>
              Save entry
            </button>
          </form>
          {entries.length > 0 && (
            <ul className="entries">
              {entries.map((e) => (
                <li key={e.id}>
                  <div className="muted small">{formatDate(e.created_at, { weekday: "short", day: "numeric", month: "short" })}</div>
                  <div className="entry-body">{e.body}</div>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Mistakes journal" subtitle="Every wrong answer, grouped by the misconception behind it. Get one right in a later review and it closes.">
          {mistakes.length > open.length && (
            <label className="toggle">
              <input type="checkbox" checked={showResolved} onChange={(e) => setShowResolved(e.target.checked)} /> Show resolved (
              {mistakes.length - open.length})
            </label>
          )}
          {byTag.size === 0 ? (
            <Empty>{mistakes.length ? "Nothing open. Well done." : "Wrong answers will collect here, so you can see patterns."}</Empty>
          ) : (
            [...byTag.entries()].map(([tag, ms]) => (
              <div key={tag} className="mistake-group">
                <h3>
                  {tag} <span className="muted small">× {ms.length}</span>
                </h3>
                <ul>
                  {ms.map((m) => (
                    <li key={m.id} className={m.resolved_at ? "resolved" : ""}>
                      <div>{m.prompt}</div>
                      <div className="small">
                        You said: <span className="wrong-text">{answerText(m)}</span> · Answer: <strong>{rightText(m)}</strong>
                        {m.resolved_at && <span className="badge ok">resolved</span>}
                      </div>
                      {m.explanation && <div className="muted small">{m.explanation}</div>}
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </Card>
        <Card title="Noticed by the Tutor" subtitle="Gaps, misconceptions and strengths spotted in Ask and Teach-back conversations">
          {notes.length === 0 ? (
            <Empty>Explain an idea in Teach-back mode beside any class, and what the Tutor notices will collect here.</Empty>
          ) : (
            <ul className="tutor-notes">
              {notes.map((n, i) => (
                <li key={i}>
                  <span className={`tag ${n.kind}`}>{n.kind}</span> {n.note}
                  <div className="muted small">
                    {n.class_title} · {n.mode === "teach_back" ? "Teach-back" : "Ask"}
                    {n.at ? ` · ${formatDate(n.at)}` : ""}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
