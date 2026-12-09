// Thin client for the learner API. The session cookie is sent automatically
// (same origin in production; proxied by Vite in development).

export type User = { id: string; name: string; email: string; timezone: string };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...init.headers },
    ...init,
  });
  if (!res.ok) {
    let message = res.statusText;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export type Stage = "kickoff" | "discovery" | "diagnostic" | "plan" | "review" | "active";
export type CourseSummary = { id: string; title: string; status: string; stage: Stage };
export type Message = { role: "user" | "assistant"; content: string };
export type Capture = {
  title: string | null;
  goal: string | null;
  why: string | null;
  definition_of_done: string | null;
  skill_type: string | null;
  availability: {
    days_per_week: number | null;
    minutes_per_session: number | null;
    best_time: string | null;
    commute_audio: boolean | null;
    busyness: string | null;
  };
  motivation: {
    style: string | null;
    calendar_blocks: boolean | null;
    journal_frequency: string | null;
    public_log: boolean | null;
  };
  formats: string[];
  data_permissions: string[];
  data_permissions_confirmed: boolean;
};
export type Source = { id: string; title: string; url: string | null; kind: string; weight: number; why_chosen: string | null };
export type MapTopic = { key: string; title: string; summary: string | null; weight: number; agreement: number; sources: string[] };
export type DiagnosticItem = {
  id: string;
  topic_key: string;
  topic_title: string;
  prompt: string;
  options: string[];
  correct_index?: number;
  explanation?: string;
};
export type DiagnosticResult = { topic_key: string; topic_title: string; level: string; score: number; correct: number; total: number };
export type PlannedTopic = {
  title: string;
  summary: string | null;
  objectives: { statement: string; bloom_level: string }[];
  classes: { title: string; focus?: string | null }[];
};
export type PlanView = {
  draft_id: string;
  level_from: string;
  level_to: string;
  plan: { title: string; rationale: string; topics: PlannedTopic[]; capstone_brief: string };
  warnings: string[];
  preview: {
    topics: number;
    objectives: number;
    classes: number;
    first_class: string | null;
    forecast_gate_date: string | null;
    sessions_per_week: number;
    minutes_per_session: number;
  };
  reason: string | null;
};
export type MilestoneView = {
  id: string;
  order: number;
  title: string | null;
  level_from: string;
  level_to: string;
  status: string;
  mastery_pct: number;
  forecast_date: string | null;
  capstone_brief: string | null;
  classes_total: number;
  topics: {
    id: string;
    title: string;
    status: string;
    objectives: { statement: string; bloom_level: string }[];
    classes: { id: string; title: string; status: string; scheduled_for: string | null }[];
  }[];
};
export type CourseDetail = CourseSummary & {
  goal: string | null;
  definition_of_done: string | null;
  skill_type: string | null;
  settings: Record<string, unknown>;
  kickoff: { status: string; transcript: Message[]; capture: Capture; missing: string[]; step: string } | null;
  topic_map: { id: string; topics: MapTopic[]; sources: Source[] } | null;
  diagnostic: {
    id: string;
    status: string;
    items: DiagnosticItem[];
    answers: Record<string, number | null>;
    results: DiagnosticResult[];
  } | null;
  plan: PlanView | null;
  milestone: MilestoneView | null;
};

const post = <T>(path: string, body: unknown = {}) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  me: () => request<User>("/api/auth/me"),
  courses: () => request<CourseSummary[]>("/api/courses"),
  course: (id: string) => request<CourseDetail>(`/api/courses/${id}`),
  createCourse: () => post<CourseDetail>("/api/courses"),
  sendKickoff: (id: string, content: string) => post<CourseDetail>(`/api/courses/${id}/kickoff/messages`, { content }),
  completeKickoff: (id: string) => post<CourseDetail>(`/api/courses/${id}/kickoff/complete`),
  discover: (id: string) => post<CourseDetail>(`/api/courses/${id}/discovery`),
  startDiagnostic: (id: string) => post<CourseDetail>(`/api/courses/${id}/diagnostic`),
  answerDiagnostic: (id: string, answers: Record<string, number | null>) =>
    post<CourseDetail>(`/api/courses/${id}/diagnostic/answers`, { answers }),
  makePlan: (id: string, feedback?: string) => post<CourseDetail>(`/api/courses/${id}/plan`, { feedback: feedback || null }),
  acceptPlan: (id: string, draftId: string) => post<CourseDetail>(`/api/courses/${id}/plan/accept`, { draft_id: draftId }),
  login: (email: string, password: string) =>
    request<User>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
};
