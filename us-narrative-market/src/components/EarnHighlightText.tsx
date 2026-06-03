import {
  earnToneClassName,
  resolveEarnHighlightParts,
  type EarnHighlightPart,
} from "../earnHighlight";

export function EarnHighlightText({
  highlight,
  parts,
}: {
  highlight: string;
  parts?: EarnHighlightPart[] | null;
}) {
  const segs = resolveEarnHighlightParts(highlight, parts);
  if (!segs.length) return <>{highlight || "—"}</>;

  return (
    <>
      {segs.map((seg, idx) => (
        <span key={`${idx}-${seg.text}`} className={earnToneClassName(seg)}>
          {seg.text}
        </span>
      ))}
    </>
  );
}
