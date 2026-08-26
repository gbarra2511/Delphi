import { Link } from "react-router-dom";
import { Aparencia } from "./Aparencia";
import { carregarPanorama } from "../home/panorama";
import { useResource } from "../../shared/lib/useResource";
import {
  ChevronRightIcon,
  KeyIcon,
  DataCard,
  JudgeIcon,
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
  const recurso = useResource(() => carregarPanorama(), []);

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
      titulo: "API keys",
      texto:
        "Claude, OpenAI and Gemini. The judge and the remote routing target need one — and the key never comes back out of the API.",
      estado:
        recurso.status === "ready"
          ? recurso.data.juiz.disponivel
            ? { status: "dado" as const, texto: recurso.data.juiz.rotulo }
            : { status: "invalido" as const, texto: "no key" }
          : null,
    },
    {
      to: "/config/models",
      icon: SettingsIcon,
      titulo: "Models",
      texto:
        "Which two models go into the comparison, and where each one's .gguf comes from.",
      estado:
        recurso.status === "ready"
          ? recurso.data.setup.ready
            ? {
                status: "dado" as const,
                texto: recurso.data.setup.configured
                  .map((m) => m.key.toUpperCase())
                  .join(" · "),
              }
            : { status: "invalido" as const, texto: "not configured" }
          : null,
    },
    {
      to: "/config/judge",
      icon: JudgeIcon,
      titulo: "Judge",
      texto:
        "Who compares the answers. The only point where anything leaves your machine.",
      estado:
        recurso.status === "ready"
          ? recurso.data.juiz.disponivel
            ? { status: "dado" as const, texto: recurso.data.juiz.rotulo }
            : { status: "inconclusivo" as const, texto: "no credential" }
          : null,
    },
    {
      to: "/config/tools",
      icon: ToolsIcon,
      titulo: "Tools",
      texto:
        "What the models are allowed to call. The executors are mocked and deterministic by requirement.",
      estado: null,
    },
    {
      to: "/config/params",
      icon: SlidersIcon,
      titulo: "Parameters",
      texto:
        "Temperature, context and seed, applied identically to both models. It is what makes any difference come from training.",
      estado: null,
    },
  ];

  return (
    <PageContainer maxWidth="prose">
      <PageHeader
        title="Settings"
        description="What has to be standing before you can study anything. It happens once and is rarely revisited — which is why it does not share menu space with the day-to-day work."
      />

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
