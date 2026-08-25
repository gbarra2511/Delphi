import { Link } from "react-router-dom";
import { carregarPanorama } from "../home/panorama";
import { useResource } from "../../shared/lib/useResource";
import {
  ChevronRightIcon,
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
      to: "/config/models",
      icon: SettingsIcon,
      titulo: "Modelos",
      texto:
        "Quais dois modelos entram na comparação, e de onde vem o .gguf de cada um.",
      estado:
        recurso.status === "ready"
          ? recurso.data.setup.ready
            ? {
                status: "dado" as const,
                texto: recurso.data.setup.configured
                  .map((m) => m.key.toUpperCase())
                  .join(" · "),
              }
            : { status: "invalido" as const, texto: "não configurado" }
          : null,
    },
    {
      to: "/config/judge",
      icon: JudgeIcon,
      titulo: "Juiz",
      texto:
        "Quem compara as respostas. É o único ponto em que algo sai da sua máquina.",
      estado:
        recurso.status === "ready"
          ? recurso.data.juiz.disponivel
            ? { status: "dado" as const, texto: recurso.data.juiz.rotulo }
            : { status: "inconclusivo" as const, texto: "sem credencial" }
          : null,
    },
    {
      to: "/config/tools",
      icon: ToolsIcon,
      titulo: "Ferramentas",
      texto:
        "O que os modelos podem chamar. Os executores são mockados e determinísticos por requisito.",
      estado: null,
    },
    {
      to: "/config/params",
      icon: SlidersIcon,
      titulo: "Parâmetros",
      texto:
        "Temperatura, contexto, seed — aplicados idênticos aos dois modelos. É o que garante que a diferença venha do treino.",
      estado: null,
    },
  ];

  return (
    <PageContainer maxWidth="prose">
      <PageHeader
        eyebrow="Configuração"
        title="Preparo"
        description="O que precisa estar de pé antes de estudar. Acontece uma vez e raramente se revisita — por isso não divide espaço no menu com o trabalho do dia a dia."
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
    </PageContainer>
  );
}

export default ConfigPage;
