"""Marketing · SQLs por origin (HubSpot), ranking por período.

Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).

`period_bounds` y `_parse_date` los importan otros datasets del tab.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from ._now import today_ar
from ._mkt_range import range_bounds



def _parse_date(value):
    if not value:
        return None
    parts = str(value).strip().split("-")
    try:
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except (ValueError, TypeError):
        return None
    return None


# Etiqueta del período "semana vencida" — se compara en `_prev_bounds` de
# mkt_business_metrics para decidir cuánto retroceder. Si la cambiás, cambiá allá.
LABEL_SEMANA_VENCIDA = "Semana vencida"


def prev_full_week(corte: date) -> tuple[date, date]:
    """Semana COMPLETA anterior (Lun–Dom) a `corte`. MISMA fórmula que
    `okr_snapshot_routes._prev_full_week`, que es la que alimenta la columna semanal
    del sheet de OKRs: si los dos no coinciden, la card y el sheet dejan de reconciliar.
    Un `corte` en domingo sigue siendo semana EN CURSO → devuelve la anterior."""
    dom = corte - timedelta(days=corte.weekday() + 1)
    return dom - timedelta(days=6), dom


def period_bounds(filters: dict) -> tuple[date, date, str]:
    """(ini, fin=corte, label) para el período en curso a la fecha.

    `semana_vencida` es la excepción: NO termina en `corte` sino en el domingo
    anterior — es la semana ya cerrada, la que se reporta en el sheet de OKRs.
    """
    # Rango libre Desde/Hasta del tab (sólo con periodo=rango): `_mkt_range.py`.
    rng = range_bounds(filters)
    if rng is not None:
        return rng
    corte = (_parse_date(filters.get("corte")) or _parse_date(filters.get("hasta"))
             or today_ar())
    p = str(filters.get("periodo") or filters.get("period") or "mes").strip().lower()
    if p in ("semana_vencida", "semana-vencida", "semana_anterior", "prev_week", "last_week"):
        lun, dom = prev_full_week(corte)
        return lun, dom, LABEL_SEMANA_VENCIDA
    if p in ("semana", "week", "w"):
        return corte - timedelta(days=corte.weekday()), corte, "Semana"
    if p in ("q", "trimestre", "quarter"):
        q_month = ((corte.month - 1) // 3) * 3 + 1
        return date(corte.year, q_month, 1), corte, "Trimestre"
    if p in ("anio", "año", "year", "anual", "ytd"):
        return date(corte.year, 1, 1), corte, "Año"
    return date(corte.year, corte.month, 1), corte, "Mes"


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    ini, fin, label = period_bounds(filters)
    return mk.by_origin(mk.sqls(ini, fin), label)


DATASET = {
    "key": "mkt_sqls_by_origin",
    "label": "Marketing · SQLs por origin (live HubSpot, período)",
    "dimensions": [
        {"key": "origin", "label": "Origin", "type": "string"},
        {"key": "period_label", "label": "Período", "type": "string"},
    ],
    "measures": [
        {"key": "count", "label": "SQLs", "type": "number"},
        {"key": "share_pct", "label": "% del total", "type": "percent"},
        {"key": "total", "label": "Total SQLs", "type": "number"},
    ],
    "default_filters": {"periodo": "mes"},
    "compute": compute,
}
