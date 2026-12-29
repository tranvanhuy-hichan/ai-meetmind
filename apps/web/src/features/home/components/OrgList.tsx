import Link from "next/link";
import { avatarClass, IconChevronRight, initials } from "@/components/ui/Icons";
import { Skeleton } from "@/components/ui/Skeleton";
import { ORG_ROLE_LABEL } from "@/features/orgs/orgRole";
import type { OrgSummary } from "@/lib/types";

export function OrgList({ orgs }: { orgs: OrgSummary[] | null }) {
  if (orgs === null) return <Skeleton height={56} rounded={14} style={{ margin: 16 }} />;
  if (orgs.length === 0) return <p className="hm-blank">Tạo tổ chức để mời đồng nghiệp và lưu các phiên họp chung.</p>;
  return (
    <ul className="hm-orgs">
      {orgs.map((org) => (
        <li key={org.id}>
          <Link href={`/orgs/${org.id}`}>
            <span className={`icon-tile ${avatarClass(org.name)}`}><strong>{initials(org.name)}</strong></span>
            <span className="grow">
              <b className="truncate">{org.name}</b>
              <span className="muted small">{org.member_count} thành viên · {ORG_ROLE_LABEL[org.role]}</span>
            </span>
            <IconChevronRight />
          </Link>
        </li>
      ))}
    </ul>
  );
}
