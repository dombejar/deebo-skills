import { NavLink } from "react-router-dom";

export function Header() {
  return (
    <header className="site-header">
      <div className="tab-bar">
        <NavLink to="/notes">Notes</NavLink>
        <NavLink to="/settings">Settings</NavLink>
      </div>
    </header>
  );
}
