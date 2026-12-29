import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { MeetingSummary } from "@/lib/types";

const REFRESH_MS = 15_000;

/** The user's meetings and the ones they may join, kept up to date while the page is in view; null while they load. */
export function useMeetingList(isSignedIn: boolean): MeetingSummary[] | null {
  const [meetings, setMeetings] = useState<MeetingSummary[] | null>(null);

  useEffect(() => {
    if (!isSignedIn) return;
    let isCurrent = true;
    let shown = "";

    async function refresh() {
      if (document.hidden) return;
      try {
        const latest = await api.listMeetings();
        const received = JSON.stringify(latest);
        if (!isCurrent || received === shown) return; // the same list must not redraw the page
        shown = received;
        setMeetings(latest);
      } catch {
        if (isCurrent) setMeetings((current) => current ?? []); // a failed refresh keeps what is on screen
      }
    }

    refresh();
    const timer = setInterval(refresh, REFRESH_MS);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      isCurrent = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [isSignedIn]);

  return meetings;
}
