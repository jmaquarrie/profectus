import { Link } from "react-router";
import { useAuth } from "../auth";
import { formatDate, LEVEL_LABEL, useCourses } from "../courses";
import { Card, Empty, PageHeader } from "../components/Page";
import { useCurrentCourse } from "../useCurrentCourse";

function greeting(date: Date): string {
  const h = date.getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function isDue(iso: string | null): boolean {
  if (!iso) return false;
  const today = new Date();
  const local = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  return iso <= local;
}

export function Today() {
  const { user } = useAuth();
  const { courses } = useCourses();
  const { course, loading } = useCurrentCourse();
  const now = new Date();
  const dateLabel = now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
  const ms = course?.milestone ?? null;
  const unfinished = courses.filter((c) => c.stage !== "active");
  const today = course?.today ?? null;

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
            <Link className="small" to={`/courses/${course!.id}/gate`}>
              {ms.status === "passed" ? "Milestone passed: see results" : ms.mastery_pct >= 0.85 ? "Gate unlocked: take the exam" : "About the gate"}
            </Link>
          </div>
        </section>
      ) : (
        <Card title="Milestone progress" className="wide">
          <Empty>Your milestone, mastery and forecast gate date will appear here once a course is planned.</Empty>
        </Card>
      )}
      {today && (
        <section className="card wide today-class">
          {today.next_class ? (
            <>
              <div>
                <div className="eyebrow upper">
                  {isDue(today.next_class.scheduled_for) ? "Today's class" : `Next class · ${formatDate(today.next_class.scheduled_for, { weekday: "long", day: "numeric", month: "short" })}`}
                </div>
                <h2 className="big">{today.next_class.title}</h2>
                <div className="muted">
                  Topic {today.next_class.topic_order}: {today.next_class.topic} · class {today.next_class.order}
                  {today.next_class.prepared ? " · ready" : " · not prepared yet"}
                </div>
              </div>
              <Link className="button" to={`/courses/${course!.id}/classes/${today.next_class.id}`}>
                {today.next_class.prepared ? "Start class" : "Open class"}
              </Link>
            </>
          ) : (
            <div>
              <div className="eyebrow upper">Classes</div>
              <h2 className="big">Every class in this milestone is done</h2>
            </div>
          )}
        </section>
      )}
      <div className="grid-2">
        <Card title="Coming up">
          {today?.upcoming.length ? (
            <ul className="plan-list">
              {today.upcoming.slice(today.next_class ? 1 : 0).map((c) => (
                <li key={c.id}>
                  <span>
                    <Link to={`/courses/${course!.id}/classes/${c.id}`}>
                      <strong>{c.title}</strong>
                    </Link>
                    <span className="muted small"> · {c.topic}</span>
                  </span>
                  <span className="muted small">
                    {c.prepared ? "ready · " : ""}
                    {formatDate(c.scheduled_for, { weekday: "short", day: "numeric", month: "short" })}
                  </span>
                </li>
              ))}
              {today.homework.map((h) => (
                <li key={h.id}>
                  <span>
                    <span className="badge">homework</span> <Link to="/library">{h.title}</Link>
                  </span>
                  <span className="muted small">due {formatDate(h.due_on, { weekday: "short", day: "numeric", month: "short" })}</span>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Reviews, today's class and homework will be listed here.</Empty>
          )}
        </Card>
        <Card title="This week">
          {today ? (
            <ul className="plan-list">
              <li>
                <span>
                  Sessions ({today.week.sessions_target} × {today.week.minutes_per_session} min)
                </span>
                <span className={today.week.sessions_done >= today.week.sessions_target ? "ok-text" : "muted"}>
                  {today.week.sessions_done} / {today.week.sessions_target}
                </span>
              </li>
              <li>
                <span>Reviews due</span>
                {today.reviews_due ? (
                  <Link className="button small" to={`/courses/${course!.id}/reviews`}>
                    Review {today.reviews_due}
                  </Link>
                ) : (
                  <span className="muted">none due</span>
                )}
              </li>
              <li>
                <span>Classes completed</span>
                <span className="muted">
                  {today.completed_classes} / {ms?.classes_total ?? 0}
                </span>
              </li>
            </ul>
          ) : (
            <Empty>Sessions, audio and materials against your weekly capacity.</Empty>
          )}
        </Card>
      </div>
      <div className="grid-3">
        <Card title="Prepared ahead" subtitle="Written by the Author, checked by code, set by the Examiner">
          {today?.upcoming.length ? (
            <p>
              {today.upcoming.filter((c) => c.prepared).length} of your next {today.upcoming.length} classes are ready. The rest are
              prepared overnight, or when you open them.
            </p>
          ) : (
            <Empty>Classes are prepared a few days ahead.</Empty>
          )}
        </Card>
        <Card title="For your own time">
          <p>
            Your curriculum sources and everything cited in your classes are in the <Link to="/library">Library</Link>.
          </p>
        </Card>
        <Card title="Journal">
          <p>
            Reflect on the week and look over your mistakes, grouped by misconception. <Link to="/journal">Open the journal</Link>
          </p>
        </Card>
      </div>
    </>
  );
}
