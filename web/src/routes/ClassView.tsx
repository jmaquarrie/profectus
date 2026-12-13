import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { api, type AnswerResult, type ClassDetail, type QuestionItem } from "../api";
import { formatDate, useCourses } from "../courses";
import { Card, Empty, PageHeader } from "../components/Page";
import { Question, RichText, score } from "../components/practice";
import { ErrorNote, Working } from "../components/Working";
import { useCurrentCourse } from "../useCurrentCourse";

const ACTIVITY_LABEL: Record<string, string> = {
  quiz_mcq: "Practice",
  numeric_problem: "Practice problems",
  spot_the_error: "Spot the error",
  flashcards: "Flashcards",
};

/** "Lessons" in the sidebar: open the next class of the current course. */
export function NextClass() {
  const { course, loading } = useCurrentCourse();
  if (loading) return <div className="loading">Loading…</div>;
  const next = course?.today?.next_class;
  if (course && next) return <Navigate to={`/courses/${course.id}/classes/${next.id}`} replace />;
  return (
    <>
      <PageHeader eyebrow="Lessons" title="Your next class" />
      <Card title="Nothing to study yet">
        <Empty>
          {course ? "Every class in this milestone is done." : "Start a course and accept its plan to see your classes here."}
        </Empty>
      </Card>
    </>
  );
}

function Questions({
  courseId,
  classId,
  items,
  source,
  onAnswered,
}: {
  courseId: string;
  classId: string;
  items: QuestionItem[];
  source: "warm_up" | "activity" | "check";
  onAnswered?: (r: AnswerResult) => void;
}) {
  return (
    <div className="questions">
      {items.map((it, i) => (
        <Question key={it.id} courseId={courseId} item={it} source={source} classId={classId} number={i + 1} onAnswered={onAnswered} />
      ))}
    </div>
  );
}

function WorkedExample({ we }: { we: NonNullable<ClassDetail["content"]>["worked_example"] & object }) {
  const [shown, setShown] = useState(1);
  return (
    <Card title={`Worked example: ${we.title}`}>
      <RichText text={we.scenario} />
      <ol className="steps-list">
        {we.steps.slice(0, shown).map((s, i) => (
          <li key={i}>
            <RichText text={s.text} />
            {s.display && (
              <div className="calc">
                <span className="muted">{s.working ?? s.calc}</span> = <strong>{s.display}</strong>
              </div>
            )}
          </li>
        ))}
      </ol>
      {shown < we.steps.length ? (
        <button type="button" className="button secondary" onClick={() => setShown(shown + 1)}>
          Next step
        </button>
      ) : (
        <p className="takeaway">
          <strong>Takeaway:</strong> {we.takeaway}
        </p>
      )}
    </Card>
  );
}

export function ClassView() {
  const { courseId = "", classId = "" } = useParams();
  const navigate = useNavigate();
  const { refresh } = useCourses();
  const [cls, setCls] = useState<ClassDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [checkResults, setCheckResults] = useState<Record<string, AnswerResult>>({});

  const load = useCallback(() => {
    setError(null);
    api.classDetail(courseId, classId).then(setCls, (e) => setError(e.message));
  }, [courseId, classId]);
  useEffect(load, [load]);

  async function act(label: string, fn: () => Promise<ClassDetail>): Promise<boolean> {
    setBusy(label);
    setError(null);
    try {
      setCls(await fn());
      void refresh();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      return false;
    } finally {
      setBusy(null);
    }
  }

  if (!cls) return error ? <ErrorNote error={error} /> : <div className="loading">Loading…</div>;
  const c = cls.content;
  const eyebrow = `Topic ${cls.topic_order} · ${cls.topic} · Class ${cls.order} of ${cls.class_count}`;
  const check = c ? score(c.check, checkResults) : { done: 0, right: 0 };

  return (
    <>
      <PageHeader
        eyebrow={eyebrow}
        title={cls.title}
        action={<span className="muted small">{cls.status === "completed" ? "Completed" : formatDate(cls.scheduled_for, { weekday: "long", day: "numeric", month: "long" })}</span>}
      />
      <ErrorNote error={error} />
      {!c ? (
        <Card title="Not prepared yet">
          <p>
            Classes are normally prepared overnight, a few days ahead. This one isn't ready yet, so Profectus can prepare it now: the
            Author researches and writes the material, then the Examiner sets the check from the objectives.
          </p>
          {busy ? (
            <Working message={busy} hint="Researching sources and writing; this usually takes a few minutes" />
          ) : (
            <button className="button" onClick={() => void act("Preparing your class…", () => api.prepareClass(courseId, classId))}>
              Prepare this class now
            </button>
          )}
        </Card>
      ) : (
        <div className="grid-class">
          <div className="lesson">
            <p className="lead">{c.summary}</p>

            {c.warm_up.length > 0 && (
              <Card title="Warm-up" subtitle="A few questions from earlier classes, to bring them back to mind">
                <Questions courseId={courseId} classId={classId} items={c.warm_up} source="warm_up" />
              </Card>
            )}

            {c.sections.map((s, i) => (
              <Card key={i} title={s.heading}>
                <RichText text={s.body} />
                <p className="cite">
                  Sources:{" "}
                  {s.sources.map((n, j) => (
                    <span key={n}>
                      {j > 0 && ", "}
                      <a href={`#source-${n}`}>[{n}]</a>
                    </span>
                  ))}
                </p>
              </Card>
            ))}

            {c.worked_example && <WorkedExample we={c.worked_example} />}

            <Card title={`${ACTIVITY_LABEL[c.activity.asset_type_key] ?? "Practice"}: ${c.activity.title}`} subtitle={c.activity.instructions}>
              <Questions courseId={courseId} classId={classId} items={c.activity.items} source="activity" />
            </Card>

            <Card title="Check your understanding" subtitle="Set by the Examiner from this topic's objectives. These count towards your mastery.">
              <Questions
                courseId={courseId}
                classId={classId}
                items={c.check}
                source="check"
                onAnswered={(r) => setCheckResults((prev) => ({ ...prev, [r.item_id]: r }))}
              />
              <p className="muted small">
                {check.done} of {c.check.length} answered{check.done ? ` · ${check.right} right` : ""}
              </p>
            </Card>

            {c.homework && (
              <Card title={`Homework: ${c.homework.title}`} subtitle={`Due ${c.homework.due_in_days} day${c.homework.due_in_days === 1 ? "" : "s"} after this class`}>
                <RichText text={c.homework.instructions} />
              </Card>
            )}

            <div className="complete-bar">
              {cls.status === "completed" ? (
                <>
                  <span>Class complete.</span>
                  <Link className="button" to={`/courses/${courseId}`}>
                    Back to Today
                  </Link>
                </>
              ) : (
                <>
                  <span>
                    {check.done < c.check.length ? "Answer the check, then mark the class complete." : "All done? Mark the class complete."}
                  </span>
                  <button
                    className="button"
                    disabled={!!busy}
                    onClick={() =>
                      void act("Saving…", () => api.completeClass(courseId, classId)).then((ok) => ok && navigate(`/courses/${courseId}`))
                    }
                  >
                    Mark class complete
                  </button>
                </>
              )}
            </div>
          </div>

          <aside className="lesson-side">
            <Card title="Sources" subtitle="What this class draws on">
              <ol className="sources">
                {c.sources.map((s, i) => (
                  <li key={i} id={`source-${i + 1}`}>
                    <a href={s.url} target="_blank" rel="noreferrer">
                      {s.title}
                    </a>
                  </li>
                ))}
              </ol>
            </Card>
            <Card title="Tutor">
              <Empty>Ask questions or switch to teach-back mode: coming in the next phase.</Empty>
            </Card>
          </aside>
        </div>
      )}
    </>
  );
}
