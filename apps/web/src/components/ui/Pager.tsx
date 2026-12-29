import { IconChevronLeft, IconChevronRight } from "@/components/ui/Icons";

interface Props {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
}

/** Previous, where you are, next. Hidden when everything fits on one page. */
export function Pager({ page, pageSize, total, onPage }: Props) {
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  if (pageCount === 1 && page === 1) return null;
  return (
    <nav className="pager" aria-label="Phân trang">
      <button className="btn icon-only" aria-label="Trang trước" disabled={page <= 1} onClick={() => onPage(Math.min(page - 1, pageCount))}><IconChevronLeft /></button>
      <span className="num">Trang {page} / {pageCount}</span>
      <button className="btn icon-only" aria-label="Trang sau" disabled={page >= pageCount} onClick={() => onPage(page + 1)}><IconChevronRight /></button>
    </nav>
  );
}
