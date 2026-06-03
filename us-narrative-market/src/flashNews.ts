export interface PolicyNewsItem {
  id: string;
  label?: string;
  source?: string;
  title?: string;
  titleZh?: string;
  body?: string;
  value: string;
  sub?: string;
  link?: string;
}

export interface FlashNewsFull {
  id: string;
  titleZh: string;
  body: string;
  source: string;
  sub?: string;
}

const JIN10_RE =
  /金十数据|金十快讯|金十财经|【\s*金十\s*】|金十/gi;

const FULL_PREFIX = "zone-policy-full:";

export function stripJin10Text(text: string): string {
  return text
    .replace(JIN10_RE, "")
    .replace(/\s+/g, " ")
    .replace(/^[：:\-|/\s]+/, "")
    .trim();
}

export function sanitizeNewsRow(row: PolicyNewsItem): PolicyNewsItem {
  const title = stripJin10Text(row.titleZh || row.value || row.title || "");
  const body = stripJin10Text(row.body || row.title || title);
  const value =
    stripJin10Text(row.value || "") ||
    (title.length > 30 ? `${title.slice(0, 29)}…` : title);
  return {
    ...row,
    label: stripJin10Text(row.label || ""),
    source: row.source || row.label || "财经快讯",
    title: body || title,
    titleZh: title,
    body: body || title,
    value: value || "—",
    link: row.link || "",
  };
}

export function newsHeadline(row: PolicyNewsItem): string {
  return stripJin10Text(row.titleZh || row.value || row.title || "") || "快讯";
}

export function newsBodyOnly(row: PolicyNewsItem): string {
  const body = stripJin10Text(row.body || row.title || "");
  const head = newsHeadline(row);
  if (body && body !== head) return body;
  return body || head || "—";
}

export function newsSourceLabel(row: PolicyNewsItem): string {
  const s = (row.source || row.label || "").trim();
  if (s) return s;
  return row.id.startsWith("jin10-") ? "金十数据" : "财经快讯";
}

function fullCacheKey(id: string): string {
  return `${FULL_PREFIX}${id}`;
}

export function readFlashFullCached(id: string): FlashNewsFull | null {
  try {
    const raw = sessionStorage.getItem(fullCacheKey(id));
    if (!raw) return null;
    return JSON.parse(raw) as FlashNewsFull;
  } catch {
    return null;
  }
}

function writeFlashFullCached(data: FlashNewsFull): void {
  try {
    sessionStorage.setItem(fullCacheKey(data.id), JSON.stringify(data));
  } catch {
    /* quota */
  }
}

/** 拉取并缓存快讯全文（列表更新后后台预取） */
export async function fetchFlashNewsFull(
  id: string,
  fallback?: PolicyNewsItem
): Promise<FlashNewsFull> {
  const cached = readFlashFullCached(id);
  if (cached?.body) return cached;

  const ctrl = new AbortController();
  const t = window.setTimeout(() => ctrl.abort(), 12000);
  try {
    const res = await fetch(
      `/api/macro/flash-news/${encodeURIComponent(id)}?_=${Date.now()}`,
      { signal: ctrl.signal, cache: "no-store" }
    );
    clearTimeout(t);
    if (res.ok) {
      const json = (await res.json()) as { data?: FlashNewsFull };
      if (json.data?.body || json.data?.titleZh) {
        const data: FlashNewsFull = {
          id,
          titleZh: json.data.titleZh || newsHeadline(fallback || { id, value: "" }),
          body: json.data.body || newsBodyOnly(fallback || { id, value: "" }),
          source: json.data.source || newsSourceLabel(fallback || { id, value: "" }),
          sub: json.data.sub,
        };
        writeFlashFullCached(data);
        return data;
      }
    }
  } catch {
    clearTimeout(t);
  }

  const data: FlashNewsFull = {
    id,
    titleZh: newsHeadline(fallback || { id, value: "" }),
    body: newsBodyOnly(fallback || { id, value: "" }),
    source: newsSourceLabel(fallback || { id, value: "" }),
    sub: fallback?.sub,
  };
  writeFlashFullCached(data);
  return data;
}

export function prefetchFlashNewsFull(rows: PolicyNewsItem[]): void {
  for (const row of rows) {
    if (!row.id) continue;
    void fetchFlashNewsFull(row.id, row);
  }
}
