"""Marketing · MQLs totales con delta vs el MISMO span del período anterior.

Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).
"""
from __future__ import annotations

from .mkt_mqls_by_origin import period_bounds
from .mkt_business_metrics import _prev_bounds


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    ini, fin, label = period_bounds(filters)
    pini, pfin = _prev_bounds(ini, fin, label)
    cur, prev = len(mk.mqls(ini, fin)), len(mk.mqls(pini, pfin))
    delta = round((cur - prev) * 100.0 / prev) if prev > 0 else None
    return [{"mqls": cur, "mqls_delta": delta, "period_label": label}]


DATASET = {
    "key": "mkt_mqls_business_metric",
    "label": "Marketing · MQLs totales (métrica de negocio, live HubSpot)",
    "dimensions": [
        {"key": "period_label", "label": "Período", "type": "string"},
    ],
    "measures": [
        {"key": "mqls", "label": "MQLs totales", "type": "number"},
        {"key": "mqls_delta", "label": "Δ MQLs", "type": "number"},
    ],
    "default_filters": {"periodo": "mes"},
    "compute": compute,
}
