"""Marketing · detalle del embudo. `stage`: 'mql' | 'sql' | 'cw'. Mismas filas que el embudo.

Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).
"""
from __future__ import annotations

from .mkt_mqls_by_origin import period_bounds


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    stage = str((filters or {}).get("stage") or "mql").strip().lower()
    ini, fin, _ = period_bounds(filters or {})
    if stage in ("cw", "close_win", "win"):
        src, field = mk.wins(ini, fin), "sql_date"
    elif stage == "sql":
        src, field = mk.sqls(ini, fin), "sql_date"
    else:
        src, field = mk.mqls(ini, fin), "mql_date"
    rows = [{
        "created": r[field],
        "client_name": r["client_name"],
        "origin": r["origin"],
        "lead_life": r["lead_life"] or "—",
    } for r in src]
    rows.sort(key=lambda r: r["client_name"])
    rows.sort(key=lambda r: r["created"], reverse=True)
    return rows


DATASET = {
    "key": "mkt_funnel_detail",
    "label": "Marketing · Detalle embudo (por etapa, live HubSpot)",
    "dimensions": [
        {"key": "created", "label": "Fecha (meeting / SQL)", "type": "date"},
        {"key": "client_name", "label": "Cuenta / contacto", "type": "string"},
        {"key": "origin", "label": "Origin", "type": "string"},
        {"key": "lead_life", "label": "Etapa actual", "type": "string"},
    ],
    "measures": [],
    "default_filters": {"stage": "mql", "periodo": "anio"},
    "compute": compute,
}
