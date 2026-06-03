import { SortableColumnHeader } from "./SortableColumnHeader";
import { VirtualStockGridBody } from "./VirtualStockGridBody";
import type { StockSortKey, StockSortState } from "../stockSort";
import type { Stock } from "../types";
import { WATCHLIST_FILTER_ID } from "../watchlist";

interface StockBoardProps {
  filteredStocks: Stock[];
  listKey: string;
  boardHeight: number;
  columnSort: StockSortState;
  sectorFilter: string | null;
  isFiltering: boolean;
  customSortActive: boolean;
  onToggleSort: (key: StockSortKey) => void;
  onOpen: (s: Stock) => void;
  isWatchlisted: (ticker: string) => boolean;
  onToggleWatchlist: (ticker: string) => void;
}

export function StockBoard({
  filteredStocks,
  listKey,
  boardHeight,
  columnSort,
  sectorFilter,
  isFiltering,
  customSortActive,
  onToggleSort,
  onOpen,
  isWatchlisted,
  onToggleWatchlist,
}: StockBoardProps) {
  return (
    <div
      className="stock-list-col"
      style={boardHeight > 0 ? { height: boardHeight } : undefined}
    >
      <div className="table-wrap">
        <div className="stock-grid" role="table">
          <div className="stock-grid-row stock-grid-head" role="row">
            <span className="cell-rank" role="columnheader">
              #
            </span>
            <SortableColumnHeader
              label="代码"
              active={columnSort.key === "ticker"}
              direction={columnSort.key === "ticker" ? columnSort.dir : null}
              onSort={() => onToggleSort("ticker")}
            />
            <SortableColumnHeader
              label="全球24h成交额"
              className="cell-turnover-h"
              align="right"
              active={columnSort.key === "turnover"}
              direction={columnSort.key === "turnover" ? columnSort.dir : null}
              onSort={() => onToggleSort("turnover")}
            />
            <SortableColumnHeader
              label="价格"
              align="right"
              active={columnSort.key === "price"}
              direction={columnSort.key === "price" ? columnSort.dir : null}
              onSort={() => onToggleSort("price")}
            />
            <SortableColumnHeader
              label="24h %"
              align="right"
              active={columnSort.key === "change24h"}
              direction={columnSort.key === "change24h" ? columnSort.dir : null}
              onSort={() => onToggleSort("change24h")}
            />
            <SortableColumnHeader
              label="市值"
              className="cell-mcap-h"
              align="right"
              active={columnSort.key === "marketCap"}
              direction={columnSort.key === "marketCap" ? columnSort.dir : null}
              onSort={() => onToggleSort("marketCap")}
            />
          </div>

          <VirtualStockGridBody
            stocks={filteredStocks}
            rankByIndex={isFiltering || customSortActive}
            onOpen={onOpen}
            listKey={`${listKey}|h${boardHeight}`}
            emptyMessage={
              sectorFilter === WATCHLIST_FILTER_ID
                ? "暂无自选股票，点击列表或详情中的 ☆ 添加收藏"
                : "未找到相关股票"
            }
            isWatchlisted={isWatchlisted}
            onToggleWatchlist={onToggleWatchlist}
          />
        </div>
        <p className="table-foot">共 {filteredStocks.length} 条</p>
      </div>
    </div>
  );
}
