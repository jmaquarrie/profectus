import { Card, Empty, PageHeader } from "../components/Page";

const FILTERS = ["All", "Homework", "Classes & slides", "Practice tools", "Audio", "Additional materials", "Real-world"];

export function Library() {
  return (
    <>
      <PageHeader eyebrow="Library" title="Everything for your course" />
      <div className="filters">
        {FILTERS.map((f, i) => (
          <button key={f} type="button" className={`chip ${i === 0 ? "active" : ""}`}>
            {f}
          </button>
        ))}
      </div>
      <Card title="New since your last visit" className="wide">
        <Empty>New and updated items, each with the reason it was added.</Empty>
      </Card>
      <div className="grid-2">
        <Card title="Homework">
          <Empty>Tasks with due dates and status.</Empty>
        </Card>
        <Card title="Additional materials">
          <Empty>Books, articles, videos and podcasts you can mark started, finished or rate.</Empty>
        </Card>
      </div>
    </>
  );
}
