"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { CreateDialog, JoinDialog } from "@/components/ui/dialogs";
import { IconInbox, IconPlus, IconSearch } from "@/components/ui/Icons";
import { MeetingCards } from "@/features/meetings/components/MeetingCards";
import { isLive } from "@/features/meetings/components/MeetingTable";
import { useMeetingList } from "@/features/meetings/hooks/useMeetingList";
import { Shell } from "@/components/layout/Shell";
import { api, availableRooms, NO_ROOMS } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import type { OrgSummary } from "@/lib/types";

const FILTER_KEY = "meetmind.org";
const CARDS_PER_STEP = 12;

type StateFilter = "all" | "live" | "ready";
const FILTERS: { id: StateFilter; label: string }[] = [
  { id: "all", label: "Tất cả" },
  { id: "live", label: "Đang diễn ra" },
  { id: "ready", label: "Đã có biên bản" },
];

export default function MeetingsPage() {
  const router = useRouter();
  const { user, logout, orgs: authOrgs } = useRequireUser();
  const meetings = useMeetingList(user !== null);
  const [orgs, setOrgs] = useState<OrgSummary[] | null>(authOrgs.length > 0 ? authOrgs : null);
  const [orgId, setOrgId] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [state, setState] = useState<StateFilter>("all");
  const [meetRooms, setMeetRooms] = useState(NO_ROOMS);
  const [shownCount, setShownCount] = useState(CARDS_PER_STEP);
  const [dialog, setDialog] = useState<"create" | "join" | null>(null);

  const load = useCallback(() => {
    api.listOrgs().then(setOrgs).catch(() => setOrgs([]));
  }, []);

  useEffect(() => {
    if (!user) return;
    load();
    api.config().then((c) => setMeetRooms(availableRooms(c))).catch(() => {});
    try {
      setOrgId(localStorage.getItem(FILTER_KEY) ?? "");
    } catch {
      /* no remembered filter */
    }
  }, [user, load]);

  useEffect(() => {
    if (authOrgs.length > 0 && !orgs) {
      setOrgs(authOrgs);
    }
  }, [authOrgs, orgs]);

  const orgName = useMemo(() => new Map((orgs ?? []).map((o) => [o.id, o.name])), [orgs]);

  const filtered = useMemo(() => {
    if (meetings === null) return null;
    let list = meetings.filter((m) => !orgId || m.org_id === orgId);
    if (state === "live") list = list.filter(isLive);
    if (state === "ready") list = list.filter((m) => m.status === "ready");
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      list = list.filter((m) => {
        const titleMatch = m.title.toLowerCase().includes(q);
        const orgMatch = (orgName.get(m.org_id) ?? "").toLowerCase().includes(q);
        return titleMatch || orgMatch;
      });
    }
    return [...list.filter(isLive), ...list.filter((m) => !isLive(m))];
  }, [meetings, orgId, searchQuery, state, orgName]);

  useEffect(() => setShownCount(CARDS_PER_STEP), [orgId, searchQuery, state]);

  const pick = (id: string) => {
    setOrgId(id);
    try {
      localStorage.setItem(FILTER_KEY, id);
    } catch {
      /* ignore */
    }
  };

  const isFiltering = searchQuery.trim() !== "" || state !== "all" || orgId !== "";
  const emptyText = isFiltering
    ? "Không có phiên họp nào khớp với bộ lọc."
    : "Chưa có phiên họp nào. Tạo phiên mới, hoặc đợi lời mời gửi tới email của bạn.";

  return (
    <Shell user={user} onLogout={logout}>
      <div className="topline">
        <div>
          <h1>Phiên họp</h1>
          <p>{filtered !== null ? `${filtered.length} phiên họp` : "Đang tải…"}</p>
        </div>

        <div className="topline-actions">
          <button className="btn" onClick={() => setDialog("join")}>
            Tham gia bằng mã
          </button>
          <button className="btn primary" disabled={!orgs?.length} onClick={() => setDialog("create")}>
            <IconPlus size={16} />
            Tạo phiên họp
          </button>
        </div>
      </div>

      <section>
        <div className="toolbar loose">
          <div className="page-tabs" role="tablist">
            {FILTERS.map((f) => (
              <button key={f.id} role="tab" aria-selected={state === f.id} className={state === f.id ? "active" : ""} onClick={() => setState(f.id)}>
                {f.label}
              </button>
            ))}
          </div>
          {orgs && orgs.length > 1 && (
            <select className="select" value={orgId} onChange={(e) => pick(e.target.value)} aria-label="Lọc theo tổ chức">
              <option value="">Tất cả tổ chức</option>
              {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          )}
          <div className="search-input-wrap">
            <span className="search-input-icon"><IconSearch size={16} /></span>
            <input type="search" placeholder="Tìm theo tên phiên hoặc tổ chức" aria-label="Tìm phiên họp" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} />
          </div>
        </div>

        {filtered?.length === 0 ? (
          <div className="card empty"><IconInbox />{emptyText}</div>
        ) : (
          <MeetingCards showRole meetings={filtered && filtered.slice(0, shownCount)} orgName={orgName} skeletonCount={8} />
        )}
        {filtered !== null && filtered.length > shownCount && (
          <div className="mc-more">
            <button className="btn" onClick={() => setShownCount(shownCount + CARDS_PER_STEP)}>Xem thêm ({filtered.length - shownCount})</button>
          </div>
        )}
      </section>

      {dialog === "create" && orgs && (
        <CreateDialog
          orgs={orgs}
          initialOrg={orgId}
          meetRooms={meetRooms}
          onClose={() => setDialog(null)}
          onDone={(m) => router.push(`/meetings/${m.id}`)}
        />
      )}
      {dialog === "join" && <JoinDialog onClose={() => setDialog(null)} onDone={(m) => router.push(`/meetings/${m.id}`)} />}
    </Shell>
  );
}
