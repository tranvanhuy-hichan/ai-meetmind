"use client";

import { api, type Rooms } from "@/lib/api";
import { InviteCode } from "@/features/meetings/components/InviteCode";
import { MeetingLink } from "@/features/meetings/components/MeetingLink";
import { InviteBox } from "@/features/meetings/components/InviteBox";
import { avatarClass, initials } from "@/components/ui/Icons";
import { ROLE_LABEL } from "@/lib/format";
import type { MeetingSummary, Participant, PresenterRef } from "@/lib/types";

interface Props {
  meeting: MeetingSummary;
  meId: string;
  isHost: boolean;
  canManage: boolean;
  isOver: boolean;
  participants: Participant[];
  online: Set<string>;
  presenter: PresenterRef | null;
  onChanged: () => void;
  onMeetUrl: (url: string | null) => Promise<unknown>;
  meetRooms: Rooms;
  speaking?: string[];
}

export function ParticipantsPanel({ meeting, meId, isHost, canManage, isOver, participants, online, presenter, onChanged, onMeetUrl, meetRooms, speaking = [] }: Props) {
  return (
    <div className="pp">
      {!isOver && meeting.platform !== "livekit" && (
        <MeetingLink meeting={meeting} canManage={canManage} meetRooms={meetRooms} onMeetUrl={onMeetUrl} />
      )}

      {!isOver && canManage && (
        <section className="pp-section">
          <div className="pp-title">
            <span>Mời tham gia</span>
            {meeting.invite_code && <InviteCode code={meeting.invite_code} />}
          </div>
          <InviteBox
            compact
            placeholder="Email người cần mời"
            onInvite={async (emails) => {
              const res = await api.inviteToMeeting(meeting.id, emails);
              onChanged();
              return res;
            }}
          />
        </section>
      )}

      <div className="pp-title pp-people-head">
        <span>Người tham gia ({participants.length})</span>
        <span className="pp-online"><span className="dot on" />{online.size} trực tuyến</span>
      </div>
      {participants.map((p) => (
        <div className="person" key={p.user_id}>
          <span className={`avatar ${avatarClass(p.name)} ${speaking.some((n) => n.toLowerCase() === p.name.toLowerCase()) ? "speaking" : ""}`}>
            {initials(p.name)}
            <span className={`dot ${online.has(p.user_id) ? "on" : ""}`} title={online.has(p.user_id) ? "Đang trực tuyến" : "Ngoại tuyến"} />
          </span>
          <div className="grow">
            <div className="truncate">
              {p.name}
              {p.user_id === meId && <span className="muted"> (bạn)</span>}
            </div>
            <div className="muted small truncate">{p.email}</div>
          </div>
          {presenter?.user_id === p.user_id && <span className="tag accent">Trình bày</span>}
          {isHost && p.role !== "host" ? (
            <select
              className="select"
              value={p.role}
              aria-label={`Vai trò của ${p.name}`}
              onChange={async (e) => {
                await api.setRole(meeting.id, p.user_id, e.target.value);
                onChanged();
              }}
            >
              <option value="cohost">{ROLE_LABEL.cohost}</option>
              <option value="member">{ROLE_LABEL.member}</option>
            </select>
          ) : (
            <span className="tag">{ROLE_LABEL[p.role]}</span>
          )}
        </div>
      ))}
    </div>
  );
}
