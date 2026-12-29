"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Shell } from "@/components/layout/Shell";
import { CreateDialog, OrgDialog } from "@/components/ui/dialogs";
import { IconPlus } from "@/components/ui/Icons";
import { Skeleton } from "@/components/ui/Skeleton";
import { HomeHero } from "@/features/home/components/HomeHero";
import { MeetingCards } from "@/features/meetings/components/MeetingCards";
import { OrgList } from "@/features/home/components/OrgList";
import { RecentMinutes } from "@/features/home/components/RecentMinutes";
import { TaskList } from "@/features/tasks/components/TaskList";
import { useRecentMinutes } from "@/features/home/hooks/useRecentMinutes";
import { api, availableRooms, NO_ROOMS } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { usePolled } from "@/lib/hooks/usePolled";
import type { OrgSummary, Platform } from "@/lib/types";

const TASK_LIMIT = 6;

/** A name to start with, so that a quick call needs no typing. */
function getQuickTitle(): string {
  const now = new Date().toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
  return `Họp nhanh ${now}`;
}

export default function HomePage() {
  const router = useRouter();
  const { user, logout, refreshOrgs } = useRequireUser();
  const { data: overview, error } = usePolled(user ? "overview" : null, api.meetingOverview);
  const tasks = usePolled(user ? "tasks" : null, () => api.listTasks({ scope: "all", state: "open", page: 1, page_size: TASK_LIMIT }));
  const [orgs, setOrgs] = useState<OrgSummary[] | null>(null);
  const [demo, setDemo] = useState(false);
  const [meetRooms, setMeetRooms] = useState(NO_ROOMS);
  const [newMeeting, setNewMeeting] = useState<Platform | null>(null);
  const [isCreatingOrg, setIsCreatingOrg] = useState(false);
  const recentMinutes = useRecentMinutes(overview?.ready ?? null);

  const load = useCallback(() => {
    api.listOrgs().then(setOrgs).catch(() => setOrgs([]));
  }, []);

  useEffect(() => {
    if (!user) return;
    load();
    api
      .config()
      .then((config) => {
        setDemo(config.demo);
        setMeetRooms(availableRooms(config));
      })
      .catch(() => {});
  }, [user, load]);

  const orgName = useMemo(() => new Map((orgs ?? []).map((org) => [org.id, org.name])), [orgs]);
  const live = overview?.live ?? [];
  const upcoming = overview?.upcoming ?? [];
  const recent = overview?.recent ?? null;
  const userName = user?.name ?? "";

  function openNewOrg(org: OrgSummary) {
    setIsCreatingOrg(false);
    refreshOrgs();
    router.push(`/orgs/${org.id}`);
  }

  return (
    <Shell user={user} onLogout={logout}>
      {demo && (
        <div className="notice warn" style={{ marginBottom: 16 }}>
          Đang chạy ở chế độ demo: bot được giả lập bằng một cuộc họp mẫu, chưa kết nối Google Meet.
        </div>
      )}

      <HomeHero
        userName={userName}
        overview={overview}
        hasNoOrg={orgs !== null && orgs.length === 0}
        isReady={orgs !== null}
        meetRooms={meetRooms}
        onCreate={setNewMeeting}
        onCreateOrg={() => setIsCreatingOrg(true)}
      />

      {live.length > 0 && (
        <section className="hm-section">
          <div className="hm-head"><h2><span className="live-dot" />Đang diễn ra<span className="hm-live-count num">{live.length}</span></h2></div>
          <MeetingCards isStrip meetings={live} orgName={orgName} />
        </section>
      )}

      {upcoming.length > 0 && (
        <section className="hm-section">
          <div className="hm-head">
            <h2>Sắp diễn ra</h2>
            <Link href="/meetings?state=upcoming" className="btn sm">Xem tất cả</Link>
          </div>
          <MeetingCards isStrip meetings={upcoming} orgName={orgName} />
        </section>
      )}

      {error && <div className="notice warn" role="alert" style={{ marginTop: 16 }}>{error}</div>}
      {!error && (recent === null || recent.length > 0) && (
        <section className="hm-section">
          <div className="hm-head">
            <h2>Phiên họp gần đây</h2>
            <Link href="/meetings" className="btn sm">Xem tất cả</Link>
          </div>
          <MeetingCards isStrip meetings={recent} orgName={orgName} />
        </section>
      )}

      {recentMinutes !== null && recentMinutes.length > 0 && (
        <section className="hm-section">
          <div className="hm-head"><h2>Biên bản mới</h2></div>
          <RecentMinutes recent={recentMinutes} />
        </section>
      )}

      <div className="hm-section hm-pair">
        <section>
          <div className="hm-head">
            <h2>Việc cần làm</h2>
            <Link href="/tasks" className="btn sm">Xem tất cả</Link>
          </div>
          <div className="card">
            {tasks.data === null && !tasks.error && <Skeleton height={220} rounded={14} style={{ margin: 16 }} />}
            {tasks.error && <p className="hm-blank">{tasks.error}</p>}
            {tasks.data?.items.length === 0 && <p className="hm-blank">Không còn việc nào đang làm.</p>}
            {tasks.data !== null && <TaskList tasks={tasks.data.items} onChanged={tasks.reload} />}
          </div>
        </section>
        <section>
          <div className="hm-head">
            <h2>Tổ chức của bạn</h2>
            <button className="btn sm" onClick={() => setIsCreatingOrg(true)}><IconPlus size={15} />Thêm</button>
          </div>
          <div className="card"><OrgList orgs={orgs} /></div>
        </section>
      </div>

      {newMeeting && orgs && (
        <CreateDialog
          orgs={orgs}
          initialOrg=""
          initialTitle={newMeeting === "livekit" ? getQuickTitle() : ""}
          initialPlatform={newMeeting}
          meetRooms={meetRooms}
          onClose={() => setNewMeeting(null)}
          onDone={(meeting) => router.push(`/meetings/${meeting.id}`)}
        />
      )}
      {isCreatingOrg && <OrgDialog onClose={() => setIsCreatingOrg(false)} onDone={openNewOrg} />}
    </Shell>
  );
}
