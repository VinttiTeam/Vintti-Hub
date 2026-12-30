"""Los MQLs y SQLs de Marketing: UNA lista, de la que salen todas las cards del tab.

Reglas de los dos gráficos de «The Vintti panel» de HubSpot (pedido de Lu Frey, encargada de
Marketing, y la owner, 2026-12-30). En los dos: MQL Source ∈ {Inbound MQL, Event MQL} y sin los
contactos marcados Vintti AI (`vintti_ai` = true).

  - MQL · «Date of Meeting Scheduled (MQLs) - By MQL Source»: Date of Meeting Scheduled en el
    período, Lead Life distinto de DQL (cualquier otra etapa cuenta) y Meeting Date & Time conocido.
  - SQL · «Total SQLs by MQL Source»: la SQL Date (Deal) de sus negocios en el período, la mínima
    si tiene varios. No mira el Lead Life: un SQL que se perdió sigue siendo SQL.

Close Win (embudo): la cuenta del Hub atada al contacto tiene una opp en Close Win. No el Lead Life:
queda viejo (2026-12-30: 8 clientes con cierre seguían en MQL (AE) o SQL (AE)).

No se mira el Origin para decidir quién es de Marketing (sólo agrupa por canal): el gráfico cuenta
un Inbound MQL aunque su Origin sea Outbound.

HubSpot tiene la SQL Date cargada desde 2026 (de 2025 hay 9, ninguna de Marketing): los SQL de
Marketing empiezan en 2026, igual que el gráfico.
"""
from __future__ import annotations

import os
from datetime import date

from ._marketing_scope import ACCOUNT_CONTACT_LINKS, MARKETING_MQL_SOURCES, is_marketing_mql_source

try:
    from backend.utils import shared_cache  # type: ignore
except ImportError:
    from utils import shared_cache  # type: ignore


_CACHE_TTL_SECONDS = 300
# Bump si cambian las reglas o la forma de las filas: el cache vive en Postgres y sobrevive deploys.
_CACHE_KEY = "mkt_contacts__v3"


def _sql_date_by_contact(client) -> dict[str, date]:
    """{contact_id: SQL Date (Deal) mínima de sus negocios}."""
    from utils import hubspot_opportunities as ho
    from ._sql_hubspot import EXCLUDED_DEAL_IDS, _associations
    from .mkt_mqls_by_origin import _parse_hs_date_ms

    prop = ho.resolve_opportunity_property_map(client).get("sql_date") or "sql_date_deal"
    deals = {}
    for d in client.search_deals(
        [{"propertyName": prop, "operator": "HAS_PROPERTY"}], extra_properties=[prop],
    ):
        when = _parse_hs_date_ms((d.get("properties") or {}).get(prop))
        if when is not None and str(d.get("id")) not in EXCLUDED_DEAL_IDS:
            deals[str(d.get("id"))] = when
    out: dict[str, date] = {}
    for deal_id, contact_ids in _associations(client, "deals", "contacts", sorted(deals)).items():
        for cid in contact_ids:
            out[cid] = min(deals[deal_id], out.get(cid, deals[deal_id]))
    return out


def _won_accounts() -> dict[str, int]:
    """{contact_id de HubSpot: su cuenta del Hub con alguna opp en Close Win}."""
    from db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT TRIM(c.hubspot_contact_id), MIN(l.account_id)
              FROM {ACCOUNT_CONTACT_LINKS} l
              JOIN prospect_contacts c ON c.id = l.contact_id
              JOIN account a ON a.account_id = l.account_id
              JOIN opportunity o ON o.account_id = l.account_id
             WHERE TRIM(o.opp_stage) = 'Close Win'
               AND COALESCE(a.vintti_internal, FALSE) = FALSE
               AND NULLIF(TRIM(c.hubspot_contact_id), '') IS NOT NULL
             GROUP BY 1
            """
        )
        out = dict(cur.fetchall())
        cur.close()
    finally:
        conn.close()
    return out


def _fetch() -> list[dict]:
    from utils.hubspot import HubSpotClient
    from routes.hubspot_routes import (
        _resolve_account_property_maps, _first_mapped_value, _normalize_lead_source,
    )
    from .mkt_mqls_by_origin import _parse_hs_date_ms

    env = os.environ.get
    lead_life_prop = (env("HUBSPOT_LEAD_LIFE_PROPERTY") or "lead_life").strip()
    scheduled_prop = (env("HUBSPOT_MQL_ANCHOR_PROPERTY") or "date_of_meeting_scheduled").strip()
    meeting_prop = (env("HUBSPOT_MEETING_DATETIME_PROPERTY") or "meeting_date___time").strip()
    lost_prop = (env("HUBSPOT_MQL_LOST_REASON_PROPERTY") or "mql_ae_lost_reason").strip()

    client = HubSpotClient()
    pm = _resolve_account_property_maps(client)
    contact_map = pm.get("contacts") or {}
    labels = {"inbound mql": "Inbound MQL", "event mql": "Event MQL"}
    contacts = client.search_contacts(
        [{"propertyName": "mql_source", "operator": "IN",
          "values": [labels[s] for s in MARKETING_MQL_SOURCES]}],
        extra_properties=[
            lead_life_prop, scheduled_prop, meeting_prop, lost_prop, "mql_source", "vintti_ai",
            contact_map.get("where_come_from") or "origin", contact_map.get("client_name") or "company",
        ],
    )
    sql_dates = _sql_date_by_contact(client)
    won = _won_accounts()

    rows = []
    for c in contacts:
        p = c.get("properties") or {}
        if not is_marketing_mql_source(p.get("mql_source")):
            continue
        if str(p.get("vintti_ai") or "").strip().lower() == "true":
            continue
        cid = str(c.get("id") or "").strip()
        lead_life = str(p.get(lead_life_prop) or "").strip()
        scheduled = _parse_hs_date_ms(p.get(scheduled_prop))
        meeting = _parse_hs_date_ms(p.get(meeting_prop))

        mql_d = scheduled if lead_life.lower() != "dql" and meeting is not None else None
        sql_d = sql_dates.get(cid)
        if mql_d is None and sql_d is None:
            continue

        origin = _normalize_lead_source(_first_mapped_value(pm, "where_come_from", contact=c))
        name = (
            _first_mapped_value(pm, "client_name", contact=c)
            or " ".join(x for x in [p.get("firstname") or "", p.get("lastname") or ""] if x).strip()
            or p.get("email")
            or "—"
        )
        created = _parse_hs_date_ms(p.get("createdate"))
        rows.append({
            "contact_id": cid,
            "mql_date": mql_d.isoformat() if mql_d else "",
            "sql_date": sql_d.isoformat() if sql_d else "",
            "created": created.isoformat() if created else "",
            "scheduled": scheduled.isoformat() if scheduled else "",
            "meeting": meeting.isoformat() if meeting else "",
            "client_name": str(name),
            "origin": str(origin or "").strip() or "(Sin origen)",
            "lead_life": lead_life,
            "won_account": won.get(cid),
            "lost_reason": p.get(lost_prop) or "",
        })
    return rows


def _all() -> list[dict]:
    hit, rows = shared_cache.get(_CACHE_KEY)
    if not hit:
        rows = _fetch()
        shared_cache.set(_CACHE_KEY, rows, _CACHE_TTL_SECONDS)
    return rows


def _between(field: str, ini, fin) -> list[dict]:
    lo = ini.isoformat() if ini else "0000"
    hi = fin.isoformat() if fin else "9999"
    return [r for r in _all() if r[field] and lo <= r[field] <= hi]


def mqls(ini=None, fin=None) -> list[dict]:
    """MQLs de Marketing con `mql_date` en [ini, fin] (sin fechas: todos)."""
    return _between("mql_date", ini, fin)


def sqls(ini=None, fin=None) -> list[dict]:
    """SQLs de Marketing con `sql_date` en [ini, fin] (sin fechas: todos)."""
    return _between("sql_date", ini, fin)


def wins(ini=None, fin=None) -> list[dict]:
    """SQLs del período que son cliente, UNO por cuenta: si dos contactos de la misma cuenta
    fueron SQL (Linen Fresh Laundry), queda el primero."""
    first: dict[int, dict] = {}
    for r in sqls():
        acc = r["won_account"]
        if acc and (acc not in first or r["sql_date"] < first[acc]["sql_date"]):
            first[acc] = r
    keep = {r["contact_id"] for r in first.values()}
    return [r for r in sqls(ini, fin) if r["contact_id"] in keep]


def by_origin(rows: list[dict], label: str) -> list[dict]:
    """Ranking por origin: count, share_pct, total."""
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["origin"]] = counts.get(r["origin"], 0) + 1
    total = len(rows)
    out = [{
        "origin": o, "count": n, "share_pct": round(100.0 * n / total, 1),
        "total": total, "period_label": label,
    } for o, n in counts.items()]
    out.sort(key=lambda r: (-r["count"], r["origin"]))
    return out
