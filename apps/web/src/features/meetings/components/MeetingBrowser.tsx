"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { IconInbox, IconSearch } from "@/components/ui/Icons";
import { Pager } from "@/components/ui/Pager";
import { MeetingCards } from "@/features/meetings/components/MeetingCards";
import { api, type MeetingState } from "@/lib/api";
import { usePolled } from "@/lib/hooks/usePolled";

const PAGE_SIZE = 12;
const TYPING_PAUSE_MS = 300;
// the short names let all four sit on one row of a phone
const TABS: { id: MeetingState; label: string; short: string }[] = [
  { id: "all", label: "Tất cả", short: "Tất cả" },
  { id: "live", label: "Đang diễn ra", short: "Đang họp" },
  { id: "upcoming", label: "Sắp diễn ra", short: "Sắp tới" },
  { id: "ready", label: "Đã có biên bản", short: "Biên bản" },
];

interface Props {
  isReady: boolean;
  /** Empty = every organization. */
  orgId: string;
  orgName: Map<string, string>;
  /** Shown between the tabs and the search box. */
  children?: ReactNode;
  emptyText: string;
}

/** Tabs, search and pages over the meetings one may see. The address keeps all three, so going back restores them. */
export function MeetingBrowser({ isReady, orgId, orgName, children, emptyText }: Props) {
  const router = useRouter();
  const path = usePathname();
  const params = useSearchParams();
  const state = TABS.find((tab) => tab.id === params.get("state"))?.id ?? "all";
  const text = params.get("q") ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [typed, setTyped] = useState(text);

  const { data, error, reload } = usePolled(isReady ? [orgId, state, text, page].join("|") : null, () =>
    api.listMeetings({ org_id: orgId, state, q: text, page, page_size: PAGE_SIZE }),
  );

  function show(changes: Record<string, string>) {
    const next = new URLSearchParams(window.location.search);
    next.delete("page"); // another list starts at its first page
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    const query = next.toString();
    router.replace(query ? `${path}?${query}` : path, { scroll: false });
  }

  useEffect(() => {
    if (typed.trim() === text) return;
    const timer = setTimeout(() => show({ q: typed.trim() }), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only typing starts a search
  }, [typed]);

  const isFiltering = text !== "" || state !== "all";
  return (
    <section>
      <div className="toolbar loose">
        <div className="page-tabs" role="tablist">
          {TABS.map((tab) => (
            <button key={tab.id} role="tab" aria-selected={state === tab.id} className={state === tab.id ? "active" : ""} onClick={() => show({ state: tab.id === "all" ? "" : tab.id })}>
              <span className="label-long">{tab.label}</span>
              <span className="label-short">{tab.short}</span>
              {data !== null && <span className="count num">{data.counts[tab.id]}</span>}
            </button>
          ))}
        </div>
        {children}
        <div className="search-input-wrap">
          <span className="search-input-icon"><IconSearch size={16} /></span>
          <input type="search" maxLength={100} placeholder="Tìm kiếm" aria-label="Tìm phiên họp" value={typed} onChange={(e) => setTyped(e.target.value)} />
        </div>
      </div>

      {error && <div className="notice warn" role="alert"><span className="grow">{error}</span><button className="btn sm" onClick={reload}>Thử lại</button></div>}
      {!error && data?.items.length === 0 && (
        <div className="card empty"><IconInbox />{isFiltering ? "Không có phiên họp nào khớp với bộ lọc." : emptyText}</div>
      )}
      {!error && data?.items.length !== 0 && <MeetingCards showRole meetings={data?.items ?? null} orgName={orgName} skeletonCount={8} />}
      {data !== null && <Pager page={page} pageSize={PAGE_SIZE} total={data.total} onPage={(next) => show({ page: String(next) })} />}
    </section>
  );
}
