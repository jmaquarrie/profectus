import { Link } from "react-router";
import { LEVEL_LABEL } from "../courses";
import { Card, Empty, PageHeader } from "../components/Page";
import { useCurrentCourse } from "../useCurrentCourse";

const LEGEND = [
  ["mastered", "Mastered"],
  ["progress", "In progress"],
  ["locked", "Locked"],
  ["fading", "Fading, review due"],
];

export function SkillTree() {
  const { course } = useCurrentCourse();
  const ms = course?.milestone;
  return (
    <>
      <PageHeader eyebrow={course ? `Progress · ${course.title}` : "Progress"} title="Skill tree" />
      <ul className="legend">
        {LEGEND.map(([cls, label]) => (
          <li key={cls}>
            <span className={`dot ${cls}`} /> {label}
          </li>
        ))}
      </ul>
      <div className="grid-2">
        <Card
          title={ms ? `Now · ${LEVEL_LABEL[ms.level_from]} → ${LEVEL_LABEL[ms.level_to]}` : "Milestones"}
          subtitle={ms ? `${ms.topics.length} topics · ${ms.classes_total} classes` : undefined}
        >
          {ms ? (
            <ul className="tree">
              {ms.topics.map((t) => (
                <li key={t.id}>
                  <span className={`dot ${t.mastery_pct >= 0.85 ? "mastered" : t.mastery_pct > 0 ? "progress" : "locked"}`} />
                  {t.title}
                  {t.mastery_pct > 0 && <span className="muted small"> · {Math.round(t.mastery_pct * 100)}%</span>}
                </li>
              ))}
              <li className="gate">
                <span className={`dot ${ms.status === "passed" ? "mastered" : ms.mastery_pct >= 0.85 ? "progress" : "locked"}`} />{" "}
                <Link to={`/courses/${course!.id}/gate`}>Gate: exam + capstone</Link>
              </li>
            </ul>
          ) : (
            <Empty>Topics for each milestone, from novice to expert, will be mapped here.</Empty>
          )}
        </Card>
        <Card title="Real-world challenges">
          <Empty>Apply · Prove · Show · Use</Empty>
        </Card>
      </div>
    </>
  );
}
