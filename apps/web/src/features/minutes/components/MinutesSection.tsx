import type { ReactNode } from "react";

/** One titled part of the minutes; the same frame for reading and for editing. */
export function MinutesSection({ title, count = 0, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <section className="mn-section">
      <h2>{title}{count > 0 && <span className="mn-count num">{count}</span>}</h2>
      {children}
    </section>
  );
}
