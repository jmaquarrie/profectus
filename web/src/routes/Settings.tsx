import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, type AgentSettings, type AgentStatus, type ModelSource } from "../api";
import { Card, Empty, PageHeader } from "../components/Page";
import { ErrorNote } from "../components/Working";

const STATUS_LABEL: Record<AgentStatus["status"], string> = {
  online: "Online",
  unauthorised: "Key rejected",
  offline: "Not answering",
  error: "Error",
};

type Choices = Record<string, { agent: string; model: ModelSource }>;

export function Settings() {
  const [data, setData] = useState<AgentSettings | null>(null);
  const [choices, setChoices] = useState<Choices>({});
  const [busy, setBusy] = useState<"load" | "save" | null>("load");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const apply = (d: AgentSettings) => {
    setData(d);
    setChoices(Object.fromEntries(d.roles.map((r) => [r.key, { agent: r.agent, model: r.model }])));
  };

  const load = useCallback(() => {
    setBusy("load");
    setError(null);
    api
      .agentSettings()
      .then(apply, (e: Error) => setError(e.message))
      .finally(() => setBusy(null));
  }, []);
  useEffect(load, [load]);

  const status = useMemo(() => new Map((data?.agents ?? []).map((a) => [a.name, a])), [data]);
  const dirty = !!data && data.roles.some((r) => choices[r.key]?.agent !== r.agent || choices[r.key]?.model !== r.model);
  const sameAgent = choices.author && choices.examiner && choices.author.agent === choices.examiner.agent;

  async function save() {
    setBusy("save");
    setError(null);
    try {
      apply(await api.saveAgentSettings(choices));
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader eyebrow="Settings" title="AI agents" />
      <p className="lede">
        Every AI request goes through Hermes. Each Profectus role can use its own Hermes agent, with its own memory and tools, so the
        Examiner never shares memory with the Author and only the roles that research get web tools.
      </p>
      <ErrorNote error={error} />
      {!data ? (
        <div className="loading">{busy ? "Checking your Hermes agents…" : ""}</div>
      ) : (
        <>
          <Card title="Who does what" subtitle="Changes apply to the next request; nothing needs restarting">
            <table className="roles">
              <thead>
                <tr>
                  <th>Role</th>
                  <th>Hermes agent</th>
                  <th>Model</th>
                </tr>
              </thead>
              <tbody>
                {data.roles.map((r) => {
                  const c = choices[r.key] ?? { agent: r.agent, model: r.model };
                  const st = status.get(c.agent);
                  return (
                    <tr key={r.key}>
                      <td>
                        <strong>{r.label}</strong>
                        {r.needs_web && <span className="tag">web</span>}
                        <div className="muted small">{r.description}</div>
                      </td>
                      <td>
                        <select
                          aria-label={`Agent for ${r.label}`}
                          value={c.agent}
                          onChange={(e) => setChoices((x) => ({ ...x, [r.key]: { ...c, agent: e.target.value } }))}
                        >
                          {data.agents.map((a) => (
                            <option key={a.name} value={a.name}>
                              {a.name}
                              {a.name === r.suggested_agent && a.name !== "default" ? " (made for this role)" : ""}
                              {a.status !== "online" ? ` · ${STATUS_LABEL[a.status].toLowerCase()}` : ""}
                            </option>
                          ))}
                        </select>
                        {st && st.status !== "online" && <div className="warn small">{STATUS_LABEL[st.status]}: {st.detail}</div>}
                      </td>
                      <td>
                        <select
                          aria-label={`Model for ${r.label}`}
                          value={c.model}
                          onChange={(e) => setChoices((x) => ({ ...x, [r.key]: { ...c, model: e.target.value as ModelSource } }))}
                        >
                          <option value="tier">
                            {r.tier_model} ({r.tier} tier)
                          </option>
                          <option value="agent">The agent's own model</option>
                        </select>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {sameAgent && (
              <p className="warn small">
                The Author and the Examiner use the same agent. Give the Examiner its own agent so it never shares memory with the agent
                that wrote the material.
              </p>
            )}
            <div className="row">
              <button className="button" disabled={!dirty || busy !== null} onClick={() => void save()}>
                {busy === "save" ? "Saving…" : "Save"}
              </button>
              {saved && <span className="muted small">Saved.</span>}
            </div>
          </Card>

          <Card title="Available Hermes agents" subtitle={`At ${data.hermes_base_url}`}>
            <ul className="agents">
              {data.agents.map((a) => (
                <li key={a.name}>
                  <span className={`dot ${a.status === "online" ? "mastered" : "fading"}`} />
                  <strong>{a.name}</strong>
                  <span className="muted small">
                    {" "}
                    · {STATUS_LABEL[a.status]}
                    {a.status !== "online" && a.detail ? `: ${a.detail}` : ""}
                  </span>
                  <span className="muted small">
                    {" "}
                    · used by{" "}
                    {data.roles
                      .filter((r) => (choices[r.key]?.agent ?? r.agent) === a.name)
                      .map((r) => r.label)
                      .join(", ") || "nothing"}
                  </span>
                </li>
              ))}
            </ul>
            {data.agents.length <= 1 && (
              <Empty>
                Only Hermes' default agent is registered. Run <code>deploy/lxc/hermes-agents.sh</code> on the server to create one agent
                per role and register your other Hermes agents here.
              </Empty>
            )}
            <p className="muted small">
              Agents are listed from <code>{data.agents_file}</code>, which the install script writes. Run it again after creating
              an agent in Hermes to see it here.
            </p>
            <button className="button ghost" disabled={busy !== null} onClick={load}>
              {busy === "load" ? "Checking…" : "Check again"}
            </button>
          </Card>
        </>
      )}
    </>
  );
}
