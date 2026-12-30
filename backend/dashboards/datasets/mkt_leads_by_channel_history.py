"""Marketing · MQLs/SQLs por canal EN EL TIEMPO (multi-línea, una línea por canal).

`lead_type` (filtro): 'mql' | 'sql'. Quién cuenta y con qué fecha: `_mkt_contacts.py` (reglas de los gráficos de HubSpot de Marketing).
La periodicidad define la granularidad del eje X DENTRO
del período seleccionado:
  semana → días · mes → semanas · q/año → meses
Devuelve la grilla completa (buckets × canales) con value=0 donde no hay, para que
las líneas sean continuas.
"""
from __future__ import annotations

from datetime import date, timedelta

from .mkt_sqls_by_origin import period_bounds
from ._mkt_range import LABEL_RANGO

_MES_ES = ['', 'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']


def _gran(periodo) -> str:
    p = str(periodo or 'mes').strip().lower()
    if p in ('semana', 'week', 'w'):
        return 'day'
    if p in ('q', 'trimestre', 'quarter', 'anio', 'año', 'year', 'anual', 'ytd'):
        return 'month'
    return 'week'  # mes → semanal


def _trunc(d: date, unit: str) -> date:
    if unit == 'day':
        return d
    if unit == 'week':
        return d - timedelta(days=d.weekday())  # lunes (igual que DATE_TRUNC('week'))
    return date(d.year, d.month, 1)  # month


def _next(d: date, unit: str) -> date:
    if unit == 'day':
        return d + timedelta(days=1)
    if unit == 'week':
        return d + timedelta(days=7)
    return date(d.year + (1 if d.month == 12 else 0), 1 if d.month == 12 else d.month + 1, 1)


def _label(d: date, unit: str) -> str:
    if unit == 'month':
        return _MES_ES[d.month]
    return f"{d.day:02d}/{d.month:02d}"


def _spine(ini: date, fin: date, unit: str) -> list[date]:
    out, b = [], _trunc(ini, unit)
    while b <= fin:
        out.append(b)
        b = _next(b, unit)
    return out


def _counts(rows: list[dict], field: str, unit: str):
    counts, totals = {}, {}
    for r in rows:
        k = (_trunc(date.fromisoformat(r[field]), unit), r["origin"])
        counts[k] = counts.get(k, 0) + 1
        totals[r["origin"]] = totals.get(r["origin"], 0) + 1
    return counts, sorted(totals, key=lambda o: -totals[o])


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from . import _mkt_contacts as mk

    f = filters or {}
    lead_type = str(f.get('lead_type') or f.get('leadtype') or 'sql').strip().lower()
    ini, fin, label = period_bounds(f)
    unit = _gran(f.get('periodo'))
    if label == LABEL_RANGO:
        # Rango libre: la granularidad sale del largo (días / semanas / meses).
        span = (fin - ini).days
        unit = 'day' if span <= 14 else 'week' if span <= 120 else 'month'
    spine = _spine(ini, fin, unit)

    if lead_type in ('mql', 'mqls'):
        counts, origins = _counts(mk.mqls(ini, fin), "mql_date", unit)
    else:
        counts, origins = _counts(mk.sqls(ini, fin), "sql_date", unit)

    rows = []
    for o in origins:
        for b in spine:
            rows.append({
                "bucket_start": b.isoformat(),
                "bucket_label": _label(b, unit),
                "origin": o,
                "value": counts.get((b, o), 0),
                "period_label": label,
                "lead_type": lead_type,
            })
    return rows


DATASET = {
    "key": "mkt_leads_by_channel_history",
    "label": "Marketing · MQLs/SQLs por canal en el tiempo (multi-línea)",
    "dimensions": [
        {"key": "bucket_start", "label": "Bucket", "type": "date"},
        {"key": "bucket_label", "label": "Etiqueta", "type": "string"},
        {"key": "origin", "label": "Canal", "type": "string"},
    ],
    "measures": [{"key": "value", "label": "Cantidad", "type": "number"}],
    "default_filters": {"periodo": "anio", "lead_type": "sql"},
    "compute": compute,
}
