"""Marketing · Embudo MQL → SQL → Close Win (HubSpot).

Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).
Cada etapa va con su propia fecha (MQL: se agendó; SQL y Close Win: la SQL Date), así cuadra con
sus cards; en períodos cortos SQL puede superar a MQL. Close Win = SQL del período cuya
cuenta tiene una opp en Close Win en el Hub (no el Lead Life, que queda viejo).

Los sets de Lead Life de acá abajo los usan los datasets de Sales, no este embudo.
"""
from __future__ import annotations


from .mkt_mqls_by_origin import period_bounds

# DQL (descalificados) se EXCLUYE del embudo (no son conversiones reales).
_WON = {"active client", "inactive client"}
# SQL = llegó a SQL y calificó (sin los Closed Lost).
_REACHED_SQL = _WON | {"sql (ae)"}
# MQL = agendó reunión: SÍ incluye los que después se perdieron (Closed Lost) o avanzaron.
_REACHED_MQL = _REACHED_SQL | {"mql (ae)", "closed lost"}
# Valores exactos de lead_life que cuentan en el embudo — para acotar el search.
_IN_VALUES = ["MQL (AE)", "SQL (AE)", "Active Client", "Inactive Client", "Closed Lost"]


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    ini, fin, label = period_bounds(filters)
    mql, sqlc = len(mk.mqls(ini, fin)), len(mk.sqls(ini, fin))
    cw = len(mk.wins(ini, fin))

    return [{
        "mql": mql,
        "sql": sqlc,
        "close_win": cw,
        "sql_pct": round(100.0 * sqlc / mql, 1) if mql else None,
        "cw_pct": round(100.0 * cw / sqlc, 1) if sqlc else None,
        "cw_of_mql_pct": round(100.0 * cw / mql, 1) if mql else None,
        "period_label": label,
    }]


DATASET = {
    "key": "mkt_funnel_mql_sql_cw",
    "label": "Marketing · Embudo MQL → SQL → Close Win (live HubSpot)",
    "dimensions": [
        {"key": "period_label", "label": "Período", "type": "string"},
    ],
    "measures": [
        {"key": "mql", "label": "MQL (AE)", "type": "number"},
        {"key": "sql", "label": "SQL (AE)", "type": "number"},
        {"key": "close_win", "label": "Close Win", "type": "number"},
        {"key": "sql_pct", "label": "MQL→SQL %", "type": "percent"},
        {"key": "cw_pct", "label": "SQL→CW %", "type": "percent"},
        {"key": "cw_of_mql_pct", "label": "MQL→CW %", "type": "percent"},
    ],
    "default_filters": {"periodo": "anio"},
    "compute": compute,
}
