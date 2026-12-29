"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { CreateDialog, JoinDialog } from "@/components/ui/dialogs";
import { IconPlus } from "@/components/ui/Icons";
import { MeetingBrowser } from "@/features/meetings/components/MeetingBrowser";
import { Shell } from "@/components/layout/Shell";
import { api, availableRooms, NO_ROOMS } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import type { OrgSummary } from "@/lib/types";

const FILTER_KEY = "meetmind.org";

function readRememberedOrg(): string {
  try {
    return localStorage.getItem(FILTER_KEY) ?? "";
  } catch {
    return ""; // storage blocked: every organization
  }
}

export default function MeetingsPage() {
  const router = useRouter();
  const { user, logout } = useRequireUser();
  const [orgs, setOrgs] = useState<OrgSummary[] | null>(null);
  const [remembered, setRemembered] = useState("");
  const [meetRooms, setMeetRooms] = useState(NO_ROOMS);
  const [dialog, setDialog] = useState<"create" | "join" | null>(null);

  useEffect(() => {
    if (!user) return;
    setRemembered(readRememberedOrg());
    api.listOrgs().then(setOrgs).catch(() => setOrgs([]));
    api.config().then((c) => setMeetRooms(availableRooms(c))).catch(() => {});
  }, [user]);

  const orgName = useMemo(() => new Map((orgs ?? []).map((o) => [o.id, o.name])), [orgs]);
  const orgId = orgName.has(remembered) ? remembered : ""; // the user may have left that organization

  function pickOrg(id: string) {
    setRemembered(id);
    try {
      localStorage.setItem(FILTER_KEY, id);
    } catch {
      /* storage blocked: applies to this visit only */
    }
  }

  return (
    <Shell user={user} onLogout={logout}>
      <div className="topline">
        <h1>Phiên họp</h1>
        <div className="topline-actions">
          <button className="btn" onClick={() => setDialog("join")}>Tham gia bằng mã</button>
          <button className="btn primary" disabled={!orgs?.length} onClick={() => setDialog("create")}><IconPlus size={16} />Tạo phiên họp</button>
        </div>
      </div>

      <Suspense>
        <MeetingBrowser
          isReady={orgs !== null}
          orgId={orgId}
          orgName={orgName}
          emptyText="Chưa có phiên họp nào. Tạo phiên mới, hoặc đợi lời mời gửi tới email của bạn."
        >
          {orgs !== null && orgs.length > 1 && (
            <select className="select" value={orgId} onChange={(e) => pickOrg(e.target.value)} aria-label="Lọc theo tổ chức">
              <option value="">Tất cả tổ chức</option>
              {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          )}
        </MeetingBrowser>
      </Suspense>

      {dialog === "create" && orgs && (
        <CreateDialog orgs={orgs} initialOrg={orgId} meetRooms={meetRooms} onClose={() => setDialog(null)} onDone={(m) => router.push(`/meetings/${m.id}`)} />
      )}
      {dialog === "join" && <JoinDialog onClose={() => setDialog(null)} onDone={(m) => router.push(`/meetings/${m.id}`)} />}
    </Shell>
  );
}
