import type { ReactNode } from "react";

interface MobilePageProps {
  active: boolean;
  children: ReactNode;
  fill?: boolean;
}

export function MobilePage({ active, children, fill }: MobilePageProps) {
  return (
    <section
      className={`mobile-page ${active ? "is-active" : ""} ${fill ? "mobile-page--fill" : ""}`}
      aria-hidden={!active}
    >
      {fill ? (
        <div className="mobile-page-body mobile-page-body--fill">{children}</div>
      ) : (
        <div className="mobile-page-body mobile-page-body--scroll">{children}</div>
      )}
    </section>
  );
}
