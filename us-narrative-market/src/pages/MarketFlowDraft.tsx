import "../market-flow.css";

const BUYING = [
  { ticker: "NVDA", flow: "+4.8B" },
  { ticker: "MSFT", flow: "+2.3B" },
  { ticker: "AMD", flow: "+1.7B" },
] as const;

const SELLING = [
  { ticker: "TSLA", flow: "-2.1B" },
  { ticker: "XOM", flow: "-1.6B" },
  { ticker: "UNH", flow: "-1.2B" },
] as const;

const SECTORS = [
  { name: "Technology", dir: "up" as const },
  { name: "Financials", dir: "up" as const },
  { name: "Energy", dir: "down" as const },
  { name: "Healthcare", dir: "down" as const },
];

const NARRATIVE =
  "Capital rotated into AI infrastructure while reducing exposure to Energy and Defensive sectors.";

function FlowTable({
  title,
  colA,
  colB,
  rows,
}: {
  title: string;
  colA: string;
  colB: string;
  rows: readonly { ticker: string; flow: string }[];
}) {
  return (
    <div className="mflow-panel">
      <h3 className="mflow-panel-title">{title}</h3>
      <div className="mflow-table-head">
        <span>{colA}</span>
        <span>{colB}</span>
      </div>
      <ul className="mflow-table-body">
        {rows.map((r) => (
          <li key={r.ticker} className="mflow-table-row">
            <span className="mflow-ticker">{r.ticker}</span>
            <span
              className={
                r.flow.startsWith("+") ? "mflow-flow up" : "mflow-flow down"
              }
            >
              {r.flow}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function MarketFlowDraft() {
  return (
    <div className="mflow-page">
      <div className="mflow-shell">
        <header className="mflow-top">
          <span className="mflow-brand">U Stock</span>
          <span className="mflow-badge">DRAFT</span>
          <a className="mflow-back" href="/">
            ← 返回首页
          </a>
        </header>

        <article className="mflow-terminal" aria-label="Market Flow preview">
          <div className="mflow-terminal-bar">
            <span className="mflow-terminal-dot" />
            <span className="mflow-terminal-dot" />
            <span className="mflow-terminal-dot mflow-terminal-dot--accent" />
          </div>

          <h1 className="mflow-headline">MARKET FLOW</h1>

          <section className="mflow-hero">
            <p className="mflow-hero-label">Net Flow</p>
            <p className="mflow-hero-value up">+$33.5B</p>
            <p className="mflow-hero-sub">Session estimate · US equities</p>
          </section>

          <section className="mflow-grid">
            <FlowTable
              title="BUYING PRESSURE"
              colA="股票"
              colB="流入"
              rows={BUYING}
            />
            <FlowTable
              title="SELLING PRESSURE"
              colA="股票"
              colB="流出"
              rows={SELLING}
            />
            <div className="mflow-panel">
              <h3 className="mflow-panel-title">SECTOR ROTATION</h3>
              <ul className="mflow-sector-list">
                {SECTORS.map((s) => (
                  <li key={s.name} className="mflow-sector-row">
                    <span className="mflow-sector-name">{s.name}</span>
                    <span
                      className={
                        s.dir === "up"
                          ? "mflow-sector-arrow up"
                          : "mflow-sector-arrow down"
                      }
                      aria-hidden
                    >
                      {s.dir === "up" ? "▲" : "▼"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <footer className="mflow-narrative">
            <h2 className="mflow-narrative-title">Narrative</h2>
            <p className="mflow-narrative-text">{NARRATIVE}</p>
          </footer>
        </article>

        <p className="mflow-footnote">
          方案 6 草稿 · 演示数据 · 路径 /market-flow
        </p>
      </div>
    </div>
  );
}
