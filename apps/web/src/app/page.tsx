"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Shell } from "@/components/layout/Shell";
import { CreateDialog, OrgDialog } from "@/components/ui/dialogs";
import { IconPlus } from "@/components/ui/Icons";
import { HomeHero } from "@/features/home/components/HomeHero";
import { MeetingCards } from "@/features/home/components/MeetingCards";
import { OrgList } from "@/features/home/components/OrgList";
import { RecentMinutes } from "@/features/home/components/RecentMinutes";
import { TaskList } from "@/features/home/components/TaskList";
import { useRecentMinutes } from "@/features/home/hooks/useRecentMinutes";
import { isLive } from "@/features/meetings/components/MeetingTable";
import { api, availableRooms, NO_ROOMS } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import type { MeetingSummary, OrgSummary, Platform } from "@/lib/types";

const RECENT_LIMIT = 4;

/** A name to start with, so that a quick call needs no typing. */
function getQuickTitle(): string {
  const now = new Date().toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
  return `Họp nhanh ${now}`;
}

export default function HomePage() {
  const router = useRouter();
  const { user, logout, refreshOrgs } = useRequireUser();
  const [meetings, setMeetings] = useState<MeetingSummary[] | null>(null);
  const [orgs, setOrgs] = useState<OrgSummary[] | null>(null);
  const [demo, setDemo] = useState(false);
  const [meetRooms, setMeetRooms] = useState(NO_ROOMS);
  const [newMeeting, setNewMeeting] = useState<Platform | null>(null);
  const [isCreatingOrg, setIsCreatingOrg] = useState(false);
  const recentMinutes = useRecentMinutes(meetings);

  const load = useCallback(() => {
    api.listMeetings().then(setMeetings).catch(() => setMeetings([]));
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
  const live = (meetings ?? []).filter(isLive);
  const recent = meetings && meetings.filter((meeting) => !isLive(meeting)).slice(0, RECENT_LIMIT);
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
        meetings={meetings}
        hasNoOrg={orgs !== null && orgs.length === 0}
        isReady={orgs !== null}
        meetRooms={meetRooms}
        onCreate={setNewMeeting}
        onCreateOrg={() => setIsCreatingOrg(true)}
      />

      {live.length > 0 && (
        <section className="hm-section">
          <div className="hm-head"><h2><span className="live-dot" />Đang diễn ra<span className="hm-live-count num">{live.length}</span></h2></div>
          <MeetingCards meetings={live} orgName={orgName} />
        </section>
      )}

      {(recent === null || recent.length > 0) && (
        <section className="hm-section">
          <div className="hm-head">
            <h2>Phiên họp gần đây</h2>
            <Link href="/meetings" className="btn sm">Xem tất cả</Link>
          </div>
          <MeetingCards meetings={recent} orgName={orgName} />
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
          <div className="hm-head"><h2>Việc cần làm</h2></div>
          <div className="card"><TaskList recent={recentMinutes} userName={userName} /></div>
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
