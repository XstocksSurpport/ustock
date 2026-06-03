import type { ReactNode } from "react";

/** 专区外框不变，内部可放列表 */
export function ZonePanel({
  title,
  badge,
  children,
}: {
  title: string;
  badge?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="summary-card summary-card--zone">
      <h3 className={badge ? "zone-title-has-new" : undefined}>
        {title}
        {badge ? <span className="zone-new-dot" aria-label="有新内容" /> : null}
      </h3>
      <div className="zone-panel">{children}</div>
    </div>
  );
}

export function ZoneRows({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return <ul className={className ? `zone-rows ${className}` : "zone-rows"}>{children}</ul>;
}

export function ZoneRow({
  label,
  value,
  sub,
  href,
  title,
  subTitle,
}: {
  label: string;
  value: string;
  sub?: string;
  href?: string;
  title?: string;
  subTitle?: string;
}) {
  const valNode = href ? (
    <a href={href} target="_blank" rel="noopener noreferrer" title={title || value}>
      {value}
    </a>
  ) : (
    value
  );
  return (
    <li className="zone-rows-item">
      <span className="zone-rows-k">{label}</span>
      <span className="zone-rows-v">{valNode}</span>
      {sub ? (
        <span className="zone-rows-s" title={subTitle || sub}>
          {sub}
        </span>
      ) : null}
    </li>
  );
}
