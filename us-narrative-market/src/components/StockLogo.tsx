import { useMemo, useState } from "react";

function logoCandidates(ticker: string): string[] {
  const safe = ticker.replace(/\./g, "-").toUpperCase();
  const sym = ticker.toUpperCase();
  return [
    `/logos/${safe}.png`,
    `https://storage.googleapis.com/iex/api/logos/${sym}.png`,
    `https://financialmodelingprep.com/image-stock/${sym}.png`,
  ];
}

interface StockLogoProps {
  ticker: string;
  size?: number;
}

export function StockLogo({ ticker, size = 32 }: StockLogoProps) {
  const candidates = useMemo(() => logoCandidates(ticker), [ticker]);
  const [idx, setIdx] = useState(0);
  const initials = ticker.slice(0, 2).toUpperCase();

  if (idx >= candidates.length) {
    return (
      <div className="stock-icon stock-icon-fallback" style={{ width: size, height: size }}>
        {initials}
      </div>
    );
  }

  return (
    <div className="stock-icon" style={{ width: size, height: size }}>
      <img
        src={candidates[idx]}
        alt={`${ticker} logo`}
        loading="lazy"
        decoding="async"
        onError={() => setIdx((i) => i + 1)}
      />
    </div>
  );
}
