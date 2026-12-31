import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";

const tabs = [
  { to: "/settings/modules", label: "Modules & Providers" },
  { to: "/settings/general", label: "General" },
];

export function SettingsTabNav() {
  return (
    <div className="mb-5 flex items-center gap-1 border-b border-border">
      {tabs.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          className={({ isActive }) =>
            cn(
              "-mb-px border-b-2 px-3 py-2 text-[13px] font-medium transition-colors",
              isActive
                ? "border-accent text-foreground"
                : "border-transparent text-muted hover:text-foreground",
            )
          }
        >
          {tab.label}
        </NavLink>
      ))}
    </div>
  );
}
