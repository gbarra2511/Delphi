import { useState } from "react";
import { bytesDoAtivo } from "../lib/ativos";
import { hashCurto } from "../lib/format";
import { useT } from "../i18n";

/**
 * A imagem de um ativo, endereçada por digest — e o que ela faz quando os bytes
 * não estão lá.
 *
 * ## Digest sem bytes não pode virar imagem quebrada
 *
 * O vínculo entre resposta e ativo é DIGEST e não chave estrangeira — a
 * `answer_asset` diz por quê: uma trilha de auditoria que quebrasse quando
 * alguém poda a tabela `asset` não é trilha de auditoria. O preço é que o estado
 * "digest gravado, bytes ausentes" é possível e legítimo: o acervo pode ter sido
 * trocado, ou `DELPHI_ASSETS_DIR` apagado. A rota devolve 404 nesse caso, e diz
 * isso por escrito.
 *
 * O padrão do navegador para um 404 em `<img>` é o ícone de imagem quebrada, que
 * lê como defeito da tela. Aqui ele vira uma afirmação: o quadro continua
 * ocupando o mesmo espaço, diz que os bytes saíram do acervo, e mostra o digest —
 * que é a única coisa que ainda se sabe, e a que permite procurar a imagem em
 * outro lugar. `onError` é o único gancho que o `<img>` oferece.
 *
 * ## Por que é um componente compartilhado
 *
 * Três telas desenham miniatura de ativo — a bolha da conversa, a grade do
 * acervo e a visão por imóvel do catálogo —, e as três precisam do mesmo
 * tratamento. Escrito três vezes, o `onError` é o que a terceira cópia esquece; e
 * o modo de falha de esquecê-lo é o pior possível, porque a imagem quebrada faz
 * a pessoa desconfiar da TELA em vez do acervo.
 */
export function MiniaturaDeAtivo({
  sha,
  className = "",
  /** Descrição da imagem. Sem ela, cai no digest curto. */
  alt,
}: {
  sha: string;
  className?: string;
  alt?: string;
}) {
  const t = useT();
  const [semBytes, setSemBytes] = useState(false);
  const [carregando, setCarregando] = useState(true);
  const curto = hashCurto(sha);

  /*
    A FORMA vem de quem chama; só o fundo e o encaixe são do componente.

    A bolha desenha um quadro de 96×128 com fio; a grade do acervo, uma faixa
    4:3 sem fio nenhum, colada na borda do cartão. Fixar o raio e a borda aqui
    obrigaria as telas a desfazê-los por cima — e classe que desfaz classe
    depende da ORDEM no CSS gerado, não da ordem na string, que é a forma mais
    silenciosa de um estilo não pegar.
  */
  if (semBytes) {
    return (
      <span
        // O tracejado é o único enfeite que o componente impõe, e ele é
        // semântico: diz "aqui não há nada", que é exatamente o estado.
        className={`flex flex-col items-center justify-center gap-1 border border-dashed border-default bg-sunken px-2 text-center ${className}`}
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
    <span
      className={`relative block overflow-hidden bg-sunken ${className}`}
      aria-busy={carregando}
    >
      {carregando && (
        <span
          className="absolute inset-0 animate-pulse bg-pressed"
          aria-hidden="true"
        />
      )}
      <img
        src={bytesDoAtivo(sha)}
        alt={alt ?? t.midias.miniaturaAlt(curto)}
        title={sha}
        loading="lazy"
        onLoad={() => setCarregando(false)}
        onError={() => {
          setCarregando(false);
          setSemBytes(true);
        }}
        className={`h-full w-full object-contain transition-opacity duration-200 ${
          carregando ? "opacity-0" : "opacity-100"
        }`}
      />
    </span>
  );
}

export default MiniaturaDeAtivo;
