"use client";

import React from "react";

interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  width?: string | number;
  height?: string | number;
  rounded?: string | number;
}

export function Skeleton({ width, height, rounded, className = "", style, ...props }: SkeletonProps) {
  const styles: React.CSSProperties = {
    ...(width !== undefined ? { width } : {}),
    ...(height !== undefined ? { height } : {}),
    ...(rounded !== undefined ? { borderRadius: rounded } : {}),
    ...style,
  };

  return <div className={`skeleton-shimmer ${className}`} style={styles} {...props} />;
}

export function OrgDetailSkeleton() {
  return (
    <div>
      <div className="topline">
        <div className="org-id">
          <Skeleton width={60} height={60} rounded="50%" />
          <div>
            <Skeleton width={220} height={28} style={{ marginBottom: 8 }} />
            <Skeleton width={260} height={14} />
          </div>
        </div>
      </div>
      <div className="page-tabs" style={{ marginBottom: 20 }}>
        {[1, 2, 3, 4].map((i) => <Skeleton key={i} width={108} height={38} rounded={19} style={{ flexShrink: 0 }} />)}
      </div>
      <Skeleton height={320} rounded={20} />
    </div>
  );
}

export function MinutesSkeleton() {
  return (
    <div className="col" style={{ gap: 32 }} aria-busy="true">
      {[1, 2, 3].map((i) => (
        <div key={i}>
          <Skeleton width={180} height={22} style={{ marginBottom: 16 }} />
          <Skeleton width="100%" height={16} style={{ marginBottom: 9 }} />
          <Skeleton width="85%" height={16} />
        </div>
      ))}
    </div>
  );
}

export function RoomSkeleton() {
  return (
    <div className="room room-live" aria-busy="true">
      <div className="roombar"><Skeleton width={240} height={22} /></div>
      <div className="room-body">
        <div className="stage" style={{ padding: 24 }}><Skeleton width="100%" height="100%" rounded={14} /></div>
        <div className="splitter mobile-room-pane-hide" />
        <div className="side-pane mobile-room-pane-hide" style={{ padding: 24, gap: 16 }}>
          {[1, 2, 3, 4].map((i) => <Skeleton key={i} width="100%" height={56} rounded={16} />)}
        </div>
      </div>
    </div>
  );
}
