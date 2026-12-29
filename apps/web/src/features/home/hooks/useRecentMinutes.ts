"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { MeetingSummary, MinutesData } from "@/lib/types";

/** Tasks further back than this are old news on the home page. */
const MEETINGS_TO_READ = 5;

export interface MeetingMinutes {
  meeting: MeetingSummary;
  minutes: MinutesData;
}

async function readMinutes(meeting: MeetingSummary): Promise<MeetingMinutes | null> {
  try {
    const response = await api.getMinutes(meeting.id);
    return response && { meeting, minutes: response.minutes };
  } catch {
    return null; // one unreadable meeting must not empty the page
  }
}

/** Minutes of the latest finished meetings, newest first; null while they load. */
export function useRecentMinutes(meetings: MeetingSummary[] | null): MeetingMinutes[] | null {
  const [recent, setRecent] = useState<MeetingMinutes[] | null>(null);

  useEffect(() => {
    if (meetings === null) return;
    let isCurrent = true;
    const finished = meetings.filter((meeting) => meeting.status === "ready").slice(0, MEETINGS_TO_READ);
    Promise.all(finished.map(readMinutes)).then((results) => {
      if (isCurrent) setRecent(results.filter((result): result is MeetingMinutes => result !== null));
    });
    return () => {
      isCurrent = false;
    };
  }, [meetings]);

  return recent;
}
