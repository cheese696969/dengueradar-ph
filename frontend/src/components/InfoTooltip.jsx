import { useState } from "react";
import { Info } from "lucide-react";

export function InfoTooltip({ label, text, className = "" }) {
  const [open, setOpen] = useState(false);

  return (
    <span
      className={`relative inline-flex items-center gap-1 cursor-help ${className}`}
      tabIndex={0}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
      aria-label={`${label}: ${text}`}
    >
      <span className="border-b border-dotted border-[#52605B]">{label}</span>
      <Info className="w-3 h-3 text-[#52605B] shrink-0" />
      {open && (
        <span
          role="tooltip"
          className="absolute left-0 bottom-full mb-1.5 z-40 w-64 rounded border border-[#16201D] bg-[#16201D] px-2.5 py-2 text-[11px] font-normal normal-case tracking-normal leading-relaxed text-[#F6F5F0] pointer-events-none"
        >
          {text}
        </span>
      )}
    </span>
  );
}

