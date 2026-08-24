"""Roteamento local x remoto.

Nada aqui gera texto. Com as respostas e os rotulos em disco, toda politica e
selecao sobre uma tabela — e e isso que torna varrer o limiar gratuito.
"""

from delphi.routing.cost import (
    FREE,
    MessageCost,
    PolicyCost,
    PriceTable,
    message_cost,
    policy_cost,
)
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
    "FREE",
    "LOCAL",
    "MessageCost",
    "PolicyCost",
    "PriceTable",
    "message_cost",
    "policy_cost",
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
