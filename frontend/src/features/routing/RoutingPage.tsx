import { useNavigate } from "react-router-dom";
import { listarRuns } from "../../shared/lib/runs";
import { useResource } from "../../shared/lib/useResource";
import { contagem, dataHora } from "../../shared/lib/format";
import {
  ActionButton,
  ChevronRightIcon,
  DataCard,
  ErrorState,
  PageContainer,
  PageHeader,
  Secao,
  Skeleton,
  StatusBadge,
} from "../../shared/ui";

/**
 * Roteamento — a lista.
 *
 * A feature existia no backend (`delphi label`, `remote`, `route`) e nunca
 * teve tela. Quem rodava os três comandos ficava com um `deferral.json` no
 * disco e nenhum lugar para lê-lo.
 */
function Comando({ children }: { children: string }) {
  return (
    <code className="block select-all overflow-x-auto whitespace-nowrap rounded-md bg-sunken px-2.5 py-1.5 font-mono text-xs text-primary">
      {children}
    </code>
  );
}

/**
 * Os três comandos, e o que cada um faz.
 *
 * **A ordem é informação, e ela estava perdida.** Os três eram `inline-block`
 * soltos num contêiner centrado: cabiam dois na primeira linha e um na
 * segunda, o que lê como "eis três atalhos" em vez de "faça nesta ordem".
 * `label` sem `remote` não produz nada, e `route` sem os dois anteriores falha.
 *
 * O custo aparece porque é o que decide se a pessoa roda hoje: dois deles
 * chamam o modelo remoto, e o `--help` da CLI diz "custa dinheiro" sem que a
 * tela dissesse.
 */
const PASSOS = [
  {
    comando: "delphi label --run runs/<id> --profile <perfil>",
    faz: "Labels, message by message, whether the local model already handles it alone.",
    custa: true,
  },
  {
    comando: "delphi remote --run runs/<id> --profile <perfil>",
    faz: "Generates the answers from the remote target, so there is something to compare against.",
    custa: true,
  },
  {
    comando: "delphi route --run runs/<id> --profile <perfil>",
    faz: "Sweeps the escalation budget and writes the curve. Reads the disk only.",
    custa: false,
  },
];

export function RoutingPage() {
  const navegar = useNavigate();
  const recurso = useResource(() => listarRuns(), []);

  const cabecalho = (
    <PageHeader
      eyebrow="Study"
      title="Routing"
      description="Is it worth sending only the messages that need it to the remote model? And — more interesting for a study — does data augmentation change how routable the model is? A better model escalates less, and that turns into money."
    />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="wide">
        {cabecalho}
        <Skeleton className="h-40 rounded-lg" />
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="wide">
        {cabecalho}
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  const comCurva = recurso.data.filter((r) => r.has_deferral);
  const semCurva = recurso.data.filter((r) => !r.has_deferral);

  return (
    <PageContainer maxWidth="wide">
      {cabecalho}

      {comCurva.length === 0 ? (
        /*
          Sem cartão em volta.

          Era um `DataCard` de borda inteira contendo um `EmptyState`
          centrado: um retângulo de 450px de altura cujo conteúdo era três
          linhas de comando. Vazio não precisa de moldura — precisa de
          instrução, e instrução se lê alinhada à esquerda.
        */
        <Secao
          titulo="No curve yet"
          descricao="The curve is a measurement over a frozen run, and it comes out of three commands — each reads what the previous one wrote. If what you want is to SEE the router decide, that happens in Relay, turn by turn."
          acao={
            <ActionButton
              variant="outline"
              size="sm"
              iconAfter={<ChevronRightIcon size={14} />}
              onClick={() => navegar("/relay")}
            >
              Open Relay
            </ActionButton>
          }
        >
          {/*
            O ATALHO VEM ANTES DOS COMANDOS, e a ordem é a resposta a uma
            queixa: esta tela abria com três linhas de terminal, e a pessoa que
            só queria ver o roteamento funcionando não tinha para onde clicar.

            Relay não substitui os comandos — ele responde outra pergunta. Aqui
            se mede a curva inteira sobre um run congelado; lá se vê a decisão
            de UMA mensagem. Quem vai publicar precisa das duas.
          */}
          <ol className="space-y-3">
            {PASSOS.map((p, i) => (
              <li key={p.comando} className="flex min-w-0 items-start gap-3">
                <span
                  className="mt-0.5 grid h-6 w-6 flex-none place-items-center rounded-md bg-sunken text-2xs font-bold tabular-nums text-secondary"
                  aria-hidden="true"
                >
                  {i + 1}
                </span>
                <div className="min-w-0 flex-1 space-y-1">
                  <Comando>{p.comando}</Comando>
                  <p className="text-xs text-secondary">
                    {p.faz}
                    {p.custa && (
                      <span className="text-degraded-fg"> Calls the API.</span>
                    )}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </Secao>
      ) : (
        <div className="anim-stagger space-y-4">
          {comCurva.map((r) => (
            <DataCard key={r.run_id} padding="lg" hoverable>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 space-y-2">
                  <h3 className="truncate text-lg font-semibold text-primary">
                    {r.run_id.split("--")[1] ?? r.run_id}
                  </h3>
                  <p className="mono text-2xs text-secondary">{r.run_id}</p>
                  <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-secondary">
                    <span>{dataHora(r.created_at)}</span>
                    <span className="tabular">
                      {contagem(r.counts.decisions)} decisions on disk
                    </span>
                  </p>
                </div>
                <ActionButton
                  variant="outline"
                  size="sm"
                  iconAfter={<ChevronRightIcon size={14} />}
                  onClick={() =>
                    navegar(`/routing/${encodeURIComponent(r.run_id)}`)
                  }
                >
                  Open curve
                </ActionButton>
              </div>
            </DataCard>
          ))}
        </div>
      )}

      {semCurva.length > 0 && comCurva.length > 0 && (
        <p className="text-xs text-secondary">
          {contagem(semCurva.length)} run{semCurva.length === 1 ? "" : "s"} with
          no curve.{" "}
          <StatusBadge status="inconclusivo" size="sm">
            run label · remote · route
          </StatusBadge>
        </p>
      )}
    </PageContainer>
  );
}

export default RoutingPage;
