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
                  <span className={`dot ${t.status === "mastered" ? "mastered" : t.status === "active" ? "progress" : "locked"}`} />
                  {t.title}
                </li>
              ))}
              <li className="gate">
                <span className="dot locked" /> Gate: exam + capstone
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
