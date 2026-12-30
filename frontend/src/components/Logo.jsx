import React from "react";

export function Logo({ className = "h-7 w-7" }) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-label="QuotaForge logo"
    >
      <rect width="32" height="32" rx="7" fill="#0B1220" />
      <path
        d="M16 5L26 10.5V21.5L16 27L6 21.5V10.5L16 5Z"
        stroke="#10B981"
        strokeWidth="2.2"
      />
      <path
        d="M16 10L21.5 13.2V19.2L16 22.4L10.5 19.2V13.2L16 10Z"
        fill="#10B981"
        fillOpacity="0.22"
        stroke="#34D399"
        strokeWidth="1.6"
      />
      <circle cx="16" cy="16" r="2.2" fill="#10B981" />
    </svg>
  );
}
