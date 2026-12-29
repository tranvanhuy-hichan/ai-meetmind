"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { OrgDialog } from "@/components/ui/dialogs";
import {
  avatarClass,
  IconBuilding,
  IconChevronDown,
  IconHome,
  IconLogout,
  IconMeetMark,
  IconPlus,
  IconTasks,
  IconUser,
  IconVideo,
  initials,
} from "@/components/ui/Icons";
import { JoinCodeForm } from "@/features/meetings/components/JoinCodeForm";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";

type OpenMenu = "orgs" | "user" | null;

interface Props {
  user: User | null;
  onLogout: () => void;
  children: React.ReactNode;
}

function navClass(isActive: boolean): string {
  return isActive ? "nav-item active" : "nav-item";
}

/** Top bar (bottom bar on phones) around a full-width page. */
export function Shell({ user, onLogout, children }: Props) {
  const path = usePathname();
  const router = useRouter();
  const { orgs, loadingOrgs, refreshOrgs } = useAuth();
  const [menu, setMenu] = useState<OpenMenu>(null);
  const [isAddingOrg, setIsAddingOrg] = useState(false);

  useEffect(() => {
    const closeOutside = (e: MouseEvent) => {
      const target = e.target as Element;
      if (!target.closest("[data-menu]")) setMenu(null);
    };
    const closeOnEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenu(null);
    };
    document.addEventListener("mousedown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);

  useEffect(() => setMenu(null), [path]);

  const toggle = (name: OpenMenu) => setMenu((current) => (current === name ? null : name));
  const inOrg = path.startsWith("/orgs");

  const links = (
    <>
      <Link href="/" className={navClass(path === "/")}><IconHome />Trang chủ</Link>
      <Link href="/meetings" className={navClass(path === "/meetings")}><IconVideo />Phiên họp</Link>
      <Link href="/tasks" className={navClass(path === "/tasks")}><IconTasks />Công việc</Link>
    </>
  );

  return (
    <div className="app">
      <header className="app-head">
        <Link href="/" className="brand"><IconMeetMark />MeetMind</Link>
        <nav className="app-nav" aria-label="Điều hướng chính">
          {links}
          <div className="menu-wrap" data-menu>
            <button className={navClass(inOrg)} aria-expanded={menu === "orgs"} onClick={() => toggle("orgs")}>
              <IconBuilding />Tổ chức<IconChevronDown size={14} />
            </button>
            {menu === "orgs" && (
              <div className="menu">
                {orgs.length === 0 && !loadingOrgs && <div className="menu-empty">Bạn chưa thuộc tổ chức nào.</div>}
                {orgs.map((o) => (
                  <Link key={o.id} href={`/orgs/${o.id}`} className={`menu-item ${path === `/orgs/${o.id}` ? "current" : ""}`}>
                    <span className={`avatar sm ${avatarClass(o.name)}`}>{initials(o.name)}</span>
                    <span className="truncate">{o.name}</span>
                  </Link>
                ))}
                <button className="menu-item add" onClick={() => { setMenu(null); setIsAddingOrg(true); }}>
                  <IconPlus />Thêm tổ chức
                </button>
              </div>
            )}
          </div>
        </nav>
        <div className="grow" />
        <div className="app-join"><JoinCodeForm compact /></div>
        <div className="menu-wrap" data-menu>
          {user ? (
            <button className="user-chip" aria-label="Tài khoản" aria-expanded={menu === "user"} onClick={() => toggle("user")}>
              <span className={`avatar ${avatarClass(user.name)}`}>{initials(user.name)}</span>
              <IconChevronDown size={14} />
            </button>
          ) : (
            <span className="user-chip"><span className="avatar skeleton-shimmer" /></span>
          )}
          {user && menu === "user" && (
            <div className="menu right">
              <div className="user-card">
                <span className={`avatar ${avatarClass(user.name)}`}>{initials(user.name)}</span>
                <div className="grow">
                  <b className="truncate">{user.name}</b>
                  <div className="muted small truncate">{user.email}</div>
                </div>
              </div>
              <button className="menu-item" onClick={onLogout}><IconLogout />Đăng xuất</button>
            </div>
          )}
        </div>
      </header>

      <main className="app-content page-fade-in">{children}</main>

      <nav className="bottom-nav" aria-label="Điều hướng trên điện thoại" data-menu>
        {links}
        <button className={navClass(inOrg)} aria-expanded={menu === "orgs"} onClick={() => toggle("orgs")}><IconBuilding />Tổ chức</button>
        <button className={navClass(false)} aria-expanded={menu === "user"} onClick={() => toggle("user")}><IconUser />Tài khoản</button>
      </nav>

      {isAddingOrg && (
        <OrgDialog
          onClose={() => setIsAddingOrg(false)}
          onDone={(o) => {
            setIsAddingOrg(false);
            refreshOrgs();
            router.push(`/orgs/${o.id}`);
          }}
        />
      )}
    </div>
  );
}
