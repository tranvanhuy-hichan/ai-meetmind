"use client";

import { avatarClass, IconMic, IconMicOff, IconVideo, IconVideoOff, initials } from "@/components/ui/Icons";

export interface MediaChoice {
  microphone: boolean;
  camera: boolean;
}

interface Props {
  userName: string;
  media: MediaChoice;
  busy: boolean;
  audioOnly: boolean;
  pushToTalk: boolean;
  message: string;
  onMedia: (media: MediaChoice) => void;
  onEnter: () => void;
}

/** Shown before entering. Nothing is captured yet, and the click lets the browser play sound. */
export function Lobby({ userName, media, busy, audioOnly, pushToTalk, message, onMedia, onEnter }: Props) {
  return (
    <div className="lk-lobby">
      <span className={`avatar lg ${avatarClass(userName)}`}>{initials(userName)}</span>
      <h2>Sẵn sàng vào phòng?</h2>
      <div className="lk-buttons">
        {!pushToTalk && (
          <button
            type="button"
            className={`lk-button ${media.microphone ? "" : "off"}`}
            aria-pressed={media.microphone}
            aria-label="Bật micro khi vào phòng"
            title={media.microphone ? "Micro sẽ bật" : "Micro sẽ tắt"}
            onClick={() => onMedia({ ...media, microphone: !media.microphone })}
          >
            {media.microphone ? <IconMic size={20} /> : <IconMicOff size={20} />}
          </button>
        )}
        {!audioOnly && (
          <button
            type="button"
            className={`lk-button ${media.camera ? "" : "off"}`}
            aria-pressed={media.camera}
            aria-label="Bật camera khi vào phòng"
            title={media.camera ? "Camera sẽ bật" : "Camera sẽ tắt"}
            onClick={() => onMedia({ ...media, camera: !media.camera })}
          >
            {media.camera ? <IconVideo size={20} /> : <IconVideoOff size={20} />}
          </button>
        )}
      </div>
      {pushToTalk && <p className="lk-hint">Trong phòng, giữ nút micro (hoặc phím cách) để nói.</p>}
      <button type="button" className="btn primary" disabled={busy} onClick={onEnter}>
        {busy ? "Đang vào phòng…" : "Vào phòng"}
      </button>
      {message && <div className="error" role="alert">{message}</div>}
    </div>
  );
}
