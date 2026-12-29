"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CreateDialog, OrgDialog } from "@/components/ui/dialogs";
import { HeroArt } from "@/components/ui/HeroArt";
import { IconBuilding, IconCaption, IconDoc, IconPlus, IconVideo } from "@/components/ui/Icons";
import { Shell } from "@/components/layout/Shell";
import { OrgGridSkeleton, StatCardsSkeleton } from "@/components/ui/Skeleton";
import { JoinCodeForm } from "@/features/meetings/components/JoinCodeForm";
import { isLive, LiveMeetingCard, MeetingTable } from "@/features/meetings/components/MeetingTable";
import { OrgCard } from "@/features/orgs/components/OrgCard";
import { api, NO_ROOMS } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import type { MeetingSummary, OrgSummary } from "@/lib/types";

const RECENT_LIMIT = 6;

function greeting(hour: number): string {
  if (hour < 11) return "Chào buổi sáng";
  if (hour < 18) return "Chào buổi chiều";
  return "Chào buổi tối";
}

export default function HomePage() {
  const router = useRouter();
  const { user, logout, refreshOrgs } = useRequireUser();
  const [meetings, setMeetings] = useState<MeetingSummary[] | null>(null);
  const [orgs, setOrgs] = useState<OrgSummary[] | null>(null);
  const [demo, setDemo] = useState(false);
  const [meetRooms, setMeetRooms] = useState(NO_ROOMS);
  const [hello, setHello] = useState("Xin chào");
  const [dialog, setDialog] = useState<"create" | "org" | null>(null);

  const load = useCallback(() => {
    api.listMeetings().then(setMeetings).catch(() => setMeetings([]));
    api.listOrgs().then(setOrgs).catch(() => setOrgs([]));
  }, []);

  useEffect(() => {
    if (!user) return;
    setHello(greeting(new Date().getHours()));
    load();
    api
      .config()
      .then((c) => {
        setDemo(c.demo);
        setMeetRooms({ meet: c.meet_rooms, zoom: c.zoom_rooms });
      })
      .catch(() => {});
  }, [user, load]);

  const all = useMemo(() => meetings ?? [], [meetings]);
  const live = useMemo(() => all.filter(isLive), [all]);
  const recent = useMemo(() => all.filter((m) => !isLive(m)).slice(0, RECENT_LIMIT), [all]);
  const orgName = useMemo(() => new Map((orgs ?? []).map((o) => [o.id, o.name])), [orgs]);
  const readyCount = all.filter((m) => m.status === "ready").length;
  const firstName = user ? user.name.trim().split(/\s+/).slice(-1)[0] : "";
  const isLoading = meetings === null || orgs === null;
  const noOrg = orgs !== null && orgs.length === 0;

  let summary = "Đang tải các phiên họp của bạn…";
  if (!isLoading) {
    summary = "Chưa có phiên nào đang diễn ra.";
    if (noOrg) summary = "Tạo tổ chức đầu tiên để bắt đầu họp cùng đồng nghiệp.";
    if (live.length > 0) summary = `${live.length} phiên họp đang diễn ra.`;
  }

  const onOrgCreated = (o: OrgSummary) => {
    setDialog(null);
    refreshOrgs();
    router.push(`/orgs/${o.id}`);
  };

  return (
    <Shell user={user} onLogout={logout}>
      {demo && (
        <div className="notice warn" style={{ marginBottom: 16 }}>
          Đang chạy ở chế độ demo: bot được giả lập bằng một cuộc họp mẫu, chưa kết nối Google Meet.
        </div>
      )}

      <section className="hero">
        <div>
          <h1>{hello}{firstName && <>, <em>{firstName}</em></>}</h1>
          <p>{summary}</p>
          <div className="hero-actions">
            {noOrg ? (
              <button className="btn primary" onClick={() => setDialog("org")}><IconPlus />Tạo tổ chức</button>
            ) : (
              <button className="btn primary" disabled={orgs === null} onClick={() => setDialog("create")}><IconPlus />Tạo phiên họp</button>
            )}
            <JoinCodeForm />
          </div>
        </div>
        <HeroArt />
      </section>

      {live.length > 0 && (
        <section className="section">
          <div className="section-head"><span className="live-dot" /><h2>Đang diễn ra</h2><span className="count">{live.length}</span></div>
          <div className="live-grid">
            {live.map((m) => <LiveMeetingCard key={m.id} meeting={m} org={orgName.get(m.org_id) ?? "Khách mời"} />)}
          </div>
        </section>
      )}

      <div className="section">
        {isLoading ? (
          <StatCardsSkeleton />
        ) : (
          <div className="stats">
            <Stat tone="av-0" icon={<IconVideo />} value={all.length} label="Phiên họp" />
            <Stat tone="av-6" icon={<IconCaption />} value={live.length} label="Đang diễn ra" />
            <Stat tone="av-4" icon={<IconDoc />} value={readyCount} label="Đã có biên bản" />
            <Stat tone="av-3" icon={<IconBuilding />} value={orgs.length} label="Tổ chức" />
          </div>
        )}
      </div>

      <section className="section">
        <div className="section-head">
          <h2 className="grow">Phiên họp gần đây</h2>
          <Link href="/meetings" className="btn sm">Xem tất cả</Link>
        </div>
        <div className="card">
          <MeetingTable
            meetings={meetings === null ? null : recent}
            orgName={orgName}
            empty="Chưa có phiên họp nào. Tạo phiên mới hoặc nhập mã để tham gia."
          />
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2 className="grow">Tổ chức của bạn</h2>
          <button className="btn sm" onClick={() => setDialog("org")}><IconPlus size={15} />Thêm tổ chức</button>
        </div>
        {orgs === null && <OrgGridSkeleton />}
        {noOrg && <div className="card"><div className="empty"><IconBuilding />Tạo tổ chức để mời đồng nghiệp và lưu các phiên họp chung.</div></div>}
        {orgs !== null && !noOrg && (
          <div className="org-grid">
            {orgs.map((o) => <OrgCard key={o.id} org={o} meetingCount={all.filter((m) => m.org_id === o.id).length} />)}
          </div>
        )}
      </section>

      {dialog === "create" && orgs && (
        <CreateDialog orgs={orgs} initialOrg="" meetRooms={meetRooms} onClose={() => setDialog(null)} onDone={(m) => router.push(`/meetings/${m.id}`)} />
      )}
      {dialog === "org" && <OrgDialog onClose={() => setDialog(null)} onDone={onOrgCreated} />}
    </Shell>
  );
}

function Stat({ tone, icon, value, label }: { tone: string; icon: React.ReactNode; value: number; label: string }) {
  return (
    <div className="stat">
      <span className={`icon-tile ${tone}`}>{icon}</span>
      <div><b className="num">{value}</b><span>{label}</span></div>
    </div>
  );
}
