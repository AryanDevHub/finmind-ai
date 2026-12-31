/** Accessible loading fallback shown while lazy-loaded route chunks stream in. */
export function RouteFallback({ label = "Loading workspace" }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label={label}
      className="space-y-4 py-4"
    >
      <div className="skeleton h-8 w-56" />
      <div className="grid gap-4 md:grid-cols-3">
        <div className="skeleton h-28" />
        <div className="skeleton h-28" />
        <div className="skeleton h-28" />
      </div>
      <div className="skeleton h-64 w-full" />
      <span className="sr-only">{label}…</span>
    </div>
  );
}
