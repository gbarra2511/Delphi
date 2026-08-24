"""Roteamento local x remoto.

Nada aqui gera texto. Com as respostas e os rotulos em disco, toda politica e
selecao sobre uma tabela — e e isso que torna varrer o limiar gratuito.
"""

from delphi.routing.policy import (
    LOCAL,
    REMOTE,
    AlwaysLocal,
    AlwaysRemote,
    Decision,
    MissingLabel,
    OraclePolicy,
    RandomPolicy,
    RoutingPolicy,
    RoutingUnit,
    SlmConfidencePolicy,
    apply,
    escalation_rate,
)

__all__ = [
    "LOCAL",
    "REMOTE",
    "AlwaysLocal",
    "AlwaysRemote",
    "Decision",
    "MissingLabel",
    "OraclePolicy",
    "RandomPolicy",
    "RoutingPolicy",
    "RoutingUnit",
    "SlmConfidencePolicy",
    "apply",
    "escalation_rate",
]
