/**
 * Skeleton — animação canônica `wave` (1.5s).
 *
 * A regra que importa: o skeleton reproduz a CAIXA REAL que vai ocupar aquele
 * espaço (mesma altura, mesmo raio). Skeleton genérico só troca uma espera por
 * um salto de layout.
 */
export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton-wave rounded ${className}`.trim()} />;
}

/** Espera do boot: cabeçalhos das colunas + a primeira troca. */
export function ArenaSkeleton({ columns = 2 }: { columns?: number }) {
  return (
    <div className="px-4 sm:px-6 lg:px-8 space-y-6" aria-hidden="true">
      <div
        className="grid gap-4 sm:gap-6 py-3"
        style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
      >
        {Array.from({ length: columns }).map((_, i) => (
          <div key={i} className="flex items-center gap-2">
            <Skeleton className="h-2 w-2 rounded-full" />
            <Skeleton className="h-4 w-32" />
          </div>
        ))}
      </div>
      <Skeleton className="h-16 rounded-lg" />
      <div
        className="grid gap-4 sm:gap-6"
        style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
      >
        {Array.from({ length: columns }).map((_, i) => (
          <div key={i} className="space-y-2">
            <Skeleton className="h-5 w-full" />
            <Skeleton className="h-5 w-11/12" />
            <Skeleton className="h-5 w-4/5" />
          </div>
        ))}
      </div>
    </div>
  );
}

export default Skeleton;
