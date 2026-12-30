"""Marketing · detalle de MQLs (HubSpot): una fila por MQL contado en las cards del tab.

Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).
"""
from __future__ import annotations

from .mkt_mqls_by_origin import period_bounds


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    ini, fin, _ = period_bounds(filters)
    rows = [
        {
            "created": r["created"],
            "meeting_date": r["scheduled"],
            "client_name": r["client_name"],
            "origin": r["origin"],
            "lead_life": r["lead_life"],
            "lost_reason": r["lost_reason"],
        }
        for r in mk.mqls(ini, fin)
    ]
    rows.sort(key=lambda r: r["client_name"])
    rows.sort(key=lambda r: r["created"], reverse=True)
    return rows


DATASET = {
    "key": "mkt_mqls_by_origin_detail",
    "label": "Marketing · detalle MQLs (período, live HubSpot)",
    "dimensions": [
        {"key": "created", "label": "Creación (MQL)", "type": "date"},
        {"key": "meeting_date", "label": "Meeting agendado", "type": "date"},
        {"key": "client_name", "label": "Cuenta / contacto", "type": "string"},
        {"key": "origin", "label": "Origin", "type": "string"},
        {"key": "lead_life", "label": "Etapa (lead_life)", "type": "string"},
        {"key": "lost_reason", "label": "MQL (AE) Lost Reason", "type": "string"},
    ],
    "measures": [],
    "default_filters": {"periodo": "mes"},
    "compute": compute,
}
