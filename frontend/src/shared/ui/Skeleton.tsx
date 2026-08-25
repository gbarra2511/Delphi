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

/** Bloco de texto: linhas de larguras diferentes, como parágrafo real. */
export function SkeletonText({ lines = 3 }: { lines?: number }) {
  const larguras = ["w-full", "w-11/12", "w-4/5", "w-10/12", "w-3/5"];
  return (
    <div className="space-y-2" aria-hidden="true">
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} className={`h-4 ${larguras[i % larguras.length]}`} />
      ))}
    </div>
  );
}

/** A forma de um KPI: rótulo curto em cima, número grande embaixo. */
export function SkeletonMetric() {
  return (
    <div className="space-y-2" aria-hidden="true">
      <Skeleton className="h-3 w-24" />
      <Skeleton className="h-8 w-32" />
      <Skeleton className="h-3 w-40" />
    </div>
  );
}

export default Skeleton;
