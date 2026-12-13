import { useEffect, useState } from "react";
import { api, type LibraryView } from "../api";
import { Card, Empty, PageHeader } from "../components/Page";
import { ErrorNote } from "../components/Working";
import { formatDate } from "../courses";
import { useCurrentCourse } from "../useCurrentCourse";

const STATUS_LABEL: Record<string, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  submitted: "Done",
  marked: "Marked",
};

export function Library() {
  const { course } = useCurrentCourse();
  const [lib, setLib] = useState<LibraryView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (course) api.library(course.id).then(setLib, (e) => setError(e.message));
  }, [course]);

  async function setStatus(id: string, status: string) {
    if (!course || !lib) return;
    try {
      await api.setHomework(course.id, id, status);
      setLib({ ...lib, homework: lib.homework.map((h) => (h.id === id ? { ...h, status } : h)) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't update");
    }
  }

  return (
    <>
      <PageHeader eyebrow={course ? `Library · ${course.title}` : "Library"} title="Everything for your course" />
      <ErrorNote error={error} />
      {!course ? (
        <Card title="No course yet">
          <Empty>Materials appear here once a course is planned.</Empty>
        </Card>
      ) : (
        <>
          <Card title="Homework" className="wide">
            {lib?.homework.length ? (
              <ul className="plan-list">
                {lib.homework.map((h) => (
                  <li key={h.id}>
                    <span>
                      <strong>{h.title}</strong>
                      <span className="muted small"> · due {formatDate(h.due_on, { weekday: "short", day: "numeric", month: "short" })}</span>
                    </span>
                    <select aria-label={`Status of ${h.title}`} value={h.status} onChange={(e) => void setStatus(h.id, e.target.value)}>
                      {["not_started", "in_progress", "submitted"].map((s) => (
                        <option key={s} value={s}>
                          {STATUS_LABEL[s]}
                        </option>
                      ))}
                    </select>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>Homework from your classes, with due dates, will be listed here.</Empty>
            )}
          </Card>
          <div className="grid-2">
            <Card title="Your curriculum" subtitle="The sources your course was built from, and why each was chosen">
              {lib?.curriculum.length ? (
                <ul className="source-list">
                  {lib.curriculum.map((s) => (
                    <li key={s.id}>
                      {s.url ? (
                        <a href={s.url} target="_blank" rel="noreferrer">
                          {s.title}
                        </a>
                      ) : (
                        <strong>{s.title}</strong>
                      )}{" "}
                      <span className="badge">{s.kind}</span>
                      {s.why_chosen && <div className="muted small">{s.why_chosen}</div>}
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>No sources yet.</Empty>
              )}
            </Card>
            <Card title="Cited in your classes" subtitle="Pages the Author read and cited, newest first">
              {lib?.cited.length ? (
                <ul className="source-list">
                  {lib.cited.map((s) => (
                    <li key={s.url}>
                      <a href={s.url} target="_blank" rel="noreferrer">
                        {s.title}
                      </a>
                      <div className="muted small">{s.classes.join(" · ")}</div>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>Sources appear here as your classes are prepared.</Empty>
              )}
            </Card>
          </div>
        </>
      )}
    </>
  );
}
