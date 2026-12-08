import { Link } from "react-router";
import { useAuth } from "../auth";
import { Card, Empty, PageHeader } from "../components/Page";

function greeting(date: Date): string {
  const h = date.getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export function Today() {
  const { user } = useAuth();
  const now = new Date();
  const dateLabel = now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
  return (
    <>
      <PageHeader
        eyebrow={dateLabel}
        title={`${greeting(now)}${user ? `, ${user.name.split(" ")[0]}` : ""}`}
        action={<Link className="button" to="/kickoff">Start a new course</Link>}
      />
      <Card title="Milestone progress" className="wide">
        <Empty>Your milestone, mastery and forecast gate date will appear here once a course is planned.</Empty>
      </Card>
      <div className="grid-2">
        <Card title="Today's plan">
          <Empty>Reviews, today's class and homework will be listed here.</Empty>
        </Card>
        <Card title="This week's target">
          <Empty>Sessions, audio and materials against your weekly capacity.</Empty>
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
