import { useParams } from "react-router";
import { Card, Empty, PageHeader } from "../components/Page";

export function ClassView() {
  const { classId } = useParams();
  return (
    <>
      <PageHeader eyebrow="Lessons" title={classId ? `Class ${classId}` : "Your next class"} />
      <div className="grid-class">
        <Card title="Class material">
          <Empty>Warm-up, new material, worked example, practice, check and homework will appear here.</Empty>
        </Card>
        <Card title="Tutor">
          <Empty>Ask questions or switch to teach-back mode (Phase 3).</Empty>
        </Card>
      </div>
    </>
  );
}
