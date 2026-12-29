"use client";

import type { ReactNode } from "react";
import { StartAudio, useRoomContext, useTrackToggle } from "@livekit/components-react";
import { Track } from "livekit-client";
import { useCall } from "@/features/livekit/call/CallProvider";
import { PushToTalk } from "@/features/livekit/components/PushToTalk";
import { IconLeave, IconMic, IconMicOff, IconScreenShare, IconVideo, IconVideoOff } from "@/components/ui/Icons";

type Source = Track.Source.Microphone | Track.Source.Camera | Track.Source.ScreenShare;

/** Phones cannot share their screen from a browser. */
function canShareScreen(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices && "getDisplayMedia" in navigator.mediaDevices;
}

/** `compact` leaves out screen sharing, which has no room in the corner window. */
export function MediaControls({ onError, compact = false }: { onError: (message: string) => void; compact?: boolean }) {
  const room = useRoomContext();
  const { call, setBarSlot } = useCall();
  return (
    <div className="lk-buttons lk-bar" role="toolbar" aria-label="Micro, camera và màn hình">
      {call?.pushToTalk ? (
        <PushToTalk compact={compact} onError={onError} />
      ) : (
        <Toggle source={Track.Source.Microphone} name="micro" on={<IconMic size={20} />} off={<IconMicOff size={20} />} onError={onError} />
      )}
      {!call?.audioOnly && (
        <Toggle source={Track.Source.Camera} name="camera" on={<IconVideo size={20} />} off={<IconVideoOff size={20} />} onError={onError} />
      )}
      {!compact && canShareScreen() && (
        <Toggle source={Track.Source.ScreenShare} name="chia sẻ màn hình" on={<IconScreenShare size={20} />} off={<IconScreenShare size={20} />} onError={onError} />
      )}
      <button type="button" className="lk-button leave" aria-label="Rời phòng" title="Rời phòng" onClick={() => room.disconnect()}>
        <IconLeave size={20} />
      </button>
      {!compact && <span className="lk-host" ref={setBarSlot} />}
      <StartAudio className="btn sm" label="Bật âm thanh" />
    </div>
  );
}

interface ToggleProps {
  source: Source;
  name: string;
  on: ReactNode;
  off: ReactNode;
  onError: (message: string) => void;
}

function Toggle({ source, name, on, off, onError }: ToggleProps) {
  const { enabled, pending, toggle } = useTrackToggle({ source });
  const isScreen = source === Track.Source.ScreenShare;
  // a muted microphone is something to notice; a screen that is not shared is normal
  let look = enabled ? "" : "off";
  if (isScreen) look = enabled ? "active" : "";

  async function change() {
    try {
      await toggle();
    } catch (e) {
      const cancelled = isScreen && e instanceof Error && e.name === "NotAllowedError";
      if (!cancelled) onError(`Không bật được ${name}. Kiểm tra quyền của trình duyệt.`);
    }
  }

  const label = `${enabled ? "Tắt" : "Bật"} ${name}`;
  return (
    <button type="button" className={`lk-button ${look}`} aria-pressed={enabled} aria-label={label} title={label} disabled={pending} onClick={change}>
      {enabled ? on : off}
    </button>
  );
}
