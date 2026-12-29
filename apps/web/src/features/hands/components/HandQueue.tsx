"use client";

import { useState } from "react";
import { IconClose, IconHand } from "@/components/ui/Icons";
import type { PresenterRef } from "@/lib/types";

interface Props {
  hands: PresenterRef[];
  meId: string;
  canManage: boolean;
  onLower: (userId: string) => void;
  onLowerAll: () => void;
}

/** Who wants to speak, first raised first. A pill until opened, so it hides nothing. */
export function HandQueue({ hands, meId, canManage, onLower, onLowerAll }: Props) {
  const [isOpen, setIsOpen] = useState(false);
  if (hands.length === 0) return null;
  const myPlace = hands.findIndex((hand) => hand.user_id === meId) + 1;
  let summary = `${hands[0].name} đang chờ`;
  if (hands.length > 1) summary = `${hands.length} người chờ · ${hands[0].name} trước`;
  if (myPlace > 0) summary = `Bạn thứ ${myPlace}/${hands.length}`;

  return (
    <section className="hand-queue" aria-label="Hàng chờ phát biểu">
      <button type="button" className="hand-summary" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>
        <IconHand size={16} />
        <span className="truncate">{summary}</span>
      </button>
      {isOpen && (
        <div className="hand-list">
          <ol>
            {hands.map((hand, index) => (
              <li key={hand.user_id}>
                <b className="num">{index + 1}</b>
                <span className="grow truncate">{hand.name}{hand.user_id === meId && " (bạn)"}</span>
                {(canManage || hand.user_id === meId) && (
                  <button type="button" className="btn sm icon-only ghost" aria-label={`Hạ tay ${hand.name}`} title="Hạ tay" onClick={() => onLower(hand.user_id)}>
                    <IconClose size={15} />
                  </button>
                )}
              </li>
            ))}
          </ol>
          {canManage && hands.length > 1 && <button type="button" className="btn sm" onClick={onLowerAll}>Hạ tay tất cả</button>}
        </div>
      )}
    </section>
  );
}
