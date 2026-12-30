"use client";

import { api, type MeetingPatch, type Rooms } from "@/lib/api";
import { InviteCode } from "@/features/meetings/components/InviteCode";
import { MeetingSettings } from "@/features/meetings/components/MeetingSettings";
import { MeetingLink } from "@/features/meetings/components/MeetingLink";
import { InviteBox } from "@/features/meetings/components/InviteBox";
import { avatarClass, IconHand, initials } from "@/components/ui/Icons";
import { ROLE_LABEL } from "@/lib/format";
import { GuestInvite } from "@/features/guests/GuestInvite";
import type { useGuests } from "@/features/guests/useGuests";
import type { MeetingStatus, MeetingSummary, Participant, PresenterRef } from "@/lib/types";

interface Props {
  meeting: MeetingSummary;
  status: MeetingStatus;
  meId: string;
  isHost: boolean;
  guests: ReturnType<typeof useGuests>;
  canManage: boolean;
  isOver: boolean;
  participants: Participant[];
  online: Set<string>;
  presenter: PresenterRef | null;
  /** Raised hands, first raised first. */
  hands: PresenterRef[];
  onChanged: () => void;
  onUpdate: (patch: MeetingPatch) => Promise<unknown>;
  meetRooms: Rooms;
  speaking?: string[];
}

export function ParticipantsPanel({ meeting, status, meId, isHost, canManage, isOver, participants, online, presenter, hands, onChanged, onUpdate, meetRooms, speaking = [], guests }: Props) {
  return (
    <div className="pp">
      {!isOver && meeting.platform !== "livekit" && (
        <MeetingLink meeting={meeting} canManage={canManage} meetRooms={meetRooms} onMeetUrl={(url) => onUpdate({ meet_url: url })} />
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

      {!isOver && canManage && <MeetingSettings meeting={meeting} status={status} onUpdate={onUpdate} />}

      {canManage && !isOver && meeting.platform === "livekit" && <GuestInvite guests={guests} />}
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
          {hands.some((hand) => hand.user_id === p.user_id) && (
            <span className="tag num" title="Đang chờ phát biểu"><IconHand size={13} /> {hands.findIndex((hand) => hand.user_id === p.user_id) + 1}</span>
          )}
          {presenter?.user_id === p.user_id && <span className="tag accent">Trình bày</span>}
          {isHost && p.role !== "host" && !p.is_guest ? (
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
