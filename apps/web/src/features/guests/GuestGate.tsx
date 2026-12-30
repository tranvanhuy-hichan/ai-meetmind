"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { clearToken, useAuth } from "@/lib/auth";

export const GUEST_MEETING_KEY = "meetmind.guestMeeting";

/** A guest has one meeting. Everywhere else they are told so, instead of meeting pages that stay empty. */
export function GuestGate({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const path = usePathname();
  if (!user?.is_guest || path.startsWith("/meetings/") || path.startsWith("/khach/")) return <>{children}</>;

  const meetingId = localStorage.getItem(GUEST_MEETING_KEY);

  function leave() {
    clearToken();
    window.location.assign("/login");
  }

  return (
    <main className="guest-page">
      <div className="card guest-card">
        <h1>Bạn đang vào với tư cách khách</h1>
        {meetingId && <a className="btn primary" href={`/meetings/${meetingId}`}>Trở lại phòng họp</a>}
        <button type="button" className="btn" onClick={leave}>Thoát</button>
      </div>
    </main>
  );
}
