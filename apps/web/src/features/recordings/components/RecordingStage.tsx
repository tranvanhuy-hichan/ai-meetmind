"use client";

import { useEffect, useState } from "react";
import { IconDownload, IconTrash } from "@/components/ui/Icons";
import { api, saveBlob } from "@/lib/api";
import type { Recording } from "@/lib/types";

interface Props {
  title: string;
  recordings: Recording[];
  canManage: boolean;
  onDeleted: () => void;
}

const STATE_LABEL = { recording: "Đang ghi âm", saving: "Đang lưu bản ghi…", ready: "", failed: "Không lưu được bản ghi" };

function clock(ms: number): string {
  const total = Math.round(ms / 1000);
  const two = (n: number) => String(n).padStart(2, "0");
  const minutes = `${two(Math.floor(total / 60) % 60)}:${two(total % 60)}`;
  return total >= 3600 ? `${Math.floor(total / 3600)}:${minutes}` : minutes;
}

/** The recordings of the meeting in the large area on the left. */
export function RecordingStage({ title, recordings, canManage, onDeleted }: Props) {
  return (
    <section className="recording-stage" aria-label="Bản ghi cuộc họp">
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
    </section>
  );
}

function RecordingCard({ name, fileName, recording, canManage, onDeleted }: {
  name: string;
  fileName: string;
  recording: Recording;
  canManage: boolean;
  onDeleted: () => void;
}) {
  const [sound, setSound] = useState<{ blob: Blob; url: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const isReady = recording.status === "ready";

  // the address of a player cannot carry the sign-in token, so the file is fetched first
  useEffect(() => () => { if (sound) URL.revokeObjectURL(sound.url); }, [sound]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thao tác không thành công");
    } finally {
      setBusy(false);
    }
  }

  async function fetchSound() {
    if (sound) return sound.blob;
    const blob = await api.fetchRecording(recording.id);
    setSound({ blob, url: URL.createObjectURL(blob) });
    return blob;
  }

  const remove = () => run(async () => {
    if (!window.confirm(`Xóa ${name.toLowerCase()}? Không khôi phục được.`)) return;
    await api.deleteRecording(recording.id);
    onDeleted();
  });

  return (
    <article>
      <header>
        <h2>{name}</h2>
        <p>
          {new Date(recording.started_at).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" })}
          {recording.duration_ms > 0 && ` · ${clock(recording.duration_ms)}`}
          {isReady && ` · ${Math.max(0.1, recording.size / 1024 / 1024).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} MB`}
        </p>
      </header>
      {!isReady && <p className="recording-state">{STATE_LABEL[recording.status]}</p>}
      {sound && <audio controls autoPlay src={sound.url} />}
      <div className="recording-actions">
        {isReady && !sound && <button className="btn sm primary" disabled={busy} onClick={() => run(async () => { await fetchSound(); })}>{busy ? "Đang tải…" : "Nghe"}</button>}
        {isReady && <button className="btn sm" disabled={busy} onClick={() => run(async () => saveBlob(await fetchSound(), fileName))}><IconDownload size={16} />Tải về</button>}
        {canManage && recording.status !== "recording" && <button className="btn sm ghost" disabled={busy} onClick={remove}><IconTrash size={16} />Xóa</button>}
      </div>
      {error && <p className="notice warn" role="alert">{error}</p>}
    </article>
  );
}
