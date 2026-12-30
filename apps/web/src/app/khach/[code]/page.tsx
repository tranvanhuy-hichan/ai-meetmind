"use client";

import { useEffect, useState } from "react";
import { GUEST_MEETING_KEY } from "@/features/guests/GuestGate";
import { api } from "@/lib/api";
import { saveToken, useAuth } from "@/lib/auth";

const ASK_AGAIN_MS = 2500;

interface Waiting {
  id: string;
  secret: string;
}

/** Where the QR code leads: give a name, wait for the host, walk in. */
export default function GuestDoorPage({ params }: { params: { code: string } }) {
  const storageKey = `meetmind.knock.${params.code}`;
  const { user, loadingUser } = useAuth();
  const [title, setTitle] = useState("");
  const [name, setName] = useState("");
  const [waiting, setWaiting] = useState<Waiting | null>(null);
  const [isRejected, setIsRejected] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.guestDoor(params.code).then((door) => setTitle(door.title)).catch((e) => setError(e.message));
    const saved = sessionStorage.getItem(storageKey); // a reload keeps the place in the queue
    if (saved) setWaiting(JSON.parse(saved) as Waiting);
  }, [params.code, storageKey]);

  useEffect(() => {
    if (waiting === null) return;
    const { id, secret } = waiting;
    const timer = window.setInterval(async () => {
      try {
        const answer = await api.guestStatus(id, secret);
        if (answer.status === "pending") return;
        window.clearInterval(timer);
        sessionStorage.removeItem(storageKey);
        if (answer.status === "rejected" || !answer.token || !answer.meeting_id) {
          setIsRejected(true);
          setWaiting(null);
          return;
        }
        saveToken(answer.token);
        localStorage.setItem(GUEST_MEETING_KEY, answer.meeting_id);
        window.location.assign(`/meetings/${answer.meeting_id}`); // a full load, to sign in as the guest
      } catch (e) {
        setError(e instanceof Error ? e.message : "Mất kết nối");
      }
    }, ASK_AGAIN_MS);
    return () => window.clearInterval(timer);
  }, [waiting, storageKey]);

  async function knock(event: React.FormEvent) {
    event.preventDefault();
    setIsSending(true);
    setError("");
    setIsRejected(false);
    try {
      const request = await api.knock(params.code, name);
      sessionStorage.setItem(storageKey, JSON.stringify(request));
      setWaiting(request);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không gửi được, thử lại");
    } finally {
      setIsSending(false);
    }
  }

  return (
    <main className="guest-page">
      <div className="card guest-card">
        <h1>{title || "Vào họp với tư cách khách"}</h1>
        {error !== "" && <p className="notice warn" role="alert">{error}</p>}
        {isRejected && <p className="notice warn" role="alert">Chủ trì chưa đồng ý cho bạn vào.</p>}
        {title !== "" && !loadingUser && waiting === null && (
          <form onSubmit={knock}>
            <label htmlFor="guest-name">Tên của bạn</label>
            <input id="guest-name" className="input" maxLength={60} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
            {user && !user.is_guest && <p className="muted small">Máy này đang đăng nhập {user.name}. Vào với tư cách khách sẽ đăng xuất tài khoản đó.</p>}
            <button className="btn primary" disabled={name.trim() === "" || isSending}>Xin vào phòng</button>
          </form>
        )}
        {waiting !== null && <p role="status">Đang chờ chủ trì đồng ý. Giữ nguyên trang này.</p>}
      </div>
    </main>
  );
}
