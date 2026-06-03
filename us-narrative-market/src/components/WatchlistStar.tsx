interface WatchlistStarProps {
  active: boolean;
  onToggle: () => void;
  className?: string;
  size?: "sm" | "md";
}

export function WatchlistStar({
  active,
  onToggle,
  className = "",
  size = "sm",
}: WatchlistStarProps) {
  return (
    <button
      type="button"
      className={`watchlist-star watchlist-star--${size} ${active ? "is-active" : ""} ${className}`.trim()}
      aria-label={active ? "移出自选" : "加入自选"}
      aria-pressed={active}
      onClick={(e) => {
        e.stopPropagation();
        onToggle();
      }}
    >
      {active ? "★" : "☆"}
    </button>
  );
}
