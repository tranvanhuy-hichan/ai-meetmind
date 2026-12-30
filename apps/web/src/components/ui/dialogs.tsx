"use client";

import { ChoicePills } from "@/components/ui/ChoicePills";
import { useState } from "react";
import { Dialog } from "@/components/ui/Dialog";
import { fromLocalInput, ScheduleField } from "@/features/meetings/components/ScheduleField";
import { api, type Rooms } from "@/lib/api";
import { PLATFORM_LABEL } from "@/lib/format";
import type { MeetingSummary, OrgSummary, Platform } from "@/lib/types";

const MAX_TITLE_LENGTH = 200; // same limit as the API

interface CreateDialogProps {
  orgs: OrgSummary[];
  initialOrg: string;
  initialTitle?: string;
  initialPlatform?: Platform;
  meetRooms: Rooms;
  onClose: () => void;
  onDone: (meeting: MeetingSummary) => void;
}

export function CreateDialog({ orgs, initialOrg, initialTitle = "", initialPlatform = "meet", meetRooms, onClose, onDone }: CreateDialogProps) {
  const [org, setOrg] = useState(orgs.some((o) => o.id === initialOrg) ? initialOrg : orgs[0]?.id ?? "");
  const [title, setTitle] = useState(initialTitle);
  const [platform, setPlatform] = useState<Platform>(initialPlatform);
  const [url, setUrl] = useState("");
  const [makeRoom, setMakeRoom] = useState(true);
  const [time, setTime] = useState("");
  const [isInviteOnly, setIsInviteOnly] = useState(false);
  const [isAudioOnly, setIsAudioOnly] = useState(false);
  const [isPushToTalk, setIsPushToTalk] = useState(false);
  const [isSameRoom, setIsSameRoom] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const platforms: Platform[] = meetRooms.livekit ? ["meet", "zoom", "livekit"] : ["meet", "zoom"];
  const needsLink = platform !== "livekit"; // a LiveKit room comes with the meeting
  const canMakeRoom = needsLink && meetRooms[platform];
  const wantRoom = canMakeRoom && makeRoom && !url.trim();

  async function submit() {
    setBusy(true);
    setError("");
    try {
      const meeting = await api.createMeeting({ org_id: org, title, meet_url: url.trim() || null, platform, invite_only: isInviteOnly, audio_only: isAudioOnly, push_to_talk: isPushToTalk, same_room: isSameRoom, scheduled_at: fromLocalInput(time) });
      if (wantRoom) {
        try {
          window.location.href = (await api.createMeetRoom(meeting.id)).authorize_url; // Google or Zoom asks once, then sends the user back to the room
          return;
        } catch {
          /* could not start it: the meeting exists, the room page lets them try again */
        }
      }
      onDone(meeting);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tạo được phiên họp");
      setBusy(false);
    }
  }

  return (
    <Dialog
      title="Tạo phiên họp"
      onClose={onClose}
      onSubmit={submit}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy || !title.trim() || !org}>Tạo phiên</button>
        </>
      }
    >
      {orgs.length > 1 && (
        <div className="field">
          <label htmlFor="o">Tổ chức</label>
          <select id="o" className="select" style={{ width: "100%", height: 42 }} value={org} onChange={(e) => setOrg(e.target.value)}>
            {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        </div>
      )}
      <div className="field">
        <label htmlFor="t">Tên phiên họp</label>
        <input id="t" className="input" maxLength={MAX_TITLE_LENGTH} value={title} onChange={(e) => setTitle(e.target.value)} onFocus={(e) => e.target.select()} autoFocus />
      </div>
      <div className="field inline">
        <label>Nền tảng</label>
        <ChoicePills
          label="Nền tảng họp"
          value={platform}
          choices={platforms.map((p) => ({ value: p, label: PLATFORM_LABEL[p] }))}
          onChange={(p) => { setPlatform(p); setUrl(""); }}
        />
      </div>
      {needsLink ? (
        <LinkField platform={platform} url={url} onUrl={setUrl} canMakeRoom={canMakeRoom} makeRoom={makeRoom} onMakeRoom={setMakeRoom} />
      ) : (
        <>
          <div className="field inline">
            <label>Hình ảnh</label>
            <ChoicePills label="Hình ảnh" value={isAudioOnly} onChange={setIsAudioOnly} choices={[{ value: false, label: "Có camera" }, { value: true, label: "Chỉ âm thanh" }]} />
          </div>
          <div className="field inline">
            <label>Micro</label>
            <ChoicePills label="Micro" value={isPushToTalk} onChange={setIsPushToTalk} choices={[{ value: false, label: "Nói tự do" }, { value: true, label: "Nhấn để nói" }]} />
            {isPushToTalk && <span className="muted small">Micro chỉ mở khi giữ nút nói, hợp với nhiều người ngồi chung một phòng.</span>}
          </div>
          <div className="field inline">
            <label>Địa điểm</label>
            <ChoicePills label="Địa điểm" value={isSameRoom} onChange={setIsSameRoom} choices={[{ value: false, label: "Mỗi người một nơi" }, { value: true, label: "Cùng một phòng" }]} />
            {isSameRoom && <span className="muted small">Mỗi người một máy: chỉ lấy tiếng từ micro gần người nói nhất.</span>}
          </div>
        </>
      )}
      <ScheduleField id="s" label="Giờ hẹn (để trống nếu họp ngay)" value={time} onChange={setTime} />
      <div className="field inline">
        <label>Ai vào được</label>
        <ChoicePills label="Ai vào được" value={isInviteOnly} onChange={setIsInviteOnly} choices={[{ value: false, label: "Cả tổ chức" }, { value: true, label: "Người được mời" }]} />
        <span className="muted small">
          {isInviteOnly
            ? "Chỉ người được mời bằng email hoặc mã mới thấy phiên này."
            : "Khi đang diễn ra, cả tổ chức thấy và vào được."}
        </span>
      </div>
      {error && <div className="error">{error}</div>}
    </Dialog>
  );
}

interface LinkFieldProps {
  platform: Platform;
  url: string;
  onUrl: (url: string) => void;
  canMakeRoom: boolean;
  makeRoom: boolean;
  onMakeRoom: (make: boolean) => void;
}

/** Google Meet and Zoom: paste a link, or let MeetMind create the room. */
function LinkField({ platform, url, onUrl, canMakeRoom, makeRoom, onMakeRoom }: LinkFieldProps) {
  return (
    <div className="field">
      <label htmlFor="u">Link {PLATFORM_LABEL[platform]}</label>
      <input id="u" className="input" placeholder={platform === "zoom" ? "https://zoom.us/j/123456789" : "https://meet.google.com/abc-defg-hij"} value={url} onChange={(e) => onUrl(e.target.value)} />
      {canMakeRoom ? (
        <>
          <ChoicePills
            label="Cách tạo phòng"
            value={makeRoom && !url.trim()}
            disabled={!!url.trim()}
            onChange={onMakeRoom}
            choices={[{ value: true, label: "Tạo giúp tôi" }, { value: false, label: "Dán link sau" }]}
          />
          {makeRoom && !url.trim() && <span className="muted small">{platform === "zoom" ? "Zoom" : "Google"} sẽ hỏi quyền một lần để MeetMind tạo phòng.</span>}
        </>
      ) : platform === "zoom" ? (
        <span className="muted small">
          Tạo cuộc họp trong Zoom rồi dán link mời vào đây. Có thể bổ sung sau; cần có link trước khi gọi bot vào họp.
        </span>
      ) : (
        <span className="muted small">
          Tạo phòng ở <a href="https://meet.new" target="_blank" rel="noopener noreferrer">meet.new</a> rồi dán link vào đây. Có thể bổ sung sau; cần có link trước khi gọi bot vào họp.
        </span>
      )}
    </div>
  );
}

export function OrgDialog({ onClose, onDone }: { onClose: () => void; onDone: (o: OrgSummary) => void }) {
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError("");
    try {
      onDone(await api.createOrg(name));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tạo được tổ chức");
      setBusy(false);
    }
  }

  return (
    <Dialog
      title="Tạo tổ chức"
      onClose={onClose}
      onSubmit={submit}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy || !name.trim()}>Tạo tổ chức</button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="n">Tên tổ chức</label>
        <input id="n" className="input" value={name} onChange={(e) => setName(e.target.value)} autoFocus />
      </div>
      {error && <div className="error">{error}</div>}
    </Dialog>
  );
}

export function JoinDialog({ onClose, onDone }: { onClose: () => void; onDone: (m: MeetingSummary) => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError("");
    try {
      onDone(await api.joinMeeting(code));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tham gia được");
      setBusy(false);
    }
  }

  return (
    <Dialog
      title="Tham gia bằng mã"
      onClose={onClose}
      onSubmit={submit}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy || !code.trim()}>Tham gia</button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="c">Mã tham gia do chủ trì cung cấp</label>
        <input id="c" className="input num" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} autoFocus />
      </div>
      {error && <div className="error">{error}</div>}
    </Dialog>
  );
}
