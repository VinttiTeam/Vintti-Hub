"""Marketing · detalle de SQLs (HubSpot): una fila por SQL contado en las cards del tab.

Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).
"""
from __future__ import annotations

from .mkt_sqls_by_origin import period_bounds


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    ini, fin, _ = period_bounds(filters)
    rows = [
        {
            "sql_date": r["sql_date"],
            "created": r["created"],
            "meeting_date": r["meeting"],
            "client_name": r["client_name"],
            "origin": r["origin"],
            "lead_life": r["lead_life"],
        }
        for r in mk.sqls(ini, fin)
    ]
    rows.sort(key=lambda r: r["client_name"])
    rows.sort(key=lambda r: r["sql_date"], reverse=True)
    return rows


DATASET = {
    "key": "mkt_sqls_by_origin_detail",
    "label": "Marketing · detalle SQLs (período, live HubSpot)",
    "dimensions": [
        {"key": "sql_date", "label": "Fecha SQL", "type": "date"},
        {"key": "meeting_date", "label": "Meeting (fecha real)", "type": "date"},
        {"key": "created", "label": "Creación (SQL)", "type": "date"},
        {"key": "client_name", "label": "Cuenta / contacto", "type": "string"},
        {"key": "origin", "label": "Origin", "type": "string"},
        {"key": "lead_life", "label": "Etapa (lead_life)", "type": "string"},
    ],
    "measures": [],
    "default_filters": {"periodo": "mes"},
    "compute": compute,
}
