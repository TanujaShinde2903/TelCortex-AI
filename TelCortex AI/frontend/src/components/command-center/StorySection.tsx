"use client";

import type { ReactNode } from "react";

export default function StorySection({
  step,
  eyebrow,
  title,
  children,
  className = "",
}: {
  step: number;
  eyebrow: string;
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`scroll-mt-4 ${className}`}>
      <div className="flex flex-wrap items-end gap-3 mb-4 pb-3 border-b border-border/35">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-teal-500/15 border border-teal-500/30 text-xs font-bold font-mono text-teal-400">
          {step}
        </span>
        <div>
          <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-muted-foreground">{eyebrow}</p>
          <h2 className="text-base md:text-lg font-semibold tracking-tight text-foreground mt-0.5">{title}</h2>
        </div>
      </div>
      {children}
    </section>
  );
}
