export type MobileTabId = "home" | "markets" | "watchlist" | "explore" | "profile";

interface MobileTabBarProps {
  active: MobileTabId;
  onSelect: (tab: MobileTabId) => void;
}

const TABS: { id: MobileTabId; label: string; icon: string }[] = [
  { id: "home", label: "首页", icon: "⌂" },
  { id: "markets", label: "赛道", icon: "▦" },
  { id: "watchlist", label: "自选", icon: "★" },
  { id: "explore", label: "探索", icon: "◎" },
  { id: "profile", label: "我的", icon: "☺" },
];

export function MobileTabBar({ active, onSelect }: MobileTabBarProps) {
  return (
    <nav className="mobile-tab-bar mobile-only" aria-label="主导航">
      {TABS.map((t) => (
        <button
          key={t.id}
          type="button"
          className={`mobile-tab-item ${active === t.id ? "is-active" : ""}`}
          aria-current={active === t.id ? "page" : undefined}
          onClick={() => onSelect(t.id)}
        >
          <span className="mobile-tab-icon" aria-hidden>
            {t.icon}
          </span>
          <span className="mobile-tab-label">{t.label}</span>
        </button>
      ))}
    </nav>
  );
}
