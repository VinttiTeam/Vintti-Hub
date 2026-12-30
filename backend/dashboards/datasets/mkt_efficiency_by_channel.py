"""Marketing · Eficiencia por canal — COHORTE POR SQL (def HubSpot), por origin / período.

Una fila por canal (origin = where_come_from normalizado). La COHORTE son los
SQLs de
Marketing del período (`_mkt_contacts.py`, igual que las cards). Esos contactos se mapean a sus
cuentas (`account.hubspot_contact_id`) y medimos qué pasó con ellas (outcomes
acumulados a hoy, Postgres):

  - sqls        → tamaño de la cohorte (contactos que llegaron a SQL en el período).
  - clients     → cuántas de esas CUENTAS se volvieron cliente (≥1 Close Win, ever).
  - net_rev     → fee de Vintti (Staffing ho.fee + Recruiting ho.revenue) de los
                  Close Win de esas cuentas.
  - close_rate  → win rate de lo DECIDIDO de la cohorte: Close Win ÷ (Close Win +
                  solo Closed Lost), a nivel cuenta. + ratio "won/decided".
  - cltv_months → vida promedio real en meses (Staffing) de esas cuentas.

OJO: cohortes recientes (semana/mes) se ven inmaduras porque los deals tardan meses
en cerrar; mirá Q / Año para conversión madura. clients ≤ sqls (sqls cuenta
contactos; clients cuenta cuentas ganadas).
"""
from __future__ import annotations

from collections import Counter

from .mkt_sqls_by_origin import period_bounds


def _cohort(ini, fin) -> tuple[list[tuple[str, str]], Counter]:
    """([(contact_id, origin)] de los SQL, MQLs por origin) del período: `_mkt_contacts.py`."""
    from . import _mkt_contacts as mk

    return ([(r["contact_id"], r["origin"]) for r in mk.sqls(ini, fin)],
            Counter(r["origin"] for r in mk.mqls(ini, fin)))


# Outcomes (a hoy) por cuenta, para un set de account_ids dado.
_OUTCOMES_SQL = """
    WITH ids AS (
      SELECT aid AS account_id
      FROM UNNEST(%(aids)s::int[]) AS aid
      LEFT JOIN account a ON a.account_id = aid
      WHERE COALESCE(a.vintti_internal, FALSE) = FALSE
    ),
    opp_agg AS (
      SELECT i.account_id,
             BOOL_OR(TRIM(o.opp_stage) = 'Close Win')                      AS won,
             BOOL_OR(TRIM(o.opp_stage) IN ('Close Win', 'Closed Lost'))     AS decided
      FROM ids i JOIN opportunity o ON o.account_id = i.account_id
      GROUP BY i.account_id
    ),
    rev_per_opp AS (
      SELECT i.account_id, o.opportunity_id,
             COALESCE(SUM(CASE WHEN o.opp_model = 'Recruiting' THEN COALESCE(ho.revenue, 0)
                               ELSE COALESCE(ho.fee, 0) END), 0)::numeric AS rev
      FROM ids i
      JOIN opportunity o ON o.account_id = i.account_id
        AND TRIM(o.opp_stage) = 'Close Win' AND o.opp_model IN ('Staffing', 'Recruiting')
      LEFT JOIN hire_opportunity ho ON ho.opportunity_id = o.opportunity_id
      GROUP BY i.account_id, o.opportunity_id
    ),
    rev AS (SELECT account_id, SUM(rev)::numeric AS net_rev FROM rev_per_opp GROUP BY account_id),
    hires AS (
      SELECT i.account_id,
             CASE WHEN ho.carga_active IS NOT NULL THEN ho.carga_active::date
                  ELSE NULLIF(ho.start_date::text, '')::date END AS start_d,
             CASE WHEN ho.carga_inactive IS NOT NULL THEN ho.carga_inactive::date
                  WHEN NULLIF(ho.end_date::text, '') IS NULL THEN NULL
                  ELSE ho.end_date::date END AS end_d
      FROM ids i
      JOIN hire_opportunity ho ON ho.account_id = i.account_id
      JOIN opportunity o ON o.opportunity_id = ho.opportunity_id
      WHERE TRIM(o.opp_stage) = 'Close Win' AND o.opp_model = 'Staffing'
    ),
    life AS (
      -- R6: lifetime = meses calendario ACTIVOS distintos (overlap), igual que
      -- client_lifetime_avg. Antes usaba AGE(MIN start, MAX end) (incluía huecos).
      SELECT account_id,
             COUNT(DISTINCT DATE_TRUNC('month', gs)::date)::int AS lifetime_months
      FROM hires
      CROSS JOIN LATERAL generate_series(
        DATE_TRUNC('month', start_d),
        DATE_TRUNC('month', COALESCE(end_d, CURRENT_DATE)),
        interval '1 month'
      ) gs
      WHERE start_d IS NOT NULL
      GROUP BY account_id
    )
    SELECT i.account_id,
           COALESCE(oa.won, false)      AS won,
           COALESCE(oa.decided, false)  AS decided,
           COALESCE(r.net_rev, 0)       AS net_rev,
           l.lifetime_months            AS lifetime_months
    FROM ids i
    LEFT JOIN opp_agg oa ON oa.account_id = i.account_id
    LEFT JOIN rev     r  ON r.account_id  = i.account_id
    LEFT JOIN life    l  ON l.account_id  = i.account_id;
"""


def compute(filters: dict, *_args, **_kwargs) -> list[dict]:
    from db import get_connection

    ini, fin, label = period_bounds(filters)
    cohort, mql_by_origin = _cohort(ini, fin)   # sql_contacts [(contact_id, origin)], mqls por origin
    sqls = Counter(o for _, o in cohort)        # contactos SQL por origin

    acc_origin = {}                              # account_id -> origin (de su contacto SQL)
    out = {}                                     # account_id -> outcomes
    cids = [cid for cid, _ in cohort if cid]
    if cids:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT hubspot_contact_id, account_id FROM account "
                "WHERE hubspot_contact_id = ANY(%s)",
                (cids,),
            )
            c2a = {str(hcid): aid for hcid, aid in cur.fetchall()}
            for cid, o in cohort:
                aid = c2a.get(str(cid))
                if aid is not None and aid not in acc_origin:
                    acc_origin[aid] = o
            aids = list(acc_origin.keys())
            if aids:
                cur.execute(_OUTCOMES_SQL, {"aids": aids})
                cols = [d[0] for d in cur.description]
                for row in cur.fetchall():
                    rd = dict(zip(cols, row))
                    out[rd["account_id"]] = rd
            cur.close()
        finally:
            conn.close()

    # Agregar outcomes por origin (a nivel cuenta).
    agg: dict[str, dict] = {}
    for aid, o in acc_origin.items():
        a = agg.setdefault(o, {"clients": 0, "net_rev": 0.0, "life": [], "won": 0, "decided": 0})
        od = out.get(aid, {})
        if od.get("won"):
            a["clients"] += 1
            a["won"] += 1
        if od.get("decided"):
            a["decided"] += 1
        a["net_rev"] += float(od.get("net_rev") or 0)
        if od.get("lifetime_months") is not None:
            a["life"].append(od["lifetime_months"])

    rows = []
    # Unión: canales con MQL (agendado en el período) Y/O con SQL (meeting en el
    # período). Con anclas distintas, un canal puede tener SQL sin MQL en el período.
    for o in set(mql_by_origin) | set(sqls):
        a = agg.get(o, {})
        won, dec, life = a.get("won", 0), a.get("decided", 0), a.get("life", [])
        rows.append({
            "origin": o,
            "mql": mql_by_origin[o],
            "sqls": sqls.get(o, 0),
            "clients": a.get("clients", 0),
            "net_rev": round(a.get("net_rev", 0.0)),
            "cltv_months": round(sum(life) / len(life), 1) if life else None,
            "close_rate": round(won * 100.0 / dec, 1) if dec else None,
            "ratio": f"{won}/{dec}",
            "period_label": label,
        })
    rows.sort(key=lambda r: (-r["mql"], -r["sqls"], -r["clients"], r["origin"]))
    return rows


DATASET = {
    "key": "mkt_efficiency_by_channel",
    "label": "Marketing · Eficiencia por canal (cohorte por SQL, período)",
    "dimensions": [
        {"key": "origin", "label": "Canal", "type": "string"},
        {"key": "period_label", "label": "Período", "type": "string"},
    ],
    "measures": [
        {"key": "mql", "label": "MQL", "type": "number"},
        {"key": "sqls", "label": "SQLs", "type": "number"},
        {"key": "clients", "label": "Clients", "type": "number"},
        {"key": "net_rev", "label": "Net rev.", "type": "currency"},
        {"key": "cltv_months", "label": "CLTV (meses)", "type": "number"},
        {"key": "close_rate", "label": "Tasa cierre", "type": "percent"},
        {"key": "ratio", "label": "CW / Total", "type": "string"},
    ],
    "default_filters": {"periodo": "mes"},
    "compute": compute,
}
