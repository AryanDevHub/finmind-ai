export function Logo({
  collapsed = false,
  showSubtitle = true,
}: {
  collapsed?: boolean;
  showSubtitle?: boolean;
}) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="grid h-9 w-9 shrink-0 place-items-center overflow-hidden rounded-xl border border-border bg-white p-0.5 shadow-sm">
        <img src="/logo.png" alt="FinMind AI" className="h-full w-full object-contain" />
      </span>
      {!collapsed && (
        <div className="flex flex-col leading-none">
          <div className="flex items-center gap-1.5">
            <span className="text-[17px] font-extrabold tracking-tight text-ink-1">FinMind</span>
            <span className="relative inline-flex items-center justify-center rounded-md border border-emerald/70 bg-emerald/10 px-1.5 py-0.5 text-[11px] font-bold tracking-wide text-emerald">
              AI
              <svg
                viewBox="0 0 12 12"
                className="absolute -right-1 -top-1 h-2.5 w-2.5 text-emerald"
                fill="currentColor"
                aria-hidden
              >
                <path d="M6 0L7.4 4.6L12 6L7.4 7.4L6 12L4.6 7.4L0 6L4.6 4.6Z" />
              </svg>
            </span>
          </div>
          {showSubtitle && (
            <span className="mt-1 hidden text-[9px] font-semibold uppercase tracking-[0.16em] text-ink-3 sm:block">
              Real-Time Financial Intelligence
            </span>
          )}
        </div>
      )}
    </div>
  );
}
