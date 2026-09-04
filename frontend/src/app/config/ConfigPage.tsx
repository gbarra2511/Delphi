import { Link } from "react-router-dom";
import { Aparencia } from "./Aparencia";
import { carregarPanorama } from "../home/panorama";
import { useResource } from "../../shared/lib/useResource";
import { useT } from "../../shared/i18n";
import {
  ChevronRightIcon,
  DataCard,
  DiskIcon,
  ErrorState,
  JudgeIcon,
  KeyIcon,
  PageContainer,
  PageHeader,
  SettingsIcon,
  Skeleton,
  SlidersIcon,
  StatusBadge,
  ToolsIcon,
} from "../../shared/ui";

/**
 * O índice de configuração.
 *
 * Modelos, juiz, ferramentas e parâmetros eram quatro itens soltos na barra
 * lateral, no mesmo nível de Rodadas e Anotação — o que dizia que configurar e
 * estudar são a mesma categoria de trabalho. Não são: configuração é preparo,
 * acontece uma vez e raramente se revisita.
 *
 * Agrupá-los aqui tira quatro destinos do menu e dá a cada um o estado que ele
 * carrega, que é a informação que faltava: "Modelos" não dizia se havia
 * modelo, e "Ferramentas" não dizia quantas estavam ativas.
 */
export function ConfigPage() {
  const t = useT();
  const recurso = useResource(() => carregarPanorama(), []);

  if (recurso.status === "error") {
    return (
      <PageContainer maxWidth="prose">
        <PageHeader title={t.config.titulo} description={t.config.descricao} />
        <ErrorState error={recurso.error} retry={recurso.retry} />
      </PageContainer>
    );
  }

  const itens = [
    {
      /*
        AS CHAVES VEM PRIMEIRO, e a ordem e a dependencia.

        Sem chave de juiz nao ha veredito, sem veredito nao ha analise, e sem
        analise nao existe resultado. Modelos vem depois porque um modelo
        configurado sem juiz produz respostas que ninguem compara.
      */
      to: "/config/keys",
      icon: KeyIcon,
      titulo: t.config.chaves,
      texto: t.config.chavesTexto,
      estado:
        recurso.status === "ready"
          ? recurso.data.juiz.disponivel
            ? { status: "dado" as const, texto: recurso.data.juiz.rotulo }
            : { status: "invalido" as const, texto: t.config.semChave }
          : null,
    },
    {
      /*
        Modelos SAIU de `/config/models` e virou `/models`, e o cartão continua
        aqui apontando para fora.

        Ele não é redundância com a barra lateral: quem chega nesta tela veio
        conferir se o ambiente está de pé, e o estado do par de assentos é
        metade dessa resposta. O que não pode é o cartão apontar para o endereço
        VELHO — `/config/models` agora é um `Navigate`, e passar por ele daria
        dois saltos de histórico para chegar no mesmo lugar.
      */
      to: "/models",
      icon: SettingsIcon,
      titulo: t.config.modelos,
      texto: t.config.modelosTexto,
      estado:
        recurso.status === "ready"
          ? recurso.data.setup.ready
            ? {
                status: "dado" as const,
                texto: recurso.data.setup.configured
                  .map((m) => m.key.toUpperCase())
                  .join(" · "),
              }
            : { status: "invalido" as const, texto: t.config.naoConfigurado }
          : null,
    },
    {
      to: "/config/judge",
      icon: JudgeIcon,
      titulo: t.config.juiz,
      texto: t.config.juizTexto,
      estado:
        recurso.status === "ready"
          ? recurso.data.juiz.disponivel
            ? { status: "dado" as const, texto: recurso.data.juiz.rotulo }
            : { status: "inconclusivo" as const, texto: t.comum.semCredencial }
          : null,
    },
    {
      to: "/config/tools",
      icon: ToolsIcon,
      titulo: t.config.ferramentas,
      texto: t.config.ferramentasTexto,
      estado: null,
    },
    {
      to: "/config/params",
      icon: SlidersIcon,
      titulo: t.config.parametros,
      texto: t.config.parametrosTexto,
      estado: null,
    },
    {
      /*
        ARMAZENAMENTO VEM POR ULTIMO, e isso e a mensagem.

        As outras cinco entradas sao coisas SEM as quais o estudo nao roda: sem
        chave nao ha veredito, sem modelo nao ha resposta. Armazenamento nao e
        assim — o modo em disco serve, e `uv run delphi` basta. Poe-lo no topo
        sugeriria um passo obrigatorio que nao existe.

        O estado usa `dado` nos DOIS modos, e nunca `invalido`: disco e modo
        suportado, e pintar de vermelho quem nao configurou banco seria a tela
        cobrando o que a plataforma nao exige.
      */
      to: "/config/storage",
      icon: DiskIcon,
      titulo: t.armazenamento.banco.titulo,
      texto: t.armazenamento.banco.descricao,
      estado: null,
    },
  ];

  return (
    <PageContainer maxWidth="prose">
      <PageHeader title={t.config.titulo} description={t.config.descricao} />

      <div className="anim-stagger space-y-3">
        {itens.map((i) => {
          const Icon = i.icon;
          return (
            <Link key={i.to} to={i.to} className="block">
              <DataCard padding="lg" hoverable>
                <div className="flex items-start gap-4">
                  <span className="mt-0.5 grid h-9 w-9 flex-none place-items-center rounded-lg bg-sunken">
                    <Icon size={17} className="text-secondary" />
                  </span>
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-primary">
                        {i.titulo}
                      </h3>
                      {i.estado ? (
                        <StatusBadge status={i.estado.status} size="sm">
                          {i.estado.texto}
                        </StatusBadge>
                      ) : (
                        recurso.status === "loading" && (
                          <Skeleton className="h-4 w-20 rounded-full" />
                        )
                      )}
                    </div>
                    <p className="max-w-[58ch] text-sm leading-relaxed text-secondary">
                      {i.texto}
                    </p>
                  </div>
                  <ChevronRightIcon
                    size={16}
                    className="mt-2 flex-none text-tertiary"
                  />
                </div>
              </DataCard>
            </Link>
          );
        })}
      </div>

      {/*
        Aparência DEPOIS da lista, e não antes.

        Os quatro itens acima são o que a plataforma exige antes de tudo: sem
        modelo configurado nada funciona. Tema e idioma são preferência — não
        bloqueiam nada, e postos no topo empurrariam para baixo justamente o que
        precisa ser resolvido primeiro.
      */}
      <Aparencia />
    </PageContainer>
  );
}

export default ConfigPage;
