import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api";
import { useCourses } from "../courses";
import { Card, PageHeader } from "../components/Page";
import { ErrorNote } from "../components/Working";

export function Kickoff() {
  const navigate = useNavigate();
  const { courses, refresh } = useCourses();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const unfinished = courses.filter((c) => c.stage !== "active");

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const course = await api.createCourse();
      await refresh();
      navigate(`/courses/${course.id}/setup`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't start a course");
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader eyebrow="New course" title="What would you like to learn?" />
      <ErrorNote error={error} />
      <Card title="Start a new course">
        <p>
          We'll talk about your goal, your time and how you like to learn. Then I'll research the best curriculum, check where you're
          starting from, and plan your first milestone in full.
        </p>
        <button className="button" onClick={start} disabled={busy}>
          {busy ? "Starting…" : "Start"}
        </button>
      </Card>
      {unfinished.length > 0 && (
        <Card title="Carry on setting up">
          <ul className="plain-list">
            {unfinished.map((c) => (
              <li key={c.id}>
                <Link to={`/courses/${c.id}/setup`}>{c.title}</Link> <span className="muted small">· {c.stage}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
