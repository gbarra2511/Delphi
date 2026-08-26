import { useCallback, useState } from "react";
import { toast } from "sonner";
import { credentialsApi, type Provedor } from "./api";
import { useResource } from "../../shared/lib/useResource";
import {
  ActionButton,
  CheckIcon,
  DataCard,
  ErrorState,
  PageContainer,
  PageHeader,
  Secao,
  Skeleton,
  StatusBadge,
  TrashIcon,
} from "../../shared/ui";

/**
 * As chaves de API, configuráveis por aqui.
 *
 * ## Por que esta tela existe
 *
 * Sem chave de juiz, `judge` não roda, `analyze` não tem verdito para cortar, a
 * curva de deferimento não existe e o roteamento não tem alvo remoto — ou seja,
 * quatro das sete telas ficam decorativas. A única saída era `export` num shell
 * e reiniciar o servidor, o que significa que a plataforma não podia ser
 * configurada por quem a estava usando.
 *
 * ## O que a tela NUNCA mostra
 *
 * O valor da chave. Nenhuma rota devolve — o tipo `Provedor` não tem campo para
 * isso. O campo de texto é `type="password"`, esvazia depois de salvar, e não é
 * repopulado ao recarregar: não há de onde repopular. Se a pessoa esquecer qual
 * chave está lá, a resposta certa é colar outra, não a plataforma guardar um
 * espelho para exibir.
 *
 * ## A origem é informação, não detalhe
 *
 * `shell` e `file` mudam o que o botão de apagar consegue fazer. Chave exportada
 * no ambiente antes de o servidor subir não é nossa para remover, e um botão que
 * diz "apagado" e não apaga é pior que um botão desabilitado com o motivo
 * escrito.
 */

function Linha({
  p,
  aoAtualizar,
}: {
  p: Provedor;
  aoAtualizar: (lista: Provedor[]) => void;
}) {
  const [chave, setChave] = useState("");
  const [persistir, setPersistir] = useState(true);
  const [salvando, setSalvando] = useState(false);

  const doShell = p.source === "shell";

  async function salvar() {
    if (!chave.trim() || salvando) return;
    setSalvando(true);
    try {
      aoAtualizar(await credentialsApi.salvar(p.provider, chave, persistir));
      // Esvazia SEMPRE, inclusive em caso de sucesso. Deixar a chave no campo
      // a mantém visível no DOM e numa captura de tela, sem ganho nenhum: ela
      // já está aplicada, e reenviar a mesma chave não faz nada.
      setChave("");
      toast.success(`${p.label} key applied.`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  async function remover() {
    try {
      aoAtualizar(await credentialsApi.remover(p.provider));
    } catch (err) {
      toast.error((err as Error).message);
    }
  }

  return (
    <DataCard padding="md" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          <h3 className="text-base font-semibold text-primary">{p.label}</h3>
          {p.configured ? (
            <StatusBadge
              status={doShell ? "dado" : "decisivo"}
              size="sm"
              title={
                doShell
                  ? "Exported in the shell before the server started. This screen cannot remove it."
                  : "Saved on this machine, in ~/.delphi/credentials.json (0600)."
              }
            >
              {doShell ? "from the shell" : "saved"}
            </StatusBadge>
          ) : (
            <StatusBadge status="inconclusivo" size="sm">
              not configured
            </StatusBadge>
          )}
        </div>
        <code className="mono shrink-0 text-2xs text-tertiary">{p.env}</code>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {/*
          `type="password"` e `autoComplete="off"`: sem o segundo, o navegador
          oferece salvar a chave no gerenciador de senhas dele, e a partir daí
          existe uma terceira cópia que ninguém controla.
        */}
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={chave}
          onChange={(e) => setChave(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void salvar();
          }}
          placeholder={p.configured ? "Replace the key…" : "Paste the key…"}
          aria-label={`${p.label} API key`}
          className="min-w-0 flex-1 rounded-lg border border-default bg-page px-3 py-2 font-mono text-sm text-primary placeholder:text-tertiary"
        />
        <ActionButton
          size="md"
          icon={<CheckIcon size={15} />}
          disabled={!chave.trim() || salvando}
          onClick={() => void salvar()}
        >
          Apply
        </ActionButton>
        {p.configured && !doShell && (
          <ActionButton
            variant="danger"
            size="md"
            icon={<TrashIcon size={15} />}
            onClick={() => void remover()}
          >
            Remove
          </ActionButton>
        )}
      </div>

      <label className="flex w-fit cursor-pointer items-center gap-2 text-xs text-secondary">
        <input
          type="checkbox"
          checked={persistir}
          onChange={(e) => setPersistir(e.target.checked)}
          className="h-4 w-4 rounded border-default"
        />
        Keep it on this machine for the next boot
      </label>
    </DataCard>
  );
}

export function CredentialsPage() {
  const recurso = useResource(() => credentialsApi.list(), []);
  const [lista, setLista] = useState<Provedor[] | null>(null);

  const atualizar = useCallback((nova: Provedor[]) => setLista(nova), []);

  const cabecalho = (
    <PageHeader
      title="API keys"
      description="The judge and the remote routing target need a key. Without one, judging, analysis and the deferral curve have nothing to run against."
    />
  );

  if (recurso.status === "loading") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <div className="space-y-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-40 rounded-2xl" />
          ))}
        </div>
      </PageContainer>
    );
  }
  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="prose">
        {cabecalho}
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  const provedores = lista ?? recurso.data;

  return (
    <PageContainer maxWidth="prose">
      {cabecalho}

      <Secao
        titulo="Providers"
        descricao="Three distinct families, and that is the point: jurors whose errors correlate are one juror counted three times."
      >
        <div className="space-y-3">
          {provedores.map((p) => (
            <Linha key={p.provider} p={p} aoAtualizar={atualizar} />
          ))}
        </div>
      </Secao>

      {/*
        A RESSALVA VEM DEPOIS, e é honesta sobre o que mudou.

        A regra do projeto era que credencial não atravessa a API. Ela mudou
        para esta tela existir, e quem usa merece saber exatamente o que passou
        a ser verdade — em vez de descobrir lendo o código.
      */}
      <Secao titulo="What happens to the key">
        <ul className="max-w-[70ch] space-y-2 text-sm leading-relaxed text-secondary">
          <li>
            It is applied to the running server immediately — no restart. Every
            code path reads the environment, so judging and routing see it at
            once.
          </li>
          <li>
            <strong className="font-semibold text-primary">
              It never comes back out.
            </strong>{" "}
            No route returns the value: this screen only ever learns whether a
            key is present and where it came from.
          </li>
          <li>
            With the checkbox on, it is written to{" "}
            <code className="mono text-xs">~/.delphi/credentials.json</code>{" "}
            with permission <code className="mono text-xs">0600</code> — outside
            the repository, so no <code className="mono text-xs">git add</code>{" "}
            can ever publish it.
          </li>
          <li>
            A key exported in your shell wins over the saved one, and shows as{" "}
            <em>from the shell</em>. A study that needs a specific key must not
            be silently switched to something saved weeks ago.
          </li>
        </ul>
      </Secao>
    </PageContainer>
  );
}

export default CredentialsPage;
