"""Monta as unidades e os rotulos a partir de um run.

Modulo proprio porque e tradutor, nao logica: a curva fala em `RoutingUnit` e
`{chave: {modelo: rotulo}}`, o run fala em `CaseRecord`, `Sample` e
`VerdictRecord`. Concentrar a traducao aqui e o que permite testar as politicas
e a curva sem nunca construir um run.
"""

from __future__ import annotations

from delphi.routing.policy import RoutingUnit

POINTWISE = "pointwise"


class MissingStage(RuntimeError):
    """Falta um estagio anterior. A mensagem diz qual comando rodar."""


def units_from_run(store) -> list[RoutingUnit]:
    """Uma unidade por mensagem da bateria congelada.

    O `cluster_id` do caso vira o cluster da unidade — e a unidade de
    reamostragem do bootstrap. Ausente, cai no proprio id: leitura conservadora
    que nao agrupa o que nao sabe agrupar, e que por isso alarga a banda em vez
    de estreita-la indevidamente.
    """
    return [
        RoutingUnit(
            case_id=c.id,
            sample_index=0,
            message=c.message,
            history=list(c.history or []),
            cluster_id=c.cluster_id,
        )
        for c in store.read_cases()
    ]


def sufficiency_labels(store) -> dict:
    """`{(case_id, index): {modelo: rotulo}}`, dos vereditos pontuais.

    O modelo sai do `meta` da requisicao, nao de `scores`: `scores` fica vazio
    numa abstencao, e ali o rotulo tambem nao existe — mas o meta existe, e a
    ausencia precisa aparecer como ausencia, nao como erro de leitura.
    """
    saida: dict = {}
    for registro in store.read_verdicts():
        if registro.protocol != POINTWISE:
            continue
        rotulo = (registro.verdict or {}).get("winner") or ""
        if not rotulo:
            continue  # abstencao: sem rotulo, a mensagem fica sem aquele modelo
        modelo = _model_of(registro)
        if not modelo:
            continue
        saida.setdefault((registro.case_id, registro.sample_index), {})[modelo] = rotulo
    return saida


def samples_by_unit(store) -> dict:
    """`{(case_id, index): {modelo: Sample}}`, para o custo.

    Usa `index=0` para o remoto e o indice real para os locais — e por isso a
    chave do custo casa com a da decisao, que tambem e por mensagem.
    """
    saida: dict = {}
    for s in store.read_samples():
        saida.setdefault((s.case_id, 0), {})[s.model_key] = s
    return saida


def slm_confidences(store, model_key: str) -> dict:
    """Confianca do proprio modelo local, quando existir.

    Hoje sai da razao entre nota obtida e nota maxima do julgamento pontual
    daquele modelo — um proxy, nao logprob. Fica registrado como proxy no
    relatorio: modelo pequeno e notoriamente mal calibrado, e vender isto como
    confianca do modelo seria afirmar mais do que se mede.
    """
    saida: dict = {}
    for registro in store.read_verdicts():
        if registro.protocol != POINTWISE or _model_of(registro) != model_key:
            continue
        notas = ((registro.verdict or {}).get("scores") or {}).get(model_key) or {}
        if not notas:
            continue
        media = sum(float(v) for v in notas.values()) / len(notas)
        saida[(registro.case_id, registro.sample_index)] = min(1.0, max(0.0, media / 2.0))
    return saida


def require(condicao: bool, mensagem: str) -> None:
    if not condicao:
        raise MissingStage(mensagem)


def _model_of(registro) -> str | None:
    for reply in (registro.verdict or {}).get("replies", []):
        modelo = (reply.get("request", {}).get("meta") or {}).get("model")
        if modelo:
            return str(modelo)
    return None
