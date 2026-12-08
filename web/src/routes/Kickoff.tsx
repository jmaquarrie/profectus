import { Card, Empty, PageHeader } from "../components/Page";

const STEPS = ["Goal", "Your time", "Motivation", "Diagnostic", "Plan"];

export function Kickoff() {
  return (
    <>
      <PageHeader eyebrow="New course" title="What would you like to learn?" />
      <ol className="steps">
        {STEPS.map((s, i) => (
          <li key={s} className={i === 0 ? "current" : ""}>
            <span>{i + 1}</span> {s}
          </li>
        ))}
      </ol>
      <div className="grid-kickoff">
        <Card title="Conversation" className="chat">
          <Empty>The kickoff conversation arrives in Phase 1.</Empty>
          <form className="composer" onSubmit={(e) => e.preventDefault()}>
            <input disabled placeholder="Describe what you want to learn…" aria-label="Message" />
            <button className="button" disabled>Send</button>
          </form>
        </Card>
        <Card title="Your course, so far">
          <dl className="facts">
            {["Goal", "Skill type", "Weekly capacity", "Curriculum sources", "Real data you allow"].map((k) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>Not set yet</dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>
    </>
  );
}
