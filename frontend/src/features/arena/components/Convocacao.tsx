import { useMemo, useState } from "react";
import { useResource } from "../../../shared/lib/useResource";
import { modelosApi, type ModeloLocal } from "../../../shared/lib/modelos";
import { json } from "../../../shared/lib/http";
import {
  ActionButton,
  ActionLink,
  JudgeIcon,
  KeyIcon,
  Skeleton,
  StatusBadge,
} from "../../../shared/ui";
import { useT } from "../../../shared/i18n";
import type { AssentoDoJuri } from "../api";

/**
 * Quem senta no júri — e a única tela onde a escolha do modelo é livre.
 *
 * ## Por que aqui, e não na Arena
 *
 * Os dois modelos da Arena vêm de `models.yaml`: `/api/chat` só aceita as chaves
 * configuradas, e trocá-las passa pelo seletor de assentos. A Arena existe para
 * prever os dois candidatos do estudo, não para ser playground.
 *
 * O júri é o oposto: `/api/jury` aceita `provider` + `model` arbitrários, porque
 * um jurado não é candidato e não precisa entrar em `models.yaml`. Então é aqui
 * que escolher modelo faz sentido.
 *
 * ## A família vem da FONTE, e a lei fica no servidor
 *
 * Modelo local traz o `family` que o Ollama declarou; provedor remoto traz a
 * família da tabela. Esta tela **mostra** a família e não julga o painel — quem
 * julga é `painel_se_sustenta`, no servidor, e o veredito volta no primeiro
 * evento do stream. Reimplementar a lei em TypeScript daria duas leis, e a que
 * divergisse seria a que ninguém testa.
 */

type ProvedorConfigurado = {
  provider: string;
  label: string;
  configured: boolean;
};

type ProvedorDoCatalogo = {
  provider: string;
  label: string;
  family: string | null;
  can_be_juror: boolean;
};

const nomeCanonico = (nome: string) => nome.replace(/:latest$/, "");

export function Convocacao({
  aoConvocar,
  ocupado,
  temPar,
  candidatos,
  embutida = false,
}: {
  aoConvocar: (jurados: AssentoDoJuri[], candidatos: AssentoDoJuri[]) => void;
  ocupado: boolean;
  temPar: boolean;
  /** Dentro do diálogo, o título e a borda já pertencem ao contêiner. */
  embutida?: boolean;
  /**
   * Os dois modelos sendo julgados, pelo nome com que o Ollama os conhece.
   *
   * A FAMÍLIA deles é resolvida aqui e não na página, porque é aqui que a lista
   * de modelos locais já está carregada. `/api/models` devolve só
   * `key/label/ollama_name` — sem família —, e buscá-la na página exigiria uma
   * segunda cópia da mesma requisição.
   */
  candidatos: { label: string; ollama_name: string }[];
}) {
  const t = useT();
  const recurso = useResource(
    () =>
      Promise.all([
        modelosApi.instalados(),
        json<ProvedorConfigurado[]>("/api/credentials"),
        json<{ providers: ProvedorDoCatalogo[] }>("/api/credentials/catalog"),
        // O FOUNDRY TEM SLOTS PROPRIOS, e por isso nao aparece em
        // `/api/credentials`: aquela lista sai de `delphi.backends.PROVIDERS`,
        // que tem tres entradas. Sem estas chamadas, os deployments da PoC
        // estariam configurados na tela de Judge e invisiveis justamente aqui.
        json<{ configured: boolean; model: string }>(
          "/api/credentials/foundry"
        ),
        json<{ configured: boolean; model: string | null }>(
          "/api/credentials/compat"
        ),
      ]),
    []
  );
  const [escolhidos, setEscolhidos] = useState<Record<string, AssentoDoJuri>>(
    {}
  );

  const disponiveis = useMemo(() => {
    if (recurso.status !== "ready") return [];
    const [locais, credenciais, catalogo, foundry, compat] = recurso.data;
    const porNome = new Map(catalogo.providers.map((p) => [p.provider, p]));

    // Remotos que TÊM credencial e podem ser jurados. Oferecer um provedor sem
    // chave produziria um 422 no clique — e a mensagem falaria de variável de
    // ambiente, o que não é o que a pessoa acabou de fazer.
    const remotos = credenciais
      .filter((c) => c.configured && porNome.get(c.provider)?.can_be_juror)
      .map((c) => ({
        chave: c.provider,
        rotulo: c.label,
        familia: porNome.get(c.provider)?.family ?? null,
        assento: { provider: c.provider } as AssentoDoJuri,
        local: false,
      }));

    // O Foundry entra pelo slot dele. A FAMILIA vem do catalogo, e la ela e
    // `anthropic`: ele e um deployment de Claude, entao o chip mostra
    // "anthropic" e o servidor recusa o painel se a Claude API estiver sentada
    // ao lado — o mesmo modelo contado duas vezes.
    const doFoundry = foundry.configured
      ? [
          {
            chave: "foundry",
            rotulo: porNome.get("foundry")?.label ?? "Foundry",
            familia: porNome.get("foundry")?.family ?? null,
            assento: { provider: "foundry" } as AssentoDoJuri,
            local: false,
          },
        ]
      : [];

    const doCompat = compat.configured
      ? [
          {
            chave: "foundry-openai",
            rotulo:
              porNome.get("foundry-openai")?.label ??
              "OpenAI via Microsoft Foundry",
            familia: porNome.get("foundry-openai")?.family ?? null,
            assento: {
              provider: "foundry-openai",
              model: compat.model,
            } as AssentoDoJuri,
            local: false,
          },
        ]
      : [];

    // Locais: TODOS, mesmo sem `.gguf` resolvido. Um jurado não entra no
    // estudo — ele só precisa responder —, então a exigência de arquivo que
    // vale para candidato não vale aqui.
    const daMaquina = locais.map((m: ModeloLocal) => ({
      chave: `ollama:${m.name}`,
      rotulo: m.name,
      familia: m.family,
      assento: {
        provider: "ollama",
        model: m.name,
        family: m.family,
      } as AssentoDoJuri,
      local: true,
    }));

    return [...remotos, ...doFoundry, ...doCompat, ...daMaquina];
  }, [recurso]);

  /*
    A FAMÍLIA DO CANDIDATO ENTRA NA LEI, e quando ela falta a tela diz.

    Um jurado da família de um candidato mede afinidade com o próprio treino
    junto com qualidade, e o relatório não tem como descontar isso depois. Mas
    `familia = null` faz o servidor PULAR essa checagem — silenciosamente
    permissivo. Então quando o candidato não é encontrado na lista local, a tela
    avisa que a lei não pôde ser verificada, em vez de deixar passar calada.
  */
  const assentosDosCandidatos = useMemo(() => {
    if (recurso.status !== "ready") return [];
    const [locais] = recurso.data;
    const porNome = new Map(
      locais.map((m: ModeloLocal) => [nomeCanonico(m.name), m.family])
    );
    return candidatos.map((c) => ({
      provider: "ollama",
      model: c.ollama_name,
      family: porNome.get(nomeCanonico(c.ollama_name)) ?? null,
    })) satisfies AssentoDoJuri[];
  }, [recurso, candidatos]);

  const candidatoSemFamilia = assentosDosCandidatos.some((c) => !c.family);
  const familiasDosCandidatos = new Set(
    assentosDosCandidatos.map((c) => c.family).filter(Boolean)
  );

  if (recurso.status === "loading") {
    return <Skeleton className="h-24 rounded-2xl" />;
  }
  if (recurso.status === "error") {
    return <p className="text-sm text-invalid-fg">{recurso.error.message}</p>;
  }

  const lista = Object.values(escolhidos);

  return (
    <div
      className={
        embutida
          ? "space-y-3"
          : "space-y-3 rounded-2xl border border-default bg-card px-4 py-3.5"
      }
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        {!embutida && (
          <h3 className="text-sm font-semibold text-primary">
            {t.juri.escolherJurados}
          </h3>
        )}
        <span className="text-2xs text-tertiary">
          {t.juri.assentos}: {lista.length}
        </span>
      </div>

      {disponiveis.length === 0 ? (
        <div className="space-y-2">
          <p className="max-w-[62ch] text-sm leading-relaxed text-secondary">
            {t.juri.semJuradosDica}
          </p>
          <ActionLink
            to="/config/judge"
            variant="outline"
            size="sm"
            icon={<KeyIcon size={14} />}
          >
            {t.config.juiz}
          </ActionLink>
        </div>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {disponiveis.map((d) => {
            const ativo = escolhidos[d.chave] !== undefined;
            const mesmaFamiliaDoCandidato = Boolean(
              d.familia && familiasDosCandidatos.has(d.familia)
            );
            return (
              <button
                key={d.chave}
                type="button"
                aria-pressed={ativo}
                disabled={ocupado || mesmaFamiliaDoCandidato}
                title={
                  mesmaFamiliaDoCandidato
                    ? t.juri.juradoDaFamiliaDoCandidato(d.familia ?? "")
                    : undefined
                }
                onClick={() =>
                  setEscolhidos((atual) => {
                    const copia = { ...atual };
                    if (ativo) delete copia[d.chave];
                    else copia[d.chave] = d.assento;
                    return copia;
                  })
                }
                className={`inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs transition-colors duration-200 disabled:opacity-40 ${
                  ativo
                    ? "border-strong bg-inverse text-inverse"
                    : "border-default bg-page text-primary hover:bg-raised"
                }`}
              >
                <span className="mono truncate">{d.rotulo}</span>
                {/*
                  A família aparece no botão, e não num `title`.

                  Ela é o dado que decide se o painel se sustenta — pôr num
                  tooltip obrigaria a passar o mouse em cada assento para
                  descobrir se a escolha faz sentido, e no toque não há hover.
                */}
                <span
                  className={ativo ? "text-inverse-muted" : "text-tertiary"}
                >
                  {d.familia ?? t.juri.familiaDesconhecida}
                </span>
              </button>
            );
          })}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <ActionButton
          size="md"
          icon={<JudgeIcon size={15} />}
          disabled={lista.length === 0 || ocupado || !temPar}
          loading={ocupado}
          onClick={() => aoConvocar(lista, assentosDosCandidatos)}
          title={t.juri.convocarDica}
        >
          {t.juri.convocar}
        </ActionButton>

        {lista.length > 0 && (
          <span className="text-xs tabular-nums text-secondary">
            {t.juri.chamadas(lista.length * 2)}
          </span>
        )}

        {!temPar && (
          <span className="text-xs text-secondary">{t.juri.precisaDePar}</span>
        )}
        {temPar && lista.length === 1 && (
          <StatusBadge status="degradado" size="sm">
            {t.juri.naoEPainel}
          </StatusBadge>
        )}
      </div>

      {disponiveis.some(
        (d) => d.familia && familiasDosCandidatos.has(d.familia)
      ) && (
        <p className="max-w-[70ch] text-2xs leading-relaxed text-secondary">
          {t.juri.familiasDosCandidatosDesabilitadas}
        </p>
      )}

      {candidatoSemFamilia && (
        <p className="max-w-[70ch] text-2xs leading-relaxed text-degraded-fg">
          {t.juri.candidatoSemFamilia}
        </p>
      )}
    </div>
  );
}

export default Convocacao;
