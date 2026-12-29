import Link from "next/link";
import { avatarClass, IconArrowRight, IconUsers, IconVideo, initials } from "@/components/ui/Icons";
import { dateShort } from "@/lib/format";
import type { OrgRole, OrgSummary } from "@/lib/types";

export const ORG_ROLE_LABEL: Record<OrgRole, string> = { owner: "Chủ sở hữu", admin: "Quản trị viên", member: "Thành viên" };

export function OrgCard({ org, meetingCount }: { org: OrgSummary; meetingCount: number }) {
  return (
    <Link href={`/orgs/${org.id}`} className="org-card">
      <div className="org-card-head">
        <span className={`icon-tile ${avatarClass(org.name)}`}><strong>{initials(org.name)}</strong></span>
        <div className="grow">
          <b className="truncate">{org.name}</b>
          <span className="muted small">Tạo ngày {dateShort(org.created_at)}</span>
        </div>
        <span className={`tag ${org.role === "member" ? "" : "accent"}`}>{ORG_ROLE_LABEL[org.role]}</span>
      </div>
      <div className="org-card-foot">
        <span><IconUsers size={16} />{org.member_count} thành viên</span>
        <span><IconVideo size={16} />{meetingCount} phiên</span>
        <span className="go">Mở<IconArrowRight size={15} /></span>
      </div>
    </Link>
  );
}
