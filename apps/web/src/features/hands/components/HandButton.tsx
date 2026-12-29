"use client";

import { IconHand } from "@/components/ui/Icons";

interface Props {
  isUp: boolean;
  onToggle: () => void;
}

/** In the bar of the call: ask to speak, or take the request back. */
export function HandButton({ isUp, onToggle }: Props) {
  const label = isUp ? "Hạ tay" : "Giơ tay xin phát biểu";
  return (
    <button type="button" className={`lk-button hand-button ${isUp ? "active" : ""}`} aria-pressed={isUp} aria-label={label} title={label} onClick={onToggle}>
      <IconHand size={19} />
    </button>
  );
}
