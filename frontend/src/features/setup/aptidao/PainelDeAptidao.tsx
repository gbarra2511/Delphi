import { useState } from "react";
import { toast } from "sonner";
import { aptidaoApi, type Achado, type Aptidao } from "./api";
import { useT, type Dicionario } from "../../../shared/i18n";
import {
  ActionButton,
  AlertCircleIcon,
  CheckCircleIcon,
  DataCard,
  EmptyState,
  GaugeIcon,
  Secao,
  SpinnerIcon,
  StatusBadge,
} from "../../../shared/ui";

/**
 * "Este modelo serve para quê?" — a pergunta, respondida antes de gastar.
 *
 * ## O que isto substitui, e por que a troca não é de nome
 *
 * Havia um **Bench**: uma segunda implementação de "rodar a bateria", sem swap,
 * sem júri, sem bootstrap e sem gravar artefato — e a própria navegação
 * carregava um comentário tentando explicar o que ele era, que é o sinal de que
 * o nome não explicava. Ele falhava nas três perguntas de uma tela: ninguém
 * sabia o que era, quando usar, nem o que fazer com o resultado.
 *
 * Esta seção responde uma pergunta que alguém de fato tem, e cuja resposta muda
 * uma decisão: **quais assentos este modelo pode ocupar.** "Instalado" é
 * propriedade do disco; "serve de jurado" é propriedade do comportamento, e as
 * duas não têm relação nenhuma.
 *
 * ## Por que a linha do jurado é a que importa
 *
 * Um modelo que *quase* produz o schema de veredito é pior que um que não produz
 * nada: o parser recusa, o par vira abstenção, e o lote termina com uma taxa de
 * vitória calculada sobre um terço dos pares — número bem formatado, intervalo
 * estreito, e nenhum aviso. Descobrir isso na chamada 200 de 240 custa a bateria
 * inteira. Aqui custa uma geração.
 *
 * ## O corpo recusado aparece
 *
 * "Não serve de jurado" sem mostrar o que ele respondeu obriga a pessoa a
 * acreditar. Com as primeiras linhas do que veio, ela VÊ — e quase sempre é
 * óbvio: o modelo explicou em prosa em vez de devolver o objeto.
 */

/** Etiqueta de bloco. Mesmo degrau do resto da aplicação: 11px, terciário. */
const LABEL =
  "block text-2xs font-semibold uppercase tracking-wider text-tertiary";

/**
 * De código de motivo para a frase, no idioma ativo.
 *
 * **A frase NÃO vem do servidor.** A resposta traz `reason` (código) e `data`
 * (evidência); `detail` é prosa inglesa escrita para o terminal, que não tem
 * dicionário. Exibir `detail` faria a seção aparecer em inglês no meio de uma
 * tela em português — foi exatamente o defeito que o painel de prontidão teve, e
 * ele escapou de todos os testes de string porque a frase chegava pela rede.
 *
 * **Uma FUNÇÃO de `t`, e não uma tabela de nomes de chave.** A primeira versão
 * guardava `keyof Dicionario["aptidao"]` e resolvia com `t.aptidao[chave]`.
 * Funciona e é invisível para o grep: nenhuma das dez chaves aparece como
 * `.motivoX` em lugar nenhum, então o teste que pega tradução pronta e sem
 * consumidor apontava as dez como órfãs — e ele estava mais certo que errado,
 * porque a indireção é exatamente por onde uma chave morre sem ninguém notar.
 *
 * Só os motivos de REPROVAÇÃO estão aqui. Os de aprovação (`gerou`, `chamou`,
 * `veredito`) não têm frase: a linha positiva já diz tudo, e uma chave com string
 * vazia é uma tradução que não traduz nada.
 */
const MOTIVO = (t: Dicionario): Record<string, string> => ({
  "nao-respondeu": t.aptidao.motivoNaoRespondeu,
  vazio: t.aptidao.motivoVazio,
  "nao-chamou": t.aptidao.motivoNaoChamou,
  // `sem-suporte` também veio de sondar de verdade. O Ollama recusa a requisição
  // de um modelo sem suporte a ferramentas, e isso ERA relatado como "a sonda
  // não chegou a rodar, confira se o Ollama está de pé" — com o Ollama de pé e
  // acabando de dar a resposta mais definitiva que a pergunta pode receber.
  "sem-suporte": t.aptidao.motivoSemSuporte,
  "outra-ferramenta": t.aptidao.motivoOutraFerramenta,
  "nao-e-json": t.aptidao.motivoNaoEJson,
  "campos-errados": t.aptidao.motivoCamposErrados,
  "schema-recusou": t.aptidao.motivoSchemaRecusou,
  // `truncado` diz que o limite é NOSSO, e essa distinção veio de sondar de
  // verdade: o `smollm2:135m` devolveu JSON bem formado que o teto de tokens da
  // sonda cortou, e a tela dizia "explicou em prosa". A ação que aquela frase
  // pedia — troque de jurado — é o oposto da que resolve.
  truncado: t.aptidao.motivoTruncado,
});

function Marca({ passou }: { passou: boolean }) {
  return passou ? (
    <CheckCircleIcon
      size={15}
      className="mt-0.5 flex-none text-green-600 dark:text-green-400"
    />
  ) : (
    <AlertCircleIcon
      size={15}
      className="mt-0.5 flex-none text-red-600 dark:text-red-400"
    />
  );
}

/** Uma das quatro linhas: a marca, o que ela afirma, e o porquê quando falhou. */
function Linha({
  passou,
  titulo,
  motivo,
}: {
  passou: boolean;
  titulo: string;
  motivo?: string;
}) {
  return (
    <li className="flex items-start gap-2">
      <Marca passou={passou} />
      <span className="min-w-0">
        <span
          className={`text-sm ${passou ? "text-primary" : "font-medium text-primary"}`}
        >
          {titulo}
        </span>
        {!passou && motivo && (
          <span className="mt-0.5 block max-w-[62ch] text-xs leading-relaxed text-secondary">
            {motivo}
          </span>
        )}
      </span>
    </li>
  );
}

function Resultado({ aptidao }: { aptidao: Aptidao }) {
  const t = useT();
  const de = (codigo: Achado["code"]) =>
    aptidao.findings.find((a) => a.code === codigo);

  const responde = de("responde");
  const toolCall = de("tool-call");
  const jurado = de("jurado");

  const motivos = MOTIVO(t);
  const frase = (achado?: Achado) =>
    achado ? motivos[achado.reason] : undefined;

  return (
    <div className="mt-3 space-y-3 border-t border-subtle pt-3">
      <ul className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
        <Linha
          passou={Boolean(responde?.passed)}
          titulo={responde?.passed ? t.aptidao.responde : t.aptidao.naoResponde}
          motivo={frase(responde)}
        />
        <Linha
          passou={Boolean(toolCall?.passed)}
          titulo={
            toolCall?.passed ? t.aptidao.fazToolCall : t.aptidao.naoFazToolCall
          }
          motivo={frase(toolCall)}
        />
        <Linha
          passou={aptidao.can_be_candidate}
          titulo={
            aptidao.can_be_candidate
              ? t.aptidao.podeSerCandidato
              : t.aptidao.naoPodeSerCandidato
          }
        />
        <Linha
          passou={aptidao.can_be_juror}
          titulo={
            aptidao.can_be_juror
              ? t.aptidao.serveDeJurado
              : t.aptidao.naoServeDeJurado
          }
          motivo={frase(jurado)}
        />
      </ul>

      {toolCall && !toolCall.passed && toolCall.body && (
        <div className="space-y-1.5">
          <p className={LABEL}>{t.aptidao.oQueRespondeuEmVezDeChamar}</p>
          <pre className="max-h-40 overflow-auto rounded-md bg-sunken p-3 font-mono text-xs leading-relaxed text-secondary">
            {toolCall.body}
          </pre>
        </div>
      )}

      {/*
        O CORPO RECUSADO, e só o do jurado.
        Ele é o único cuja reprovação a pessoa costuma não acreditar — "como
        assim não serve de jurado, ele responde bem" — e as primeiras linhas do
        que veio resolvem a dúvida sem argumento.
      */}
      {jurado && !jurado.passed && jurado.body && (
        <div className="space-y-1.5">
          <p className={LABEL}>{t.aptidao.oQueEleRespondeu}</p>
          <pre className="max-h-40 overflow-auto rounded-md bg-sunken p-3 font-mono text-xs leading-relaxed text-secondary">
            {jurado.body}
          </pre>
        </div>
      )}
    </div>
  );
}

/** Um modelo na lista: nome, assento quando é um dos escolhidos, e a sonda. */
function LinhaDeModelo({
  modelo,
  assento,
}: {
  modelo: string;
  assento?: string;
}) {
  const t = useT();
  const [aptidao, setAptidao] = useState<Aptidao | null>(null);
  const [sondando, setSondando] = useState(false);

  async function sondar() {
    setSondando(true);
    try {
      setAptidao(await aptidaoApi.sondar(modelo));
    } catch (e) {
      // O erro NÃO pode ser engolido: uma sonda que não produz nada é
      // indistinguível de um modelo que não responde, e a conclusão errada aqui
      // é justamente "troque de modelo" quando o Ollama é que caiu.
      toast.error((e as Error).message);
    } finally {
      setSondando(false);
    }
  }

  return (
    // `data-aptidao` é gancho de teste de navegador, na mesma convenção de
    // `data-model` na Arena. Sem ele, um seletor por texto pega primeiro a
    // linha do MESMO modelo na lista de escolha de assento, que está acima
    // nesta tela — e o teste passa a exercitar o cartão errado.
    <li data-aptidao={modelo} className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="min-w-0 flex-1">
          <code className="mono block truncate text-sm text-primary">
            {modelo}
          </code>
        </span>
        {assento && (
          <StatusBadge status="dado">
            {t.aptidao.assento(assento.toUpperCase())}
          </StatusBadge>
        )}
        <ActionButton
          variant="outline"
          size="sm"
          loading={sondando}
          onClick={() => void sondar()}
          icon={
            sondando ? (
              <SpinnerIcon size={14} className="animate-spin" />
            ) : (
              <GaugeIcon size={14} />
            )
          }
        >
          {aptidao ? t.aptidao.sondarDeNovo : t.aptidao.sondar}
        </ActionButton>
      </div>

      {aptidao && <Resultado aptidao={aptidao} />}
    </li>
  );
}

/**
 * O assento deste modelo, tolerando a tag `:latest` implícita do Ollama.
 *
 * **Achado rodando a tela, não lendo o código.** `ollama list` devolve
 * `morada-base:latest` e o `models.yaml` costuma trazer `morada-base` — o Ollama
 * trata os dois como o mesmo modelo. Comparar a string crua fazia o selo de
 * assento NUNCA aparecer: a lista mostrava os três modelos instalados sem
 * distinguir os dois que estão no estudo, que é a única informação que a coluna
 * da direita existe para dar.
 *
 * É o mesmo papel cortado que `prontidao._digest_de` documenta no Python, e ele
 * também foi encontrado rodando: as fixtures usavam nomes sem tag nos DOIS
 * lados, então a diferença nunca aparecia.
 *
 * A tolerância vale só para a tag AUSENTE. `qwen:7b` não vira `qwen:7b:latest` e
 * não casa com `qwen:14b` — estender a qualquer tag faria dois modelos de
 * tamanhos diferentes parecerem o mesmo assento.
 */
function assentoDe(
  modelo: string,
  assentos: Record<string, string>
): string | undefined {
  return assentos[modelo] ?? assentos[modelo.replace(/:latest$/, "")];
}

export function PainelDeAptidao({
  modelos,
  assentos = {},
  comSecao = true,
}: {
  /** Nomes no Ollama. Todo modelo local é sondável, seja assento ou não. */
  modelos: string[];
  /** `ollama_name` -> chave do assento, para marcar os que já foram escolhidos. */
  assentos?: Record<string, string>;
  /**
   * Envolver numa `Secao` com título e descrição.
   *
   * Falso em `/probe`, onde o cabeçalho da PÁGINA já diz as duas coisas. Sem
   * este interruptor a tela mostrava "What is this model good for?" duas vezes,
   * com o mesmo parágrafo de 60 caracteres repetido abaixo de cada um — o tipo
   * de defeito que só aparece olhando a tela, porque cada metade está correta
   * no lugar de onde veio.
   */
  comSecao?: boolean;
}) {
  const t = useT();

  const conteudo = (
    <>
      {modelos.length === 0 ? (
        <EmptyState
          icon={<GaugeIcon size={24} strokeWidth={1.75} />}
          title={t.aptidao.semModelo}
          description={t.aptidao.semModeloDescricao}
        />
      ) : (
        <>
          <DataCard padding="none">
            <ul className="divide-y divide-subtle">
              {modelos.map((m) => (
                <LinhaDeModelo
                  key={m}
                  modelo={m}
                  assento={assentoDe(m, assentos)}
                />
              ))}
            </ul>
          </DataCard>

          {/*
            Duas frases, e as duas mudam uma decisão:

            1. Sondar local não custa dinheiro — sem isso a pessoa hesita, e a
               hesitação é razoável: tudo o mais que "roda" nesta plataforma
               gasta GPU por horas ou chamada paga.
            2. A checagem do jurado é a MESMA validação do lote. É o que faz o
               "✓ serve de jurado" valer algo: uma sonda mais leniente que o lote
               aprovaria modelo que vai abster-se em massa, e seria pior que
               sonda nenhuma — porque viria com um selo verde.
          */}
          <p className="max-w-[70ch] text-xs leading-relaxed text-secondary">
            {t.aptidao.gratisLocal} {t.aptidao.mesmaValidacaoDoLote}
          </p>
        </>
      )}
    </>
  );

  if (!comSecao) return <div className="space-y-4">{conteudo}</div>;

  return (
    <Secao titulo={t.aptidao.titulo} descricao={t.aptidao.descricao}>
      {conteudo}
    </Secao>
  );
}

export default PainelDeAptidao;
