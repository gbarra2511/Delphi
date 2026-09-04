"""A checagem que importa depois de subir: o que a tela vai mostrar.

Separado do shell de proposito. Estava embutido num heredoc, e f-string com
quote escapada dentro de aspas de shell e uma das formas mais faceis de escrever
codigo que so quebra na hora de usar — foi o que aconteceu na primeira execucao.

Le o status do Delphi e o catalogo, e diz em portugues o que esta de pe e o que
vai aparecer como banner. Nao corrige nada: diagnostica.
"""

import json
import sys
import urllib.error
import urllib.request

BASE = "http://localhost:8000"


def _pega(caminho: str, timeout: int = 10):
    with urllib.request.urlopen(f"{BASE}{caminho}", timeout=timeout) as r:
        return json.load(r)


def main() -> int:
    try:
        d = _pega("/api/relay/status")
    except Exception as exc:  # noqa: BLE001 - diagnostico, nao fluxo
        print(f"  x Delphi nao respondeu: {exc}")
        print("    veja /tmp/delphi_server.log")
        return 1

    perfil = (d.get("profile") or "").rstrip("/").split("/")[-1]
    print(f"  perfil ativo: {perfil}")
    if perfil != "morada":
        print("  ! PERFIL ERRADO — a rubrica de julgamento nao e a imobiliaria.")
        print("    suba com DELPHI_PROFILE=morada")

    print(f"  pronto para rotear: {d.get('ready')}")
    if not d.get("ready"):
        print(f"  ! motivo: {d.get('reason')}")

    juiz = d.get("judge") or {}
    print(f"  juiz: {juiz.get('model')} (disponivel: {juiz.get('available')})")

    remoto = d.get("remote") or {}
    print(f"  remoto: {remoto.get('backend')} / {remoto.get('model')}")

    # Os banners que a tela mostra sao os que fazem a demo parecer quebrada.
    if remoto.get("substituted"):
        print(f"  ! banner: o perfil pediu {remoto['substituted']} e outro respondeu")
    if remoto.get("price_matches_answerer") is False:
        print("  ! banner: preco de outro fornecedor")

    # O catalogo e a diferenca entre "as ferramentas funcionam" e "o modelo diz
    # que nao encontrou nada". Vale uma chamada de verdade.
    try:
        cat = _pega("/api/catalog?limit=1")
    except Exception as exc:  # noqa: BLE001
        print(f"  x CATALOGO INDISPONIVEL: {exc}")
        print("    busca, detalhes e foto vao falhar — confira o Postgres")
        return 1

    total = cat.get("total") if isinstance(cat, dict) else None
    print(f"  catalogo: {total if total is not None else 'respondeu'} imoveis")

    # Uma chamada so, e ela pode falhar sem derrubar o diagnostico: saber os
    # assentos e util e nao e o que decide se a PoC roda.
    assentos = _pega_seguro("/api/models")
    if isinstance(assentos, list) and assentos:
        rotulos = [str(m.get("label") or m.get("key")) for m in assentos]
        print(f"  assentos: {' | '.join(rotulos)}")

    return 0


def _pega_seguro(caminho: str):
    try:
        return _pega(caminho)
    except Exception:  # noqa: BLE001
        return None


if __name__ == "__main__":
    sys.exit(main())
