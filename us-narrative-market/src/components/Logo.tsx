import { useId } from "react";

type LogoProps = {
  size?: number;
  className?: string;
};

/** U Stock brand mark: U + upward trend on gradient tile */
export function Logo({ size = 32, className = "" }: LogoProps) {
  const uid = useId().replace(/:/g, "");
  const gradId = `ustock-grad-${uid}`;

  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="U Stock"
    >
      <defs>
        <linearGradient id={gradId} x1="4" y1="2" x2="28" y2="30" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#5b8cff" />
          <stop offset="100%" stopColor="#3861fb" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill={`url(#${gradId})`} />
      <path
        d="M11 10.5v7.4c0 3.6 2.5 5.5 5 5.5s5-1.9 5-5.5v-7.4"
        stroke="white"
        strokeWidth="2.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M20.5 18.2 24.2 14.5 27.5 10.8"
        stroke="#16c784"
        strokeWidth="2.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="27.5" cy="10.8" r="1.35" fill="#16c784" />
    </svg>
  );
}
