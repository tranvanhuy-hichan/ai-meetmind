"use client";

import type { SideTab, StageTab } from "@/features/meetings/roomView";

export type MobileTab = SideTab | StageTab;

interface Props {
  tab: MobileTab;
  stageTabs: StageTab[];
  hasPollPanel: boolean;
  unreadCount: number;
  onTab: (tab: MobileTab) => void;
}

/** On a phone the room shows one pane at a time. */
export function MobileRoomTabs({ tab, stageTabs, hasPollPanel, unreadCount, onTab }: Props) {
  const tabs: { id: MobileTab; label: string; badge?: number }[] = [
    { id: "transcript", label: "Hội thoại" },
    { id: "chat", label: "Chat", badge: unreadCount },
  ];
  if (hasPollPanel) tabs.push({ id: "polls", label: "Bỏ phiếu" });
  tabs.push({ id: "people", label: "Thành viên" });
  // poll results are in the poll panel already
  if (stageTabs.includes("recordings")) tabs.unshift({ id: "recordings", label: "Bản ghi" });
  if (stageTabs.includes("docs")) tabs.unshift({ id: "docs", label: "Tài liệu" });
  if (stageTabs.includes("minutes")) tabs.unshift({ id: "minutes", label: "Biên bản" });
  if (stageTabs.includes("video")) tabs.unshift({ id: "video", label: "Phòng họp" });

  return (
    <div className="mobile-room-tab-bar" role="tablist">
      {tabs.map((item) => (
        <button
          key={item.id}
          role="tab"
          aria-selected={tab === item.id}
          className={`mobile-rtab ${tab === item.id ? "active" : ""}`}
          onClick={() => onTab(item.id)}
        >
          {item.label}
          {!!item.badge && <span className="unread num">{item.badge}</span>}
        </button>
      ))}
    </div>
  );
}
