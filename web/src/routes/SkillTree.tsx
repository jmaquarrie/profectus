import { Card, Empty, PageHeader } from "../components/Page";

const LEGEND = [
  ["mastered", "Mastered"],
  ["progress", "In progress"],
  ["locked", "Locked"],
  ["fading", "Fading, review due"],
];

export function SkillTree() {
  return (
    <>
      <PageHeader eyebrow="Progress" title="Skill tree" />
      <ul className="legend">
        {LEGEND.map(([cls, label]) => (
          <li key={cls}>
            <span className={`dot ${cls}`} /> {label}
          </li>
        ))}
      </ul>
      <div className="grid-2">
        <Card title="Milestones">
          <Empty>Topics for each milestone, from novice to expert, will be mapped here.</Empty>
        </Card>
        <Card title="Real-world challenges">
          <Empty>Apply · Prove · Show · Use</Empty>
        </Card>
      </div>
    </>
  );
}
