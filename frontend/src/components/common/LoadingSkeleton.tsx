/** Placeholder shown while a page's code is loading. Mirrors the header-plus-grid shape most pages share. */
export function LoadingSkeleton() {
  return (
    <div className="shell min-h-dvh py-12" role="status" aria-label="Loading">
      <div className="skeleton h-10 w-56" />
      <div className="skeleton mt-4 h-4 w-72 max-w-full" />
      <ProductGridSkeleton />
    </div>
  );
}
export function ProductGridSkeleton({ count = 8 }: { count?: number }) {
  return (
    <div className="mt-10 grid grid-cols-2 gap-x-3 gap-y-9 md:grid-cols-3 lg:gap-x-5 xl:grid-cols-4" aria-hidden>
      {Array.from({ length: count }, (_, i) => (
        <div key={i}>
          <div className="skeleton aspect-[3/4]" />
          <div className="skeleton mt-3 h-3.5 w-3/4" />
          <div className="skeleton mt-2 h-3.5 w-1/4" />
        </div>
      ))}
    </div>
  );
}
