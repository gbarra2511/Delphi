import { useState } from "react";
import { bytesDoAtivo } from "../lib/ativos";
import { hashCurto } from "../lib/format";
import { useT } from "../i18n";

/**
 * As imagens que UMA resposta mostrou, dentro da bolha dela.
 *
 * ## Digest sem bytes não pode virar imagem quebrada
 *
 * O vínculo entre resposta e ativo é DIGEST e não chave estrangeira — a
 * `answer_asset` diz por quê: uma trilha de auditoria que quebrasse quando
 * alguém poda a tabela `asset` não é trilha de auditoria. O preço é que o estado
 * "digest gravado, bytes ausentes" é possível e legítimo: o acervo pode ter sido
 * trocado, ou `DELPHI_ASSETS_DIR` apagado.
 *
 * O padrão do navegador para isso é o ícone de imagem quebrada, que lê como
 * defeito da tela. Aqui ele vira uma afirmação: o quadro continua ocupando o
 * mesmo espaço, diz que os bytes saíram do acervo, e mostra o digest — que é a
 * única coisa que ainda se sabe, e a que permite procurar a imagem em outro
 * lugar. `onError` é o único gancho que o `<img>` oferece; o 404 chega por ele.
 *
 * ## Por que não some quando a imagem falta
 *
 * Esconder faria a conversa afirmar que a resposta não mostrou nada — e ela
 * mostrou. A ausência dos bytes é informação sobre o ACERVO, não sobre o turno.
 */

function Miniatura({ sha }: { sha: string }) {
  const t = useT();
  const [semBytes, setSemBytes] = useState(false);
  const curto = hashCurto(sha);

  if (semBytes) {
    return (
      <span
        className="flex h-24 w-32 flex-none flex-col items-center justify-center gap-1 rounded-lg border border-dashed border-default bg-sunken px-2 text-center"
        title={sha}
      >
        <span className="text-2xs leading-tight text-tertiary">
          {t.midias.semBytes}
        </span>
        <span className="mono text-2xs text-tertiary">{curto}</span>
      </span>
    );
  }

  return (
    <img
      src={bytesDoAtivo(sha)}
      alt={t.midias.miniaturaAlt(curto)}
      title={sha}
      loading="lazy"
      onError={() => setSemBytes(true)}
      className="h-24 w-32 flex-none rounded-lg border border-default bg-sunken object-contain"
    />
  );
}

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
      <div className="flex flex-wrap gap-2">
        {digests.map((sha) => (
          <Miniatura key={sha} sha={sha} />
        ))}
      </div>
    </div>
  );
}
