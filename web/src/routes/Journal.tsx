import { Card, PageHeader } from "../components/Page";

export function Journal() {
  return (
    <>
      <PageHeader eyebrow="Reflection" title="Journal" />
      <Card title="This week's prompt" subtitle="How do you feel you're progressing, and what's getting in the way?">
        <form className="journal-form" onSubmit={(e) => e.preventDefault()}>
          <textarea rows={6} placeholder="Write a few lines…" disabled />
          <button className="button secondary" disabled>Save entry</button>
        </form>
      </Card>
    </>
  );
}
