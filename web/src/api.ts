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
    mastery_pct: number;
    objectives: { id: string; statement: string; bloom_level: string; mastery_pct: number }[];
    classes: { id: string; title: string; status: string; prepared: boolean; scheduled_for: string | null }[];
  }[];
};
export type ClassSummary = {
  id: string;
  title: string;
  topic: string;
  topic_order: number;
  order: number;
  status: string;
  prepared: boolean;
  scheduled_for: string | null;
};
export type HomeworkItem = { id: string; title: string; due_on: string | null; status: string };
export type TodayView = {
  next_class: ClassSummary | null;
  upcoming: ClassSummary[];
  reviews_due: number;
  homework: HomeworkItem[];
  week: { sessions_done: number; sessions_target: number; minutes_per_session: number };
  completed_classes: number;
};
export type AnswerResult = {
  item_id: string;
  response: unknown;
  correct: boolean;
  dont_know: boolean;
  misconception: string | null;
  explanation?: string;
  correct_index?: number;
  answer?: number;
  display?: string;
  back?: string;
};
export type QuestionItem = {
  id: string;
  kind: "mcq" | "numeric" | "flashcard";
  prompt: string;
  options?: string[];
  unit?: string | null;
  result: AnswerResult | null;
};
export type AnswerSource = "warm_up" | "activity" | "check" | "review";
export type WorkedStep = { text: string; calc?: string; working?: string; result?: number; display?: string };
export type ClassContent = {
  summary: string;
  sources: { title: string; url: string }[];
  sections: { heading: string; body: string; sources: number[] }[];
  worked_example: { title: string; scenario: string; steps: WorkedStep[]; takeaway: string } | null;
  warm_up: QuestionItem[];
  activity: { asset_type_key: string; title: string; instructions: string; items: QuestionItem[] };
  check: QuestionItem[];
  homework: { title: string; instructions: string; due_in_days: number } | null;
};
export type ClassDetail = ClassSummary & { class_count: number; version?: number; content: ClassContent | null };
export type Mistake = {
  id: string;
  misconception: string | null;
  objective: string;
  prompt: string;
  kind: string;
  options: string[] | null;
  your_answer: unknown;
  correct_index?: number;
  display?: string;
  back?: string;
  explanation?: string;
  created_at: string;
  resolved_at: string | null;
};
export type JournalEntry = { id: string; prompt: string | null; body: string; created_at: string };
export type LibraryView = {
  curriculum: { id: string; title: string; url: string | null; kind: string; why_chosen: string | null }[];
  cited: { title: string; url: string; classes: string[] }[];
  homework: HomeworkItem[];
};
export type TutorMode = "ask" | "teach_back";
export type TutorNote = { kind: "gap" | "misconception" | "strength"; note: string; at?: string };
export type TutorSession = { id: string | null; mode: TutorMode; transcript: Message[]; notes: TutorNote[] };
export type CourseTutorNote = TutorNote & { class_title: string; mode: TutorMode };
export type Criterion = { name: string; descriptor: string; points: number };
export type CriterionMark = { criterion: string; points: number; max: number; comment: string };
export type WrittenMark = { criteria: CriterionMark[]; points: number; max: number; summary: string };
export type ExamItemResult = {
  id: string;
  response: unknown;
  correct: boolean;
  correct_index?: number;
  display?: string;
  explanation?: string;
};
export type GateView = {
  milestone_order: number;
  milestone_status: string;
  mastery_pct: number;
  threshold: number;
  unlocked: boolean;
  capstone_brief: string | null;
  capstone_rubric: Criterion[] | null;
  capstone: (WrittenMark & { score: number; passed: boolean; submission: string; submitted_at: string }) | null;
  exam: {
    id: string;
    status: string;
    items: { id: string; kind: "mcq" | "numeric"; prompt: string; options?: string[]; unit?: string | null }[];
    written: { id: string; prompt: string; criteria: Criterion[] }[];
    result: {
      score: number;
      passed: boolean;
      right: number;
      total: number;
      items: ExamItemResult[];
      written: (WrittenMark & { id: string; answer: string })[];
      sat_at: string;
    } | null;
  } | null;
};
export type AgentStatus = { name: string; status: "online" | "unauthorised" | "offline" | "error"; model: string | null; detail: string | null };
export type ModelSource = "tier" | "agent";
export type RoleRoute = {
  key: string;
  label: string;
  description: string;
  needs_web: boolean;
  agent: string;
  model: ModelSource;
  chosen: boolean;
  suggested_agent: string;
  tier: string;
  tier_model: string;
};
export type AgentSettings = {
  roles: RoleRoute[];
  agents: AgentStatus[];
  hermes_base_url: string;
  agents_file: string;
  warnings: string[];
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
  today: TodayView | null;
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
  classDetail: (courseId: string, classId: string) => request<ClassDetail>(`/api/courses/${courseId}/classes/${classId}`),
  prepareClass: (courseId: string, classId: string) =>
    post<ClassDetail>(`/api/courses/${courseId}/classes/${classId}/prepare`),
  completeClass: (courseId: string, classId: string) =>
    post<ClassDetail>(`/api/courses/${courseId}/classes/${classId}/complete`),
  answer: (courseId: string, itemId: string, body: { response: unknown; source: AnswerSource; class_id?: string | null; duration_s?: number }) =>
    post<AnswerResult>(`/api/courses/${courseId}/items/${itemId}/answer`, body),
  reviews: (courseId: string) => request<{ items: QuestionItem[]; due: number }>(`/api/courses/${courseId}/reviews`),
  mistakes: (courseId: string) => request<Mistake[]>(`/api/courses/${courseId}/mistakes`),
  library: (courseId: string) => request<LibraryView>(`/api/courses/${courseId}/library`),
  setHomework: (courseId: string, id: string, status: string) =>
    request<{ id: string; status: string }>(`/api/courses/${courseId}/homework/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  journal: (courseId: string) => request<JournalEntry[]>(`/api/courses/${courseId}/journal`),
  addJournal: (courseId: string, body: { prompt?: string | null; body: string }) =>
    post<JournalEntry>(`/api/courses/${courseId}/journal`, body),
  tutor: (courseId: string, classId: string, mode: TutorMode) =>
    request<TutorSession>(`/api/courses/${courseId}/classes/${classId}/tutor?mode=${mode}`),
  sendTutor: (courseId: string, classId: string, body: { mode: TutorMode; message?: string; new?: boolean }) =>
    post<TutorSession>(`/api/courses/${courseId}/classes/${classId}/tutor`, body),
  tutorNotes: (courseId: string) => request<CourseTutorNote[]>(`/api/courses/${courseId}/tutor-notes`),
  gate: (courseId: string) => request<GateView>(`/api/courses/${courseId}/gate`),
  setExam: (courseId: string) => post<GateView>(`/api/courses/${courseId}/gate/exam`),
  sitExam: (courseId: string, answers: Record<string, unknown>, written: Record<string, string>) =>
    post<GateView>(`/api/courses/${courseId}/gate/exam/answers`, { answers, written }),
  submitCapstone: (courseId: string, text: string) => post<GateView>(`/api/courses/${courseId}/gate/capstone`, { text }),
  agentSettings: () => request<AgentSettings>("/api/settings/agents"),
  saveAgentSettings: (choices: Record<string, { agent: string; model: ModelSource }>) =>
    request<AgentSettings>("/api/settings/agents", { method: "PUT", body: JSON.stringify(choices) }),
  login: (email: string, password: string) =>
    request<User>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
};
