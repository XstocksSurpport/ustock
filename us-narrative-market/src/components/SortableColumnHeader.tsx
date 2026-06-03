export type SortDirection = "asc" | "desc";

interface SortableColumnHeaderProps {
  label: string;
  active: boolean;
  direction: SortDirection | null;
  onSort: () => void;
  className?: string;
  align?: "left" | "right";
}

export function SortableColumnHeader({
  label,
  active,
  direction,
  onSort,
  className = "",
  align = "left",
}: SortableColumnHeaderProps) {
  const ariaSort =
    active && direction ? (direction === "asc" ? "ascending" : "descending") : "none";

  return (
    <button
      type="button"
      className={`sort-col-btn align-${align} ${active ? "sort-col-active" : ""} ${className}`.trim()}
      onClick={onSort}
      aria-sort={ariaSort}
    >
      <span className="sort-col-label">{label}</span>
      <span className="sort-arrows" aria-hidden>
        <span className={`sort-arrow sort-arrow-up ${direction === "asc" ? "on" : ""}`} />
        <span className={`sort-arrow sort-arrow-down ${direction === "desc" ? "on" : ""}`} />
      </span>
    </button>
  );
}
