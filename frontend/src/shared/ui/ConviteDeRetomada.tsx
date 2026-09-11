import { ActionButton } from "./ActionButton";
import { Metal } from "./Efeitos";
import { MessageIcon } from "./Icons";
import { dataHora } from "../lib/format";
import type { Retomada } from "../lib/conversas";
import { useT } from "../i18n";

/**
 * O CONVITE PARA RETOMAR: a conversa gravada, oferecida — não empurrada.
 *
 * ## Por que oferecer, e não retomar sozinho
 *
 * As duas opções custam o mesmo clique quando erram — o lixo na barra de
 * controle começa uma conversa nova, e este botão continua a antiga. O que não é
 * simétrico é a CONSEQUÊNCIA de cada erro:
 *
 * - Retomar sozinho e errar deixa o próximo turno cair na conversa antiga **em
 *   disco**. Quem abriu a tela para mostrar o roteador a outra pessoa acabou de
 *   emendar um turno numa conversa de ontem sem ter pedido, e a tela de
 *   Conversas passa a mostrar duas sessões coladas numa só. É o mesmo defeito
 *   que o comentário do `reset` já teme, agora chegando pela porta da frente.
 * - Oferecer e a pessoa querer continuar custa um clique, e nada foi escrito.
 *
 * O segundo argumento é o estado vazio. Na Arena ele carrega os cenários, e no
 * Roteamento ele é a `Abertura` que explica local, juiz e remoto — o texto que
 * faz a tela ser compreensível para quem a vê pela primeira vez. Retomar
 * automaticamente apagaria os dois em toda montagem, e trocaria a explicação do
 * mecanismo por uma parede de conversa antiga.
 *
 * ## O convite carrega a EVIDÊNCIA, não só o verbo
 *
 * "Continue?" sem dizer o quê obriga a pessoa a clicar para descobrir se é a
 * conversa que ela quer. Então a linha traz o que identifica: quantos turnos,
 * quando foi a última mexida, e a última pergunta — que é o que se reconhece
 * depois de um F5.
 *
 * ## `indisponivel` é uma frase, não um banner
 *
 * O store fora do ar não impede conversar, e a tela está inteira. Um banner
 * vermelho na montagem mandaria a pessoa consertar o que não bloqueia. Mas
 * silenciar seria pior num caso específico: quem acabou de dar F5 esperando a
 * conversa de volta merece saber por que ela não está sendo oferecida — e este é
 * o único momento em que dizer isso ainda serve para algo.
 */
export function ConviteDeRetomada({
  retomada,
  aoRetomar,
  className = "",
}: {
  retomada: Retomada;
  aoRetomar: () => void;
  className?: string;
}) {
  const t = useT();

  // `buscando` não desenha esqueleto: são duas leituras curtas, e um bloco
  // pulsando no meio do estado vazio anunciaria carregamento de algo que a
  // pessoa não pediu.
  if (retomada.estado === "buscando" || retomada.estado === "vazia")
    return null;

  if (retomada.estado === "indisponivel") {
    return (
      <p
        className={`text-2xs leading-relaxed text-tertiary ${className}`.trim()}
      >
        {t.armazenamento.retomada.indisponivel} {retomada.motivo}
      </p>
    );
  }

  const { conversa, turnos } = retomada;
  const ultima = turnos[turnos.length - 1];

  return (
    <div
      className={`flex flex-wrap items-center gap-3 rounded-xl bg-card px-3.5 py-3 text-left shadow-sm ring-1 ring-black/[0.04] dark:ring-white/[0.06] ${className}`.trim()}
    >
      <span
        className="grid h-8 w-8 flex-none place-items-center rounded-lg bg-sunken text-tertiary"
        aria-hidden="true"
      >
        <MessageIcon size={15} />
      </span>

      <div className="min-w-0 flex-1">
        <p className="m-0 text-sm font-medium text-primary">
          {/* O título da conversa quando alguém a nomeou; o verbo quando não. O
              nome dado por uma pessoa identifica melhor que qualquer frase que
              esta tela saiba escrever. */}
          {conversa.title ?? t.armazenamento.retomada.titulo}
        </p>
        <p className="m-0 mt-0.5 truncate text-2xs text-tertiary">
          {t.armazenamento.conversas.turnos(conversa.turns)} ·{" "}
          {dataHora(conversa.updated_at)}
          {ultima ? ` · ${ultima.question}` : ""}
        </p>
      </div>

      {/* O metal marca a ÚNICA ação do convite: continuar é o gesto que a
          pessoa veio fazer depois de um F5. */}
      <Metal forca={0.8}>
        <ActionButton
          variant="outline"
          size="sm"
          onClick={aoRetomar}
          title={t.armazenamento.retomada.retomarDica}
        >
          {t.armazenamento.retomada.retomar}
        </ActionButton>
      </Metal>
    </div>
  );
}

export default ConviteDeRetomada;
