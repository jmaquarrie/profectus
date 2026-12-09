import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, type CourseDetail } from "../api";
import { useCourses } from "../courses";
import { Card, PageHeader } from "../components/Page";
import {
  CapturePanel,
  DiagnosticForm,
  DiagnosticResults,
  KickoffChat,
  PlanReview,
  TopicMapCard,
} from "../components/setup";
import { ErrorNote, Working } from "../components/Working";

const STEPS = [
  ["goal", "Goal"],
  ["time", "Your time"],
  ["motivation", "Motivation"],
  ["curriculum", "Curriculum"],
  ["diagnostic", "Diagnostic"],
  ["plan", "Plan"],
] as const;

function currentStep(c: CourseDetail): string {
  switch (c.stage) {
    case "kickoff":
      return c.kickoff?.step === "done" ? "curriculum" : (c.kickoff?.step ?? "goal");
    case "discovery":
      return "curriculum";
    case "diagnostic":
      return "diagnostic";
    default:
      return "plan";
  }
}

export function CourseSetup() {
  const { courseId = "" } = useParams();
  const navigate = useNavigate();
  const { refresh } = useCourses();
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [busy, setBusy] = useState<{ message: string; hint?: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.course(courseId).then(setCourse, (e) => setError(e.message));
  }, [courseId]);

  /** Run one step against the API; returns true on success. */
  const run = useCallback(
    async (fn: () => Promise<CourseDetail>, message: string, hint?: string): Promise<boolean> => {
      setBusy({ message, hint });
      setError(null);
      try {
        const next = await fn();
        setCourse(next);
        void refresh();
        return true;
      } catch (e) {
        setError(e instanceof Error ? e.message : "Something went wrong");
        return false;
      } finally {
        setBusy(null);
      }
    },
    [refresh],
  );

  if (!course) {
    return error ? <ErrorNote error={error} /> : <div className="loading">Loading…</div>;
  }

  const step = currentStep(course);
  const stepIndex = STEPS.findIndex(([k]) => k === step);
  const id = course.id;
  const discover = () =>
    run(
      async () => {
        if (course.stage === "kickoff") await api.completeKickoff(id);
        return api.discover(id);
      },
      "Researching syllabi, courses and textbooks…",
      "This can take a few minutes",
    );

  return (
    <>
      <PageHeader eyebrow="New course" title={course.title === "New course" ? "What would you like to learn?" : course.title} />
      <ol className="steps">
        {STEPS.map(([k, label], i) => (
          <li key={k} className={i === stepIndex ? "current" : i < stepIndex ? "done" : ""}>
            <span>{i < stepIndex ? "✓" : i + 1}</span> {label}
          </li>
        ))}
      </ol>
      <ErrorNote error={error} />

      {course.stage === "kickoff" && course.kickoff && (
        <div className="grid-kickoff">
          <div>
            <KickoffChat
              course={course}
              busy={!!busy}
              onSend={(text) => run(() => api.sendKickoff(id, text), "Thinking…")}
            />
            {course.kickoff.missing.length === 0 && !busy && (
              <div className="callout">
                <span>Everything's captured. Happy with the summary?</span>
                <button className="button" onClick={discover}>
                  Find my curriculum
                </button>
              </div>
            )}
            {busy && busy.hint && <Working {...busy} />}
          </div>
          <CapturePanel capture={course.kickoff.capture} />
        </div>
      )}

      {course.stage === "discovery" && (
        <Card title="Find your curriculum">
          <p>I'll compare professional syllabi, course outlines and leading textbooks for your goal, then merge them into one map.</p>
          {busy ? <Working {...busy} /> : <button className="button" onClick={discover}>Find my curriculum</button>}
        </Card>
      )}

      {course.stage === "diagnostic" && (
        <div className="grid-class">
          <div>
            {course.diagnostic?.status === "in_progress" ? (
              <DiagnosticForm
                course={course}
                busy={!!busy}
                onSubmit={(answers) => void run(() => api.answerDiagnostic(id, answers), "Scoring your answers…")}
              />
            ) : (
              <Card title="A quick diagnostic" subtitle="About 10 minutes">
                <p>A short test on the main topics so your plan starts at the right level. It isn't marked against you.</p>
                {busy ? (
                  <Working {...busy} />
                ) : (
                  <button
                    className="button"
                    onClick={() => void run(() => api.startDiagnostic(id), "Writing your diagnostic…", "Usually under a minute")}
                  >
                    Start the diagnostic
                  </button>
                )}
              </Card>
            )}
            {busy && course.diagnostic?.status === "in_progress" && <Working {...busy} />}
          </div>
          <TopicMapCard course={course} />
        </div>
      )}

      {course.stage === "plan" && (
        <div className="grid-class">
          <Card title="Build your milestone plan">
            <p>
              The Architect now plans the whole first milestone: every topic, its objectives and its classes, matched to your time
              and starting levels.
            </p>
            {busy ? (
              <Working {...busy} />
            ) : (
              <button
                className="button"
                onClick={() => void run(() => api.makePlan(id), "Planning your milestone…", "This can take a few minutes")}
              >
                Build my plan
              </button>
            )}
          </Card>
          <DiagnosticResults course={course} />
        </div>
      )}

      {course.stage === "review" && course.plan && (
        <>
          {busy && <Working {...busy} />}
          <PlanReview
            plan={course.plan}
            busy={!!busy}
            onRegenerate={(fb) => void run(() => api.makePlan(id, fb), "Redoing the plan with your changes…", "This can take a few minutes")}
            onAccept={async () => {
              if (await run(() => api.acceptPlan(id, course.plan!.draft_id), "Setting up your course…")) navigate("/");
            }}
          />
        </>
      )}

      {course.stage === "active" && (
        <Card title="You're all set">
          <p>
            Your plan is live. <Link to="/">Go to Today</Link>
          </p>
        </Card>
      )}
    </>
  );
}
