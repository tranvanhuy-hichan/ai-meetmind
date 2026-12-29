"use client";

import Link from "next/link";
import { avatarClass, IconArrowLeft, initials } from "@/components/ui/Icons";
import type { User } from "@/lib/types";

interface Props {
  user: User | null;
  backHref?: string;
  backLabel?: string;
  children?: React.ReactNode;
}

/** Header of the full-screen pages: the meeting room and its minutes. */
export function AppBar({ user, backHref = "/", backLabel = "Trang chủ", children }: Props) {
  return (
    <header className="roomhead">
      <Link href={backHref} className="btn sm back" aria-label={backLabel}>
        <IconArrowLeft />
        <span className="back-label">{backLabel}</span>
      </Link>
      {children}
      {user && (
        <span className={`avatar ${avatarClass(user.name)}`} title={`${user.name} · ${user.email}`}>
          {initials(user.name)}
        </span>
      )}
    </header>
  );
}
