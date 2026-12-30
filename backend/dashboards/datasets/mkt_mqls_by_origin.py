"""Marketing · MQLs por origin (HubSpot), ranking por período.

Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from ._now import today_ar
from ._mkt_range import range_bounds



def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    parts = raw.split("-")
    try:
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        if len(parts) == 2:
            return date(int(parts[0]), int(parts[1]), 1)
    except (ValueError, TypeError):
        return None
    return None


def period_bounds(filters: dict) -> tuple[date, date, str]:
    """(ini, fin=corte, label) para el período en curso a la fecha. Espejo de
    mkt_sqls_by_origin.period_bounds."""
    # Rango libre Desde/Hasta del tab (sólo con periodo=rango): `_mkt_range.py`.
    rng = range_bounds(filters)
    if rng is not None:
        return rng
    corte = (_parse_date(filters.get("corte")) or _parse_date(filters.get("hasta"))
             or today_ar())
    p = str(filters.get("periodo") or filters.get("period") or "mes").strip().lower()
    if p in ("semana", "week", "w"):
        return corte - timedelta(days=corte.weekday()), corte, "Semana"
    if p in ("q", "trimestre", "quarter"):
        q_month = ((corte.month - 1) // 3) * 3 + 1
        return date(corte.year, q_month, 1), corte, "Trimestre"
    if p in ("anio", "año", "year", "anual", "ytd"):
        return date(corte.year, 1, 1), corte, "Año"
    return date(corte.year, corte.month, 1), corte, "Mes"


def _parse_hs_date_ms(raw) -> date | None:
    """date_of_meeting_scheduled puede venir como epoch-millis (str/int) o ISO."""
    if raw in (None, ""):
        return None
    s = str(raw).strip()
    if s.isdigit():
        try:
            return datetime.fromtimestamp(int(s) / 1000, tz=timezone.utc).date()
        except (ValueError, OverflowError, OSError):
            return None
    return _parse_date(s.split("T")[0])


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    ini, fin, label = period_bounds(filters)
    return mk.by_origin(mk.mqls(ini, fin), label)


DATASET = {
    "key": "mkt_mqls_by_origin",
    "label": "Marketing · MQLs por origin (live HubSpot, período)",
    "dimensions": [
        {"key": "origin", "label": "Origin", "type": "string"},
        {"key": "period_label", "label": "Período", "type": "string"},
    ],
    "measures": [
        {"key": "count", "label": "MQLs", "type": "number"},
        {"key": "share_pct", "label": "% del total", "type": "percent"},
        {"key": "total", "label": "Total MQLs", "type": "number"},
    ],
    "default_filters": {"periodo": "mes"},
    "compute": compute,
}
