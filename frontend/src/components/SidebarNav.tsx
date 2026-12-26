import type { NavView } from "../types";
import {
  IconBrand,
  IconDiscover,
  IconLogout,
  IconOrders,
  IconSparkles,
  IconUser,
} from "./Icons";

interface SidebarNavProps {
  activeView: NavView;
  activeOrderCount: number;
  onSelect: (view: NavView) => void;
  onLogout: () => void;
}

const NAV_ITEMS: Array<{
  id: NavView;
  label: string;
  renderIcon: () => React.ReactNode;
}> = [
  { id: "discover", label: "Discover", renderIcon: () => <IconDiscover /> },
  { id: "chat", label: "Genie AI", renderIcon: () => <IconSparkles /> },
  { id: "orders", label: "My Orders", renderIcon: () => <IconOrders /> },
  { id: "profile", label: "Profile", renderIcon: () => <IconUser /> },
];

export function SidebarNav({
  activeView,
  activeOrderCount,
  onSelect,
  onLogout,
}: SidebarNavProps) {
  return (
    <>
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="sidebar-brand">
          <div className="brand-mark">
            <IconBrand size={18} />
          </div>
          <div className="brand-text">
            <strong>Twiggy</strong>
            <span>+ Genie AI</span>
          </div>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item) => {
            const isActive = activeView === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-btn ${isActive ? "active" : ""}`}
                onClick={() => onSelect(item.id)}
                aria-current={isActive ? "page" : undefined}
              >
                <span className="nav-icon">{item.renderIcon()}</span>
                <span className="nav-label">{item.label}</span>
                {item.id === "orders" && activeOrderCount > 0 && (
                  <span className="nav-count">{activeOrderCount}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <button type="button" className="nav-btn logout-btn" onClick={onLogout}>
            <span className="nav-icon">
              <IconLogout />
            </span>
            <span className="nav-label">Logout</span>
          </button>
        </div>
      </aside>

      <nav className="mobile-nav" aria-label="Mobile navigation">
        {NAV_ITEMS.map((item) => {
          const isActive = activeView === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`mobile-nav-btn ${isActive ? "active" : ""}`}
              onClick={() => onSelect(item.id)}
            >
              {item.renderIcon()}
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
    </>
  );
}
