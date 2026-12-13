import { useCallback, useEffect, useState } from "react";
import { Navigate, useParams } from "react-router";
import { api, ApiError, type Criterion, type GateView, type WrittenMark } from "../api";
import { formatDate } from "../courses";
import { Card, Empty, PageHeader } from "../components/Page";
import { RichText } from "../components/practice";
import { ErrorNote, Working } from "../components/Working";
import { useCurrentCourse } from "../useCurrentCourse";

const pct = (x: number) => `${Math.round(x * 100)}%`;

/** "Gate" without a course in the URL: the current course's gate. */
export function CurrentGate() {
  const { course, loading } = useCurrentCourse();
  if (loading) return <div className="loading">Loading…</div>;
  if (course?.milestone) return <Navigate to={`/courses/${course.id}/gate`} replace />;
  return (
    <>
      <PageHeader eyebrow="Milestone gate" title="Exam and capstone" />
      <Card title="No milestone yet">
        <Empty>Accept a course plan first: each milestone ends with a gate exam and a capstone.</Empty>
      </Card>
    </>
  );
}

function Rubric({ criteria }: { criteria: Criterion[] }) {
  return (
    <table className="rubric">
      <thead>
        <tr>
          <th>Criterion</th>
          <th>Full marks looks like</th>
          <th>Points</th>
        </tr>
      </thead>
      <tbody>
        {criteria.map((c) => (
          <tr key={c.name}>
            <td>{c.name}</td>
            <td>{c.descriptor}</td>
            <td>{c.points}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Feedback({ marked }: { marked: WrittenMark }) {
  return (
    <div className="feedback">
      <table className="rubric">
        <tbody>
          {marked.criteria.map((c) => (
            <tr key={c.criterion}>
              <td>{c.criterion}</td>
              <td>{c.comment}</td>
              <td>
                {c.points} / {c.max}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <RichText text={marked.summary} />
    </div>
  );
}

export function Gate() {
  const { courseId = "" } = useParams();
  const [gate, setGate] = useState<GateView | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [written, setWritten] = useState<Record<string, string>>({});
  const [capstone, setCapstone] = useState("");

  useEffect(() => {
    api.gate(courseId).then(setGate, (e: Error) => setError(e.message));
  }, [courseId]);

  const act = useCallback(async (label: string, fn: () => Promise<GateView>) => {
    setBusy(label);
    setError(null);
    try {
      setGate(await fn());
      return true;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      return false;
    } finally {
      setBusy(null);
    }
  }, []);

  if (!gate) return error ? <ErrorNote error={error} /> : <div className="loading">Loading…</div>;
  const exam = gate.exam;
  const result = exam?.result ?? null;
  const ready = exam?.status === "ready";
  const answered = exam ? exam.items.filter((it) => answers[it.id] !== undefined && answers[it.id] !== "").length : 0;

  return (
    <>
      <PageHeader eyebrow={`Milestone ${gate.milestone_order} · gate`} title="Exam and capstone" />
      {gate.milestone_status === "passed" && (
        <div className="banner success">Milestone {gate.milestone_order} passed. Well done.</div>
      )}

      <div className="grid-2">
        <Card title="Mastery" subtitle={`The gate opens at ${pct(gate.threshold)} mastery across this milestone's objectives`}>
          <div className="meter" aria-label={`Mastery ${pct(gate.mastery_pct)}`}>
            <span style={{ width: pct(Math.min(gate.mastery_pct, 1)) }} />
            <i style={{ left: pct(gate.threshold) }} />
          </div>
          <p className="muted small">
            {pct(gate.mastery_pct)} now
            {gate.unlocked ? " · unlocked" : ` · ${pct(gate.threshold - gate.mastery_pct)} to go`}
          </p>
        </Card>
        <Card title="To pass" subtitle="Both parts, each at or above the threshold">
          <ul className="checklist">
            <li className={result?.passed ? "done" : ""}>
              Gate exam {result ? `· ${pct(result.score)}` : ""}
            </li>
            <li className={gate.capstone?.passed ? "done" : ""}>
              Capstone {gate.capstone ? `· ${pct(gate.capstone.score)}` : ""}
            </li>
          </ul>
        </Card>
      </div>

      <ErrorNote error={error} />
      {busy && <Working message={busy} hint="The Examiner is working through Hermes; this can take a few minutes" />}

      <Card title="Gate exam" subtitle="Set by the Examiner from the objectives only. Questions are marked by code; written answers against a fixed rubric.">
        {!exam && !gate.unlocked && <Empty>Keep studying: the exam unlocks when mastery reaches {pct(gate.threshold)}.</Empty>}
        {!busy && gate.unlocked && (!exam || (result && !result.passed)) && (
          <button className="button" onClick={() => void act("Setting your exam…", () => api.setExam(courseId))}>
            {result ? "Set a new exam to retake" : "Set my exam"}
          </button>
        )}

        {exam && ready && (
          <form
            className="exam"
            onSubmit={(e) => {
              e.preventDefault();
              if (answered < exam.items.length && !window.confirm("Some questions are unanswered. Submit anyway?")) return;
              void act("Marking your exam…", () => api.sitExam(courseId, answers, written));
            }}
          >
            <ol className="questions">
              {exam.items.map((it) => (
                <li key={it.id} className="question">
                  <RichText text={it.prompt} />
                  {it.kind === "mcq" ? (
                    <div className="options">
                      {it.options?.map((o, i) => (
                        <label key={i} className={`option ${answers[it.id] === i ? "chosen" : ""}`}>
                          <input type="radio" name={it.id} checked={answers[it.id] === i} onChange={() => setAnswers((a) => ({ ...a, [it.id]: i }))} />
                          {o}
                        </label>
                      ))}
                    </div>
                  ) : (
                    <label className="numeric">
                      <input
                        inputMode="decimal"
                        value={(answers[it.id] as string | undefined) ?? ""}
                        onChange={(e) => setAnswers((a) => ({ ...a, [it.id]: e.target.value }))}
                      />
                      {it.unit && <span>{it.unit}</span>}
                    </label>
                  )}
                </li>
              ))}
            </ol>
            {exam.written.map((w, i) => (
              <div key={w.id} className="written">
                <h3>Written question {i + 1}</h3>
                <RichText text={w.prompt} />
                <Rubric criteria={w.criteria} />
                <textarea rows={8} value={written[w.id] ?? ""} onChange={(e) => setWritten((x) => ({ ...x, [w.id]: e.target.value }))} />
              </div>
            ))}
            <div className="complete-bar">
              <span>
                {answered} of {exam.items.length} questions answered
              </span>
              <button className="button" disabled={!!busy}>
                Submit exam
              </button>
            </div>
          </form>
        )}

        {exam && result && (
          <div className="exam-result">
            <p className={`score ${result.passed ? "pass" : "fail"}`}>
              {pct(result.score)} · {result.passed ? "passed" : `not yet: ${pct(gate.threshold)} needed`}
            </p>
            <p className="muted small">
              {result.right} of {result.total} questions right · sat {formatDate(result.sat_at)}
            </p>
            <details>
              <summary>Review your answers</summary>
              <ol className="questions">
                {exam.items.map((it) => {
                  const r = result.items.find((x) => x.id === it.id);
                  return (
                    <li key={it.id} className={`question ${r?.correct ? "right" : "wrong"}`}>
                      <RichText text={it.prompt} />
                      <p className="small">
                        {r?.correct ? "Right." : "Not quite."} Answer:{" "}
                        <strong>{it.kind === "mcq" && r?.correct_index !== undefined ? it.options?.[r.correct_index] : r?.display}</strong>
                      </p>
                      {r?.explanation && <p className="muted small">{r.explanation}</p>}
                    </li>
                  );
                })}
              </ol>
            </details>
            {result.written.map((w, i) => (
              <div key={w.id} className="written">
                <h3>
                  Written question {i + 1} · {w.points} / {w.max}
                </h3>
                <Feedback marked={w} />
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card title="Capstone" subtitle="A realistic whole task, marked against a rubric fixed when the exam is set">
        {gate.capstone_brief ? <RichText text={gate.capstone_brief} /> : <Empty>The capstone brief comes with the milestone plan.</Empty>}
        {gate.capstone_rubric ? (
          <>
            <Rubric criteria={gate.capstone_rubric} />
            {gate.capstone && (
              <div className="exam-result">
                <p className={`score ${gate.capstone.passed ? "pass" : "fail"}`}>
                  {pct(gate.capstone.score)} · {gate.capstone.passed ? "passed" : "not yet: you can resubmit"}
                </p>
                <Feedback marked={gate.capstone} />
              </div>
            )}
            {!gate.capstone?.passed && gate.milestone_status !== "passed" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void act("Marking your capstone…", () => api.submitCapstone(courseId, capstone)).then((ok) => ok && setCapstone(""));
                }}
              >
                <textarea
                  rows={12}
                  placeholder="Paste or write your capstone here, including your working and any links."
                  value={capstone}
                  onChange={(e) => setCapstone(e.target.value)}
                />
                <button className="button" disabled={!!busy || !capstone.trim()}>
                  {gate.capstone ? "Resubmit capstone" : "Submit capstone"}
                </button>
              </form>
            )}
          </>
        ) : (
          <Empty>The rubric is fixed when your exam is set, so you can submit once the gate unlocks.</Empty>
        )}
      </Card>
    </>
  );
}
