import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { AuthProvider, RequireAuth } from "./auth";
import { Layout } from "./components/Layout";
import { ClassView } from "./routes/ClassView";
import { Journal } from "./routes/Journal";
import { Kickoff } from "./routes/Kickoff";
import { Library } from "./routes/Library";
import { Login } from "./routes/Login";
import { NotFound } from "./routes/NotFound";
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
                <Layout />
              </RequireAuth>
            }
          >
            <Route index element={<Today />} />
            <Route path="kickoff" element={<Kickoff />} />
            <Route path="class" element={<ClassView />} />
            <Route path="class/:classId" element={<ClassView />} />
            <Route path="skill-tree" element={<SkillTree />} />
            <Route path="library" element={<Library />} />
            <Route path="journal" element={<Journal />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);
