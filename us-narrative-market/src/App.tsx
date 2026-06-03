import {
  startTransition,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { CapitalFlowLeadersChart } from "./components/CapitalFlowLeadersChart";
import { CpiZoneCard } from "./components/CpiZoneCard";
import { EarningsZoneCard } from "./components/EarningsZoneCard";
import { PolicyZoneCard } from "./components/PolicyZoneCard";
import { GoogleAuth } from "./components/GoogleAuth";
import { Logo } from "./components/Logo";

import { StockBoard } from "./components/StockBoard";
import { StockDetailModal } from "./components/StockDetailModal";
import {
  applyColumnSort,
  applyTabDefaultSort,
  cycleSortState,
  type StockSortKey,
  type StockSortState,
} from "./stockSort";

import { loadNameZhMap } from "./stockNames";
import { stockMatchesSearch } from "./stockSearch";
import { enrichMarketStocks, loadStockQuotesMap } from "./stockQuotes";
import { loadWebsitesMap } from "./stockWebsites";

import { loadExchangeMap } from "./tickerExchange";
import type { MarketApiResponse, MarketData, Stock } from "./types";

import {

  changeClass,

  changeStr,

  formatFlow,

  formatMcap,

} from "./utils";
import { useFearGreed } from "./useFearGreed";
import { useWatchlist, WATCHLIST_FILTER_ID } from "./watchlist";
import { MobileHero } from "./components/mobile/MobileHero";
import { MobileNarrativeList } from "./components/mobile/MobileNarrativeList";
import { MobileHomeSearch } from "./components/mobile/MobileHomeSearch";
import { MobilePage } from "./components/mobile/MobilePage";
import { MobileTabBar, type MobileTabId } from "./components/mobile/MobileTabBar";



function RealSpark({ history }: { history: { avgChange: number }[] }) {

  if (!history.length) return null;

  const vals = history.map((h) => h.avgChange);

  const min = Math.min(...vals);

  const max = Math.max(...vals);

  const span = max - min || 1;

  return (

    <div className={`spark ${vals[vals.length - 1] >= 0 ? "up" : "down"}`}>

      {vals.map((v, i) => (

        <span

          key={i}

          style={{ height: `${Math.max(8, ((v - min) / span) * 100)}%` }}

        />

      ))}

    </div>

  );

}



function shouldReplaceData(prev: MarketData | null, next: MarketData): boolean {
  if (!prev?.stocks?.length) return true;
  if (!next.stocks?.length) return false;
  const prevTs = Date.parse(prev.meta.updated || "");
  const nextTs = Date.parse(next.meta.updated || "");
  if (!Number.isNaN(nextTs) && (Number.isNaN(prevTs) || nextTs >= prevTs)) return true;
  return next.stocks.length >= prev.stocks.length;
}

export default function App() {

  const [data, setData] = useState<MarketData | null>(null);

  const [sectorFilter, setSectorFilter] = useState<string | null>(null);

  const [search, setSearch] = useState("");

  const [selectedStock, setSelectedStock] = useState<Stock | null>(null);

  const [columnSort, setColumnSort] = useState<StockSortState>({ key: null, dir: null });

  const [loadError, setLoadError] = useState(false);

  const [nameZhReady, setNameZhReady] = useState(0);
  const [mobileTab, setMobileTab] = useState<MobileTabId>("home");

  const asideRef = useRef<HTMLElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const skipExploreResetRef = useRef(false);
  const [boardHeight, setBoardHeight] = useState(0);
  const fearGreed = useFearGreed();
  const fgScore = fearGreed.score;
  const fgLabel = fearGreed.label;
  const { tickers: watchlist, toggle: toggleWatchlist, isIn: isWatchlisted, count: watchlistCount } =
    useWatchlist();
  const applyMarketBody = useCallback((body: MarketApiResponse) => {
    if (!body.data?.stocks?.length) return false;
    const enriched = {
      ...body.data,
      stocks: enrichMarketStocks(body.data.stocks),
    };
    setData((prev) => (shouldReplaceData(prev, enriched) ? enriched : prev));
    setLoadError(false);
    return true;
  }, []);

  const tryFetchMarket = useCallback(async (url: string, ms: number) => {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), ms);
    try {
      const res = await fetch(url, {
        signal: ctrl.signal,
        cache: url.includes("stocks.json") ? "default" : "no-store",
      });
      clearTimeout(t);
      if (!res.ok) return null;
      return (await res.json()) as MarketApiResponse & MarketData;
    } catch {
      clearTimeout(t);
      return null;
    }
  }, []);

  const applySnapshot = useCallback(
    (snap: (MarketApiResponse & MarketData) | null) => {
      if (!snap) return false;
      if (snap.data?.stocks?.length) {
        return applyMarketBody(snap as MarketApiResponse);
      }
      if (snap.stocks?.length) {
        applyMarketBody({ data: snap as MarketData, loading: false, error: null });
        return true;
      }
      return false;
    },
    [applyMarketBody]
  );

  const loadSnapshot = useCallback(async () => {
    const snap = await tryFetchMarket("/stocks.json", 4000);
    return applySnapshot(snap);
  }, [applySnapshot, tryFetchMarket]);

  const loadLiveApi = useCallback(
    async (background = false) => {
      const q = background ? "?fresh=1" : "";
      const apiBody = await tryFetchMarket(`/api/market${q}`, background ? 12000 : 8000);
      if (apiBody?.data?.stocks?.length) {
        applyMarketBody(apiBody);
      }
    },
    [applyMarketBody, tryFetchMarket]
  );



  useEffect(() => {
    loadExchangeMap().catch(() => {});
  }, []);

  useEffect(() => {

    loadNameZhMap().then(() => setNameZhReady((n) => n + 1));

    loadStockQuotesMap().then(() => {
      setData((prev) =>
        prev ? { ...prev, stocks: enrichMarketStocks(prev.stocks) } : prev
      );
      setNameZhReady((n) => n + 1);
    });
    loadWebsitesMap().then(() => {
      setData((prev) =>
        prev ? { ...prev, stocks: enrichMarketStocks(prev.stocks) } : prev
      );
      setNameZhReady((n) => n + 1);
    });

  }, []);



  useEffect(() => {
    let cancelled = false;
    const bootTimeout = setTimeout(() => {
      if (!cancelled) setLoadError(true);
    }, 8000);

    (async () => {
      const ok = await loadSnapshot();
      if (!cancelled) {
        clearTimeout(bootTimeout);
        if (!ok) setLoadError(true);
        void loadLiveApi(true);
      }
    })();

    const onVisible = () => {
      if (document.visibilityState === "visible") {
        void loadSnapshot();
        void loadLiveApi(true);
      }
    };
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      cancelled = true;
      clearTimeout(bootTimeout);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [loadSnapshot, loadLiveApi]);

  useEffect(() => {
    const pollSec = Math.max(15, data?.meta?.refreshSec ?? 20);
    const id = setInterval(() => {
      if (document.visibilityState === "visible") void loadLiveApi(true);
    }, pollSec * 1000);
    return () => clearInterval(id);
  }, [data?.meta?.refreshSec, loadLiveApi]);

  const isFiltering = !!(search.trim() || sectorFilter);



  const filteredStocks = useMemo(() => {

    if (!data) return [];

    let list: Stock[] = data.stocks;



    if (sectorFilter === WATCHLIST_FILTER_ID) {
      list = list.filter((s) => watchlist.has(s.ticker.toUpperCase()));
    } else if (sectorFilter) {
      list = list.filter((s) => s.sectors.includes(sectorFilter));
    }



    if (search.trim()) {
      list = list.filter((s) => stockMatchesSearch(s, search));
    }



    if (columnSort.key && columnSort.dir) {
      list = applyColumnSort(list, columnSort.key, columnSort.dir);
    } else {
      list = applyTabDefaultSort(list, "rank");
    }

    return list;
  }, [data, sectorFilter, search, columnSort, nameZhReady, watchlist]);

  const listKey = `${columnSort.key ?? ""}|${columnSort.dir ?? ""}|${search}|${sectorFilter ?? ""}|${watchlistCount}|${filteredStocks.length}`;

  const setSearchValue = useCallback((value: string) => {
    if (!value.trim()) {
      startTransition(() => setSearch(value));
    } else {
      setSearch(value);
    }
  }, []);

  const openStock = useCallback((s: Stock) => {
    setSelectedStock(s);
  }, []);

  const toggleColumnSort = useCallback((key: StockSortKey) => {
    startTransition(() => setColumnSort((prev) => cycleSortState(prev, key)));
  }, []);

  const customSortActive = !!(columnSort.key && columnSort.dir);

  useLayoutEffect(() => {
    const aside = asideRef.current;
    if (!aside || !data) return;
    if (typeof window !== "undefined" && window.matchMedia("(max-width: 768px)").matches) {
      setBoardHeight(0);
      return;
    }

    const measure = () => {
      const h = Math.ceil(aside.getBoundingClientRect().height);
      if (h > 0) setBoardHeight(h);
    };

    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(aside);
    window.addEventListener("resize", measure);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [data, sectorFilter, filteredStocks.length]);

  const onSectorClick = useCallback((id: string) => {
    setSectorFilter((prev) => (prev === id ? null : id));
  }, []);

  const resetExploreState = useCallback(() => {
    setSectorFilter(null);
    setSearch("");
    setColumnSort({ key: null, dir: null });
  }, []);

  const handleMobileTab = useCallback(
    (tab: MobileTabId) => {
      setMobileTab((prevTab) => {
        if (prevTab === "explore" && tab !== "explore") {
          resetExploreState();
        }
        if (prevTab === "explore" && tab === "explore") {
          skipExploreResetRef.current = false;
          resetExploreState();
        }
        return tab;
      });

      if (tab === "watchlist") {
        setSectorFilter(WATCHLIST_FILTER_ID);
        return;
      }

      if (tab !== "explore") return;

      if (skipExploreResetRef.current) {
        skipExploreResetRef.current = false;
        requestAnimationFrame(() => searchInputRef.current?.focus());
        return;
      }

      resetExploreState();
      requestAnimationFrame(() => searchInputRef.current?.focus());
    },
    [resetExploreState],
  );

  const onMobileSectorTap = useCallback(
    (id: string) => {
      setSectorFilter(id);
      skipExploreResetRef.current = true;
      handleMobileTab("explore");
    },
    [handleMobileTab],
  );

  const onMobileWatchlistTag = useCallback(() => {
    setSectorFilter(WATCHLIST_FILTER_ID);
    setMobileTab("watchlist");
  }, []);



  if (!data) {

    if (loadError) {

      return (

        <div className="loading">

          加载失败，请刷新页面

          <button type="button" onClick={() => window.location.reload()}>

            刷新

          </button>

        </div>

      );

    }

    return <div className="loading">加载中…</div>;

  }



  const { meta, sectors, history = [] } = data;

  const openTicker = (tk: string) => {
    const s = data.stocks.find((x) => x.ticker.toUpperCase() === tk.toUpperCase());
    if (s) openStock(s);
  };

  const stockBoardEl = (
    <StockBoard
      filteredStocks={filteredStocks}
      listKey={listKey}
      boardHeight={boardHeight}
      columnSort={columnSort}
      sectorFilter={sectorFilter}
      isFiltering={isFiltering}
      customSortActive={customSortActive}
      onToggleSort={toggleColumnSort}
      onOpen={openStock}
      isWatchlisted={isWatchlisted}
      onToggleWatchlist={toggleWatchlist}
    />
  );

  const sectorFlowAside = (
    <>
      <div className="panel panel--capital-flow" id="capital-flow">
        <CapitalFlowLeadersChart onOpenTicker={openTicker} />
      </div>
      <div className="panel">
        <h2>赛道资金</h2>
        {sectors
          .slice()
          .sort((a, b) => b.flow24h - a.flow24h)
          .slice(0, 6)
          .map((s) => (
            <div key={s.id} className="sector-item">
              <span style={{ fontWeight: 500 }}>{s.label}</span>
              <span className={changeClass(s.flow24h)}>{formatFlow(s.flow24h)}</span>
            </div>
          ))}
      </div>
    </>
  );

  const tagRow = (rowClass: string, mobileTags?: boolean) => (
    <div className={rowClass}>
      <button
        type="button"
        className={`tag ${sectorFilter === null ? "active" : ""}`}
        onClick={() => {
          setSectorFilter(null);
          if (mobileTags) setMobileTab("explore");
        }}
      >
        全部
      </button>
      <button
        type="button"
        className={`tag ${sectorFilter === WATCHLIST_FILTER_ID ? "active" : ""}`}
        onClick={() =>
          mobileTags
            ? onMobileWatchlistTag()
            : setSectorFilter((prev) =>
                prev === WATCHLIST_FILTER_ID ? null : WATCHLIST_FILTER_ID,
              )
        }
      >
        自选
        {watchlistCount > 0 ? <span className="tag-count">{watchlistCount}</span> : null}
      </button>
      {sectors.map((s) => (
        <button
          key={s.id}
          type="button"
          className={`tag ${sectorFilter === s.id ? "active" : ""}`}
          onClick={() =>
            mobileTags ? onMobileSectorTap(s.id) : onSectorClick(s.id)
          }
        >
          {s.label}{" "}
          <span className={changeClass(s.avgChange24h)}>{changeStr(s.avgChange24h)}</span>
        </button>
      ))}
    </div>
  );

  const stocksTabActive = mobileTab === "watchlist" || mobileTab === "explore";

  return (

    <div className="app" data-mobile-tab={mobileTab}>

      <header className="header">

        <div className="header-inner">

          <div className="logo">
            <Logo size={32} className="logo-icon" />
            <span className="logo-name">U Stock</span>
          </div>

          <div className="header-search search-field">

            <svg className="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>

              <circle cx="11" cy="11" r="8" />

              <path d="m21 21-4.3-4.3" />

            </svg>

            <input
              ref={searchInputRef}
              placeholder="代码 / 中文名 / 英文名，如 NVDA、英伟达"
              value={search}
              onChange={(e) => setSearchValue(e.target.value)}
            />

            {search ? (
              <button
                type="button"
                className="search-clear"
                aria-label="清除搜索"
                onClick={() => setSearchValue("")}
              >
                ×
              </button>
            ) : null}

          </div>

          <div className="header-actions" id="section-profile">
            <GoogleAuth />
          </div>

        </div>

      </header>

      <div className="mobile-home-search-wrap mobile-only">
        <MobileHomeSearch
          value={search}
          onChange={setSearchValue}
          onClear={() => setSearchValue("")}
          onActivate={() => {
            if (search.trim()) skipExploreResetRef.current = true;
            handleMobileTab("explore");
            requestAnimationFrame(() => searchInputRef.current?.focus());
          }}
        />
      </div>

      <div className="container">

        <div className="desktop-layout">
          <div className="summary-row" id="section-zones">
            <CpiZoneCard />
            <PolicyZoneCard />
            <EarningsZoneCard stocks={data.stocks} onOpenTicker={openTicker} />
          </div>

          {tagRow("tag-row", false)}

          <div className="main-grid" id="section-stocks">
            {stockBoardEl}
            <aside ref={asideRef}>
              {sectorFlowAside}
              <div className="panel adv-dec-panel">
                <h2>涨跌家数</h2>
                <div className="adv-dec-stats">
                  <div className="adv-dec-stat up">
                    <span className="adv-dec-stat-label">上涨</span>
                    <span className="adv-dec-stat-value">{meta.advancers}</span>
                  </div>
                  <div className="adv-dec-stat down">
                    <span className="adv-dec-stat-label">下跌</span>
                    <span className="adv-dec-stat-value">{meta.decliners}</span>
                  </div>
                </div>
              </div>
            </aside>
          </div>
        </div>

        <div className="mobile-layout mobile-only">
          <MobilePage active={mobileTab === "home"}>
            <div className="mobile-home-stack">
              <PolicyZoneCard />
              <EarningsZoneCard stocks={data.stocks} onOpenTicker={openTicker} />
              <div className="mobile-home-hero-wrap">
                <MobileHero
                  sectors={sectors}
                  avgChange24h={meta.avgChange24h}
                  fearScore={fgScore}
                  onSectorTap={onMobileSectorTap}
                />
              </div>
              <CpiZoneCard />
              <div className="mobile-adv-panel">
                <h3>涨跌数</h3>
              <div className="adv-dec-stats">
                <div className="adv-dec-stat up">
                  <span className="adv-dec-stat-label">上涨</span>
                  <span className="adv-dec-stat-value">{meta.advancers}</span>
                </div>
                <div className="adv-dec-stat down">
                  <span className="adv-dec-stat-label">下跌</span>
                  <span className="adv-dec-stat-value">{meta.decliners}</span>
                </div>
              </div>
              </div>
            </div>
          </MobilePage>

          <MobilePage active={mobileTab === "markets"}>
            <MobileNarrativeList
              sectors={sectors}
              activeId={
                sectorFilter && sectorFilter !== WATCHLIST_FILTER_ID ? sectorFilter : null
              }
              onSectorTap={onMobileSectorTap}
            />
            {tagRow("tag-row mobile-markets-tags", true)}
            <div className="mobile-markets-aside">{sectorFlowAside}</div>
          </MobilePage>

          <MobilePage active={stocksTabActive} fill>
            <div className="mobile-stock-shell">
              <div className="main-grid">{stockBoardEl}</div>
            </div>
          </MobilePage>

          <MobilePage active={mobileTab === "profile"}>
            <div className="mobile-profile-card">
              <GoogleAuth />
            </div>
            <div className="mobile-profile-stats">
              <div className="mobile-profile-stat">
                <span className="mobile-profile-stat-label">总市值</span>
                <span className="mobile-profile-stat-val">
                  {meta.totalMarketCap > 0 ? formatMcap(meta.totalMarketCap) : "—"}
                </span>
              </div>
              <div className="mobile-profile-stat">
                <span className="mobile-profile-stat-label">全市场 24h</span>
                <span className={`mobile-profile-stat-val ${changeClass(meta.avgChange24h)}`}>
                  {changeStr(meta.avgChange24h)}
                </span>
              </div>
              <div className="mobile-profile-stat">
                <span className="mobile-profile-stat-label">上涨 / 下跌</span>
                <span className="mobile-profile-stat-val">
                  <span className="up">↑{meta.advancers}</span>{" "}
                  <span className="down">↓{meta.decliners}</span>
                </span>
              </div>
              <div className="mobile-profile-stat">
                <span className="mobile-profile-stat-label">情绪指数</span>
                <span className="mobile-profile-stat-val">
                  {fgScore != null ? `${fgScore}% ${fgLabel}` : "—"}
                </span>
              </div>
            </div>
          </MobilePage>
        </div>

      </div>



      <footer className="footer-bar">
        <span className="fb-mcap">
          <span className="fb-strong">总市值</span>{" "}
          <span className="fb-strong">
            {meta.totalMarketCap > 0 ? formatMcap(meta.totalMarketCap) : "—"}
          </span>
        </span>
        <span className="fb-change">
          <span className="fb-strong">24h</span>{" "}
          <span className={`fb-chg ${changeClass(meta.avgChange24h)}`}>
            {changeStr(meta.avgChange24h)}
          </span>
        </span>
        <span className="fb-breadth">
          <span className="fb-adv up">↑{meta.advancers}</span>{" "}
          <span className="fb-dec down">↓{meta.decliners}</span>
        </span>
        <span className="fb-sentiment-hot">
          情绪 {fgScore != null ? `${fgScore}%` : "—"} {fgLabel}
        </span>
      </footer>

      <MobileTabBar active={mobileTab} onSelect={handleMobileTab} />

      {selectedStock && (
        <StockDetailModal
          stock={selectedStock}
          onClose={() => setSelectedStock(null)}
          watchlisted={isWatchlisted(selectedStock.ticker)}
          onToggleWatchlist={() => toggleWatchlist(selectedStock.ticker)}
        />
      )}

    </div>

  );

}


