/** 财报总结着色 — 与 home_zones.EARN_KEYWORD_TONE 一致 */

export interface EarnHighlightPart {
  text: string;
  tone: "bull" | "bear" | "neutral" | string;
  level?: "" | "strong" | "mild" | string;
}

const KEYWORD_TONE: Record<string, { tone: string; level: string }> = {
  超预期: { tone: "bull", level: "strong" },
  达标: { tone: "bull", level: "mild" },
  不及预期: { tone: "bear", level: "strong" },
  高增: { tone: "bull", level: "strong" },
  增长: { tone: "bull", level: "mild" },
  平稳: { tone: "neutral", level: "" },
  下滑: { tone: "bear", level: "mild" },
  骤降: { tone: "bear", level: "strong" },
  待披露: { tone: "neutral", level: "" },
};

const PARSE_KEYS = Object.keys(KEYWORD_TONE).sort((a, b) => b.length - a.length);

function toneForKeyword(key: string): { tone: string; level: string } {
  return KEYWORD_TONE[key] ?? { tone: "neutral", level: "" };
}

function toneClass(tone: string, level: string): string {
  if (tone === "bull") {
    return level === "strong" ? "earn-tone earn-tone--bull-strong" : "earn-tone earn-tone--bull-mild";
  }
  if (tone === "bear") {
    return level === "strong" ? "earn-tone earn-tone--bear-strong" : "earn-tone earn-tone--bear-mild";
  }
  return "earn-tone earn-tone--neutral";
}

/** 无 highlightParts 时从文案解析（兼容旧缓存） */
export function parseEarnHighlightText(text: string): EarnHighlightPart[] {
  const src = text.trim();
  if (!src) return [];

  const parts: EarnHighlightPart[] = [];
  let i = 0;
  while (i < src.length) {
    let matched = false;
    for (const key of PARSE_KEYS) {
      if (src.startsWith(key, i)) {
        const { tone, level } = toneForKeyword(key);
        parts.push({ text: key, tone, level });
        i += key.length;
        matched = true;
        break;
      }
    }
    if (!matched) {
      const nextKey = PARSE_KEYS.map((k) => src.indexOf(k, i)).filter((x) => x >= 0);
      const end = nextKey.length ? Math.min(...nextKey) : src.length;
      const chunk = src.slice(i, end);
      if (chunk) parts.push({ text: chunk, tone: "neutral", level: "" });
      i = end;
    }
  }
  return parts;
}

export function resolveEarnHighlightParts(
  highlight: string,
  parts?: EarnHighlightPart[] | null
): EarnHighlightPart[] {
  if (parts?.length) return parts;
  return parseEarnHighlightText(highlight);
}

export function earnToneClassName(part: EarnHighlightPart): string {
  return toneClass(part.tone, part.level || "");
}
