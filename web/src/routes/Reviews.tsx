import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { api, type AnswerResult, type QuestionItem } from "../api";
import { Card, Empty, PageHeader } from "../components/Page";
import { Question } from "../components/practice";
import { ErrorNote } from "../components/Working";

/** Spaced-repetition reviews: one question at a time, topics mixed. */
export function Reviews() {
  const { courseId = "" } = useParams();
  const [items, setItems] = useState<QuestionItem[] | null>(null);
  const [index, setIndex] = useState(0);
  const [results, setResults] = useState<AnswerResult[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.reviews(courseId).then((r) => setItems(r.items.filter((i) => !i.result)), (e) => setError(e.message));
  }, [courseId]);

  if (!items) return error ? <ErrorNote error={error} /> : <div className="loading">Loading…</div>;
  const current = items[index];
  const answered = results.length > index;
  const right = results.filter((r) => r.correct).length;

  return (
    <>
      <PageHeader
        eyebrow="Reviews"
        title="Today's reviews"
        action={<span className="muted small">{items.length ? `${Math.min(index + 1, items.length)} of ${items.length}` : ""}</span>}
      />
      {!items.length ? (
        <Card title="All caught up">
          <Empty>
            Nothing is due for review. Questions come back just before you'd forget them.{" "}
            <Link to={`/courses/${courseId}`}>Back to Today</Link>
          </Empty>
        </Card>
      ) : current ? (
        <Card title="Review" subtitle="Answer from memory; it's fine not to know">
          <Question
            key={current.id}
            courseId={courseId}
            item={current}
            source="review"
            onAnswered={(r) => setResults((prev) => [...prev, r])}
          />
          {answered && (
            <div className="row">
              <button className="button" onClick={() => setIndex(index + 1)}>
                {index + 1 < items.length ? "Next question" : "Finish"}
              </button>
            </div>
          )}
        </Card>
      ) : (
        <Card title="Reviews done">
          <p>
            {right} of {items.length} right. Each question has been rescheduled: the ones you knew come back later, the others sooner.
          </p>
          <Link className="button" to={`/courses/${courseId}`}>
            Back to Today
          </Link>
        </Card>
      )}
    </>
  );
}
