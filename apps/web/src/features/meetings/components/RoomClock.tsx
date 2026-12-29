"use client";

import { useEffect, useState } from "react";
import { IconClock } from "@/components/ui/Icons";
import { clock, parseTime } from "@/lib/format";

/** Time since the meeting started; stops at the end time once it is over. */
export function RoomClock({ running, startedAt, endedAt }: { running: boolean; startedAt: string; endedAt: string | null }) {
  const [now, setNow] = useState<number | null>(null);

  useEffect(() => {
    setNow(Date.now());
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);

  if (now === null) return null;
  const end = endedAt ? parseTime(endedAt).getTime() : now;
  return (
    <span className="rh-clock num" title="Thời lượng cuộc họp">
      <IconClock size={16} />
      {clock(end - parseTime(startedAt).getTime())}
    </span>
  );
}
