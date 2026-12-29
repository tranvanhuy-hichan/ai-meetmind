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

export function StatCardsSkeleton() {
  return (
    <div className="stats">
      {[1, 2, 3, 4].map((i) => (
        <div className="stat skeleton-card" key={i}>
          <Skeleton className="icon-tile" />
          <div>
            <Skeleton width={44} height={24} style={{ marginBottom: 6 }} />
            <Skeleton width={84} height={14} />
          </div>
        </div>
      ))}
    </div>
  );
}

export function MeetingTableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="mt-row skeleton-card">
          <Skeleton className="icon-tile" />
          <span className="mt-main">
            <Skeleton width="55%" height={16} style={{ marginBottom: 7 }} />
            <Skeleton width="35%" height={13} />
          </span>
          <span className="mt-status"><Skeleton width={96} height={26} rounded={13} /></span>
          <span className="mt-role"><Skeleton width={74} height={24} rounded={12} /></span>
          <span className="mt-time"><Skeleton width={116} height={14} /></span>
        </div>
      ))}
    </div>
  );
}

export function OrgGridSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div className="org-grid">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="org-card skeleton-card">
          <div className="org-card-head">
            <Skeleton className="icon-tile" />
            <div className="grow">
              <Skeleton width="60%" height={17} style={{ marginBottom: 7 }} />
              <Skeleton width="40%" height={13} />
            </div>
          </div>
          <div className="org-card-foot"><Skeleton width="70%" height={18} /></div>
        </div>
      ))}
    </div>
  );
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
      <section className="card"><MeetingTableSkeleton rows={4} /></section>
    </div>
  );
}

export function MinutesSkeleton() {
  return (
    <div className="split">
      <div>
        {[1, 2, 3].map((i) => (
          <div className="card min-section" key={i}>
            <Skeleton width={180} height={22} style={{ marginBottom: 18 }} />
            <Skeleton width="100%" height={16} style={{ marginBottom: 9 }} />
            <Skeleton width="85%" height={16} />
          </div>
        ))}
      </div>
      <div className="card min-section">
        <Skeleton width={140} height={22} style={{ marginBottom: 18 }} />
        <Skeleton width="100%" height={30} style={{ marginBottom: 10 }} />
        <Skeleton width="100%" height={30} />
      </div>
    </div>
  );
}

export function RoomSkeleton() {
  return (
    <div className="room" aria-busy="true">
      <div className="roomhead"><Skeleton width={240} height={24} /></div>
      <div className="room-body">
        <div className="stage" style={{ padding: 24 }}><Skeleton width="100%" height="100%" rounded={14} /></div>
        <div className="splitter mobile-room-pane-hide" />
        <div className="side-pane mobile-room-pane-hide" style={{ padding: 24, gap: 16 }}>
          {[1, 2, 3, 4].map((i) => <Skeleton key={i} width="100%" height={56} rounded={16} />)}
        </div>
      </div>
      <div className="controls"><Skeleton width="100%" height={62} rounded={14} /></div>
    </div>
  );
}
