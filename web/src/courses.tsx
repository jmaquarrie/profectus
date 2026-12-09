import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type CourseSummary } from "./api";

type CoursesState = { courses: CourseSummary[]; refresh: () => Promise<void> };
const CoursesContext = createContext<CoursesState | null>(null);

export function CoursesProvider({ children }: { children: ReactNode }) {
  const [courses, setCourses] = useState<CourseSummary[]>([]);
  const refresh = useCallback(async () => {
    try {
      setCourses(await api.courses());
    } catch (e) {
      console.error(e);
    }
  }, []);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  return <CoursesContext.Provider value={{ courses, refresh }}>{children}</CoursesContext.Provider>;
}

export function useCourses(): CoursesState {
  const ctx = useContext(CoursesContext);
  if (!ctx) throw new Error("useCourses must be used inside CoursesProvider");
  return ctx;
}

export function courseHref(c: CourseSummary): string {
  return c.stage === "active" ? `/courses/${c.id}` : `/courses/${c.id}/setup`;
}

export const LEVEL_LABEL: Record<string, string> = {
  novice: "Novice",
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
  expert: "Expert",
};

export function formatDate(iso: string | null | undefined, opts?: Intl.DateTimeFormatOptions): string {
  if (!iso) return "—";
  return new Date(iso + "T00:00:00").toLocaleDateString("en-GB", opts ?? { day: "numeric", month: "short", year: "numeric" });
}
