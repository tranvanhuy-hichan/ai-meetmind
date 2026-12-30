"use client";

import { IconChat, IconDoc, IconFile, IconPlay, IconPoll, IconTranscript, IconUsers, IconVideo, IconSparkles } from "@/components/ui/Icons";
import type { SideTab, StageTab } from "@/features/meetings/roomView";

export type MobileTab = SideTab | StageTab;

const ICONS: Partial<Record<MobileTab, typeof IconDoc>> = {
  video: IconVideo, minutes: IconFile, recordings: IconPlay, docs: IconDoc,
  transcript: IconTranscript, chat: IconChat, polls: IconPoll, people: IconUsers, ask: IconSparkles,
};

interface Props {
  tab: MobileTab;
  stageTabs: StageTab[];
  hasPollPanel: boolean;
  unreadCount: number;
  /** There is something said to ask about. */
  canAsk: boolean;
  onTab: (tab: MobileTab) => void;
}

/** On a phone the room shows one pane at a time. */
export function MobileRoomTabs({ tab, stageTabs, hasPollPanel, unreadCount, canAsk, onTab }: Props) {
  const tabs: { id: MobileTab; label: string; badge?: number }[] = [
    { id: "transcript", label: "Hội thoại" },
    { id: "chat", label: "Chat", badge: unreadCount },
  ];
  if (hasPollPanel) tabs.push({ id: "polls", label: "Bỏ phiếu" });
  if (canAsk) tabs.push({ id: "ask", label: "Hỏi đáp" });
  tabs.push({ id: "people", label: "Thành viên" });
  // poll results are in the poll panel already
  if (stageTabs.includes("recordings")) tabs.unshift({ id: "recordings", label: "Bản ghi" });
  if (stageTabs.includes("docs")) tabs.unshift({ id: "docs", label: "Tài liệu" });
  if (stageTabs.includes("minutes")) tabs.unshift({ id: "minutes", label: "Biên bản" });
  if (stageTabs.includes("video")) tabs.unshift({ id: "video", label: "Phòng họp" });

  return (
    <div className="mobile-room-tab-bar" role="tablist">
      {tabs.map((item) => {
        const Icon = ICONS[item.id];
        return (
          <button
            key={item.id}
            role="tab"
            aria-selected={tab === item.id}
            className={`mobile-rtab ${tab === item.id ? "active" : ""}`}
            onClick={() => onTab(item.id)}
          >
            {Icon && <Icon size={19} />}
            <span>{item.label}</span>
            {!!item.badge && <span className="unread num">{item.badge}</span>}
          </button>
        );
      })}
    </div>
  );
}
