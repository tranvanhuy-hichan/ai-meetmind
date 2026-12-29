"use client";

import { useState } from "react";
import { IconDownload, IconMic, IconTrash } from "@/components/ui/Icons";
import { RecordingPlayer } from "@/features/recordings/components/RecordingPlayer";
import { useSound } from "@/features/recordings/hooks/useSound";
import { api, saveBlob } from "@/lib/api";
import type { Recording } from "@/lib/types";

interface Props {
  title: string;
  recordings: Recording[];
  canManage: boolean;
  onDeleted: () => void;
}

const STATE_LABEL = { recording: "Đang ghi âm…", saving: "Đang lưu bản ghi…", ready: "", failed: "Không lưu được bản ghi" };

/** The recordings of the meeting in the large area on the left. */
export function RecordingStage({ title, recordings, canManage, onDeleted }: Props) {
  return (
    <section className="recording-stage" aria-label="Bản ghi cuộc họp">
      <div className="recording-list">
        {recordings.map((recording, index) => (
          <RecordingCard
            key={recording.id}
            name={recordings.length > 1 ? `Bản ghi ${index + 1}` : "Bản ghi cuộc họp"}
            fileName={`Ghi-am-${title}-${index + 1}.m4a`}
            recording={recording}
            canManage={canManage}
            onDeleted={onDeleted}
          />
        ))}
      </div>
    </section>
  );
}

interface CardProps {
  name: string;
  fileName: string;
  recording: Recording;
  canManage: boolean;
  onDeleted: () => void;
}

function RecordingCard({ name, fileName, recording, canManage, onDeleted }: CardProps) {
  const player = useSound(recording.id, recording.duration_ms);
  const [actionError, setActionError] = useState("");
  const isReady = recording.status === "ready";
  const size = Math.max(0.1, recording.size / 1024 / 1024).toLocaleString("vi-VN", { maximumFractionDigits: 1 });
  const when = new Date(recording.started_at).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" });

  async function download() {
    const sound = await player.load();
    if (sound) saveBlob(sound.blob, fileName);
  }

  async function remove() {
    if (!window.confirm(`Xóa ${name.toLowerCase()}? Không khôi phục được.`)) return;
    setActionError("");
    try {
      await api.deleteRecording(recording.id);
      onDeleted();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Không xóa được bản ghi");
    }
  }

  return (
    <article className="recording-card">
      <header>
        <span className="recording-icon" aria-hidden="true"><IconMic size={22} /></span>
        <div className="recording-name">
          <h2>{name}</h2>
          <p className="num">{when}{isReady && ` · ${size} MB`}</p>
        </div>
        {isReady && <button type="button" className="recording-tool" aria-label="Tải về" title="Tải về" disabled={player.isLoading} onClick={download}><IconDownload size={18} /></button>}
        {canManage && recording.status !== "recording" && <button type="button" className="recording-tool danger" aria-label="Xóa bản ghi" title="Xóa" onClick={remove}><IconTrash size={18} /></button>}
      </header>
      {isReady ? <RecordingPlayer player={player} seconds={recording.duration_ms / 1000} /> : <p className="recording-state" role="status">{STATE_LABEL[recording.status]}</p>}
      {(player.error || actionError) && <p className="notice warn" role="alert">{player.error || actionError}</p>}
    </article>
  );
}
