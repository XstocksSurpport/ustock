/** 坐标上限：紧贴当前柱图最大值，条形可顶满半轴 */
export function flowAxisLimit(maxAbsUsd: number): number {
  if (maxAbsUsd <= 0) return 1;
  const padded = maxAbsUsd * 1.08;
  const exp = 10 ** Math.floor(Math.log10(padded));
  const step = exp / 2;
  return Math.ceil(padded / step) * step;
}

/** 网格线刻度（对称 5 条，含 0） */
export function flowAxisGridTicks(limit: number): number[] {
  const half = limit / 2;
  return [-limit, -half, 0, half, limit];
}

/** 底部仅显示 3 个文字刻度，避免侧栏宽度下重叠 */
export function flowAxisLabelTicks(limit: number): number[] {
  return [-limit, 0, limit];
}

/** 轴标签：优先用「亿」；较小时用「万」 */
export function formatFlowAxisUsd(n: number): string {
  if (n === 0) return "$0";
  const sign = n < 0 ? "−" : "";
  const abs = Math.abs(n);
  if (abs >= 1e8) {
    const v = abs / 1e8;
    const s = v >= 10 ? v.toFixed(0) : v.toFixed(1);
    return `${sign}$${s}亿`;
  }
  if (abs >= 1e4) return `${sign}$${(abs / 1e4).toFixed(0)}万`;
  return `${sign}$${abs.toLocaleString("en-US")}`;
}

export function flowAxisLabelAlign(
  value: number,
  limit: number,
): "start" | "center" | "end" {
  if (value <= -limit * 0.99) return "start";
  if (value >= limit * 0.99) return "end";
  return "center";
}
