import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { api, type CourseDetail } from "./api";
import { useCourses } from "./courses";

/** The course in the URL, or else the most recent active course. */
export function useCurrentCourse(): { course: CourseDetail | null; loading: boolean } {
  const { courseId } = useParams();
  const { courses } = useCourses();
  const active = [...courses].reverse().find((c) => c.stage === "active");
  const id = courseId ?? active?.id;
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) {
      setCourse(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    api
      .course(id)
      .then(setCourse, () => setCourse(null))
      .finally(() => setLoading(false));
  }, [id]);
  return { course, loading };
}
