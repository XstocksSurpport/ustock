/** 热门主题中文名（与后端 narrative id 对应） */
const NARRATIVE_LABEL_ZH: Record<string, string> = {
  "ai-agent": "AI 智能体",
  "ai-infra": "AI 基础设施",
  "optical-net": "光通信",
  "nuclear-theme": "核电",
  "power-grid": "电力电网",
};

export function narrativeLabelZh(id: string, fallback?: string): string {
  return NARRATIVE_LABEL_ZH[id] ?? fallback ?? id;
}
