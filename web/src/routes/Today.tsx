import { Link } from "react-router";
import type { MilestoneView } from "../api";
import { useAuth } from "../auth";
import { formatDate, LEVEL_LABEL, useCourses } from "../courses";
import { Card, Empty, PageHeader } from "../components/Page";
import { useCurrentCourse } from "../useCurrentCourse";

function greeting(date: Date): string {
  const h = date.getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function upcoming(ms: MilestoneView, count: number) {
  return ms.topics
    .flatMap((t) => t.classes.map((c) => ({ ...c, topic: t.title })))
    .filter((c) => c.status !== "completed" && c.status !== "skipped")
    .sort((a, b) => (a.scheduled_for ?? "").localeCompare(b.scheduled_for ?? ""))
    .slice(0, count);
}

export function Today() {
  const { user } = useAuth();
  const { courses } = useCourses();
  const { course, loading } = useCurrentCourse();
  const now = new Date();
  const dateLabel = now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
  const ms = course?.milestone ?? null;
  const unfinished = courses.filter((c) => c.stage !== "active");
  const next = ms ? upcoming(ms, 4) : [];
  const days = (course?.settings.availability as { days_per_week?: number; minutes_per_session?: number } | undefined) ?? {};

  return (
    <>
      <PageHeader
        eyebrow={course ? `${dateLabel} · ${course.title}` : dateLabel}
        title={`${greeting(now)}${user ? `, ${user.name.split(" ")[0]}` : ""}`}
        action={
          ms ? undefined : (
            <Link className="button" to="/kickoff">
              Start a new course
            </Link>
          )
        }
      />
      {unfinished.length > 0 && !loading && (
        <div className="callout">
          <span>
            You're part-way through setting up <strong>{unfinished[0].title}</strong>.
          </span>
          <Link className="button secondary" to={`/courses/${unfinished[0].id}/setup`}>
            Carry on
          </Link>
        </div>
      )}
      {ms ? (
        <section className="card wide milestone">
          <div>
            <div className="eyebrow upper">Milestone {ms.order}</div>
            <h2 className="big">
              {LEVEL_LABEL[ms.level_from]} → {LEVEL_LABEL[ms.level_to]}
            </h2>
            <div className="progress">
              <span style={{ width: `${Math.round(ms.mastery_pct * 100)}%` }} />
            </div>
            <div className="progress-labels">
              <span>{Math.round(ms.mastery_pct * 100)}% mastery</span>
              <span>Gate exam unlocks at 85%</span>
            </div>
          </div>
          <div className="milestone-side">
            <div className="muted small">Forecast at current pace</div>
            <div className="big">Gate by {formatDate(ms.forecast_date, { day: "numeric", month: "short" })}</div>
            {ms.capstone_brief && <div className="muted small clamp">Capstone: {ms.capstone_brief}</div>}
          </div>
        </section>
      ) : (
        <Card title="Milestone progress" className="wide">
          <Empty>Your milestone, mastery and forecast gate date will appear here once a course is planned.</Empty>
        </Card>
      )}
      <div className="grid-2">
        <Card title="Coming up">
          {next.length ? (
            <ul className="plan-list">
              {next.map((c) => (
                <li key={c.id}>
                  <span>
                    <strong>{c.title}</strong>
                    <span className="muted small"> · {c.topic}</span>
                  </span>
                  <span className="muted small">{formatDate(c.scheduled_for, { weekday: "short", day: "numeric", month: "short" })}</span>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Reviews, today's class and homework will be listed here.</Empty>
          )}
          {ms && <p className="muted small">Class content is prepared a few days ahead (coming in the next phase).</p>}
        </Card>
        <Card title="This week's target">
          {ms && days.days_per_week ? (
            <ul className="plan-list">
              <li>
                <span>Sessions ({days.days_per_week} × {days.minutes_per_session} min)</span>
                <span className="muted">0 / {days.days_per_week}</span>
              </li>
            </ul>
          ) : (
            <Empty>Sessions, audio and materials against your weekly capacity.</Empty>
          )}
        </Card>
      </div>
      <div className="grid-3">
        <Card title="Prepared overnight" subtitle="By your agents · checked by the Auditor">
          <Empty>Changes made overnight, each with its reason.</Empty>
        </Card>
        <Card title="For your own time">
          <Empty>Recommended materials that fit your spare time.</Empty>
        </Card>
        <Card title="Journal">
          <Empty>
            Prompts will appear here. <Link to="/journal">Open the journal</Link>
          </Empty>
        </Card>
      </div>
    </>
  );
}
