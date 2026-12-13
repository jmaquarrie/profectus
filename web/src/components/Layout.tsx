import { NavLink, Outlet } from "react-router";
import { useAuth } from "../auth";
import { courseHref, useCourses } from "../courses";

const NAV = [
  { to: "/", label: "Today", end: true },
  { to: "/kickoff", label: "New course" },
  { to: "/class", label: "Lessons" },
  { to: "/skill-tree", label: "Skill tree" },
  { to: "/gate", label: "Gate" },
  { to: "/journal", label: "Journal" },
  { to: "/library", label: "Library" },
  { to: "/settings", label: "Settings" },
];

export function Layout() {
  const { user, logout } = useAuth();
  const { courses } = useCourses();
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">Profectus</div>
        <nav>
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end} className="nav-link">
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-section">Courses</div>
        {courses.length ? (
          courses.map((c) => (
            <NavLink key={c.id} to={courseHref(c)} className="nav-link course-link">
              {c.title}
              {c.stage !== "active" && <span className="badge">setting up</span>}
            </NavLink>
          ))
        ) : (
          <p className="sidebar-empty">No courses yet</p>
        )}
        <div className="sidebar-footer">
          {user && <span>{user.name}</span>}
          <button type="button" className="link-button" onClick={() => void logout()}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
