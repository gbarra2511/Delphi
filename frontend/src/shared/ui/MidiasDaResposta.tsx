import { MiniaturaDeAtivo } from "./MiniaturaDeAtivo";
import { useT } from "../i18n";

/**
 * As imagens que UMA resposta mostrou, dentro da bolha dela.
 *
 * ## Por que não some quando a imagem falta
 *
 * Esconder faria a conversa afirmar que a resposta não mostrou nada — e ela
 * mostrou. A ausência dos bytes é informação sobre o ACERVO, não sobre o turno,
 * e é `MiniaturaDeAtivo` quem a declara: o quadro continua ocupando o mesmo
 * espaço e diz que os bytes saíram do acervo.
 *
 * O tratamento MUDOU DE CASA para `MiniaturaDeAtivo` quando a terceira tela
 * passou a desenhar miniatura de ativo. Escrito em cada uma, o `onError` é o que
 * a terceira cópia esquece.
 */
export function MidiasDaResposta({
  digests,
  className = "",
}: {
  /** Os digests que esta resposta mostrou, na ordem em que o modelo pediu. */
  digests: string[];
  className?: string;
}) {
  const t = useT();
  if (digests.length === 0) return null;

  return (
    <div className={`min-w-0 space-y-1.5 ${className}`}>
      <p className="m-0 text-2xs uppercase tracking-wide text-tertiary">
        {t.midias.mostradas(digests.length)}
      </p>
      <div className="flex max-w-full snap-x snap-mandatory gap-2 overflow-x-auto overscroll-x-contain pb-2 scrollbar-thin">
        {digests.map((sha) => (
          <MiniaturaDeAtivo
            key={sha}
            sha={sha}
            className="h-24 w-32 flex-none snap-start rounded-lg border border-default"
          />
        ))}
      </div>
    </div>
  );
}
