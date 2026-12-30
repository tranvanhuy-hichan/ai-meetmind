"use client";

import type { useGuests } from "@/features/guests/useGuests";

/** People at the door. Shown over the room, so the host need not be looking for them. */
export function GuestQueue({ guests }: { guests: ReturnType<typeof useGuests> }) {
  if (guests.waiting.length === 0) return null;
  return (
    <div className="guest-queue" role="alert">
      {guests.waiting.map((person) => (
        <div key={person.id} className="guest-row">
          <span className="grow truncate"><strong>{person.name}</strong> xin vào phòng</span>
          <button type="button" className="btn sm primary" onClick={() => guests.answer(person.id, true)}>Đồng ý</button>
          <button type="button" className="btn sm" onClick={() => guests.answer(person.id, false)}>Từ chối</button>
        </div>
      ))}
      {guests.error !== "" && <p className="notice warn">{guests.error}</p>}
    </div>
  );
}
