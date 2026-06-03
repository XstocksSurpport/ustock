interface MobileHomeSearchProps {
  value: string;
  onChange: (value: string) => void;
  onClear: () => void;
  onActivate: () => void;
}

export function MobileHomeSearch({
  value,
  onChange,
  onClear,
  onActivate,
}: MobileHomeSearchProps) {
  return (
    <div className="mobile-home-search search-field">
      <svg
        className="search-icon"
        width="13"
        height="13"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        aria-hidden
      >
        <circle cx="11" cy="11" r="8" />
        <path d="m21 21-4.3-4.3" />
      </svg>
      <input
        type="search"
        enterKeyHint="search"
        placeholder="代码 / 中文名 / 英文名，如 NVDA、英伟达"
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          if (e.target.value.trim()) onActivate();
        }}
        onFocus={onActivate}
        aria-label="搜索股票"
      />
      {value ? (
        <button
          type="button"
          className="search-clear"
          aria-label="清除搜索"
          onClick={onClear}
        >
          ×
        </button>
      ) : null}
    </div>
  );
}
