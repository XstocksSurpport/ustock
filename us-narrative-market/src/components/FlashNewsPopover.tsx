import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import {
  fetchFlashNewsFull,
  newsBodyOnly,
  newsHeadline,
  newsSourceLabel,
  readFlashFullCached,
  type FlashNewsFull,
  type PolicyNewsItem,
} from "../flashNews";

interface FlashNewsPopoverProps {
  item: PolicyNewsItem;
  onClose: () => void;
}

export function FlashNewsPopover({ item, onClose }: FlashNewsPopoverProps) {
  const [full, setFull] = useState<FlashNewsFull | null>(() =>
    readFlashFullCached(item.id)
  );
  const [loading, setLoading] = useState(!full?.body);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  useEffect(() => {
    let cancelled = false;
    const cached = readFlashFullCached(item.id);
    if (cached?.body) {
      setFull(cached);
      setLoading(false);
      return;
    }
    setLoading(true);
    void fetchFlashNewsFull(item.id, item).then((data) => {
      if (!cancelled) {
        setFull(data);
        setLoading(false);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [item]);

  const headline = full?.titleZh || newsHeadline(item);
  const body = full?.body || newsBodyOnly(item);
  const source = full?.source || newsSourceLabel(item);
  const time = full?.sub || item.sub || "";

  return createPortal(
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        className="modal-panel modal-panel--flash"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="快讯全文"
      >
        <button
          type="button"
          className="modal-close"
          onClick={onClose}
          aria-label="关闭"
        >
          ×
        </button>

        <div className="flash-news-modal-head">
          {time ? <span className="flash-news-time">{time}</span> : null}
        </div>

        <div className="flash-news-modal-scroll">
          <div className="flash-news-field">
            <span className="flash-news-label">标题：</span>
            <p className="flash-news-title-text">{headline}</p>
          </div>

          <div className="flash-news-field flash-news-field--body">
            {loading ? (
              <p className="flash-news-loading">正在加载全文…</p>
            ) : (
              <div className="flash-news-body">{body}</div>
            )}
          </div>
        </div>

        <footer className="flash-news-source">
          <span className="flash-news-label">来源：</span>
          <span className="flash-news-source-v">{source}</span>
        </footer>
      </div>
    </div>,
    document.body
  );
}
