import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { AuthProvider, RequireAuth } from "./auth";
import { Layout } from "./components/Layout";
import { CoursesProvider } from "./courses";
import { CourseSetup } from "./routes/CourseSetup";
import { ClassView, NextClass } from "./routes/ClassView";
import { CurrentGate, Gate } from "./routes/Gate";
import { Journal } from "./routes/Journal";
import { Kickoff } from "./routes/Kickoff";
import { Library } from "./routes/Library";
import { Login } from "./routes/Login";
import { NotFound } from "./routes/NotFound";
import { Reviews } from "./routes/Reviews";
import { Settings } from "./routes/Settings";
import { SkillTree } from "./routes/SkillTree";
import { Today } from "./routes/Today";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            element={
              <RequireAuth>
                <CoursesProvider>
                  <Layout />
                </CoursesProvider>
              </RequireAuth>
            }
          >
            <Route index element={<Today />} />
            <Route path="kickoff" element={<Kickoff />} />
            <Route path="courses/:courseId" element={<Today />} />
            <Route path="courses/:courseId/setup" element={<CourseSetup />} />
            <Route path="class" element={<NextClass />} />
            <Route path="courses/:courseId/classes/:classId" element={<ClassView />} />
            <Route path="courses/:courseId/reviews" element={<Reviews />} />
            <Route path="gate" element={<CurrentGate />} />
            <Route path="courses/:courseId/gate" element={<Gate />} />
            <Route path="skill-tree" element={<SkillTree />} />
            <Route path="library" element={<Library />} />
            <Route path="journal" element={<Journal />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);
