"""SQLs by Area — sub-pestaña «SQLs» del Management Dashboard (docs/dashboard.html).

Todos los SQLs de la empresa en un solo panel, partidos por área. Devuelve FILAS a nivel
registro (como los Paneles de Prospecting): el front agrupa por período y por área, así la
barra, la celda y el detalle salen de las mismas filas.

Áreas (decisión de la owner, 2026-12-14):
  - Sales / MKT / Otros (desde 2026-12-30): una fila por CONTACTO con SQL Date en algún negocio
    (la mínima), sin mirar etapa ni si tiene cuenta: la misma regla que la pestaña Marketing
    (`datasets/_mkt_contacts.py`) y que el gráfico «Total SQLs by MQL Source» de HubSpot. Ver
    `_deal_rows`. La SQL Date está cargada desde 2026; antes sale de la cuenta (`_old_account_rows`).
    El área sale del **Conversion Channel**: «Outbound…» = Sales, canales de marketing = MKT, el
    resto (Referral, Import, NA, Other, vacío) = Otros. Cada fila trae además `origin` y
    `area_origin` (misma regla sobre el Origin): el selector del front elige cuál usar. Sólo esas
    dos opciones (la owner). Sales aplica además los filtros del panel «SQLs by BDR»
    (`prospecting/panels.py::sqls_by_bdr`: Scheduled By de un BDR y reunión conocida); el Outbound
    que no los cumple va a Otros. Por canal, Sales = el panel; por Origin, MKT = Marketing. Un contacto Vintti AI no suma en MKT (va a Otros), como en Marketing.
  - AM: la regla de la card «New opportunities by AM» (`datasets/new_opps_am_detail.py`).
    Si cambia una de las dos reglas de origen, revisar ésta.
"""
from __future__ import annotations

from datetime import date

from dashboards.datasets._am_scope import am_history
from dashboards.datasets._sql_accounts import _SELLER
from dashboards.datasets._sql_anchor import SQL_ANCHOR
from prospecting.panels import EXCLUDED_SCHEDULERS, INTERNAL_DOMAINS, _person_name_sql

# Desde cuándo los negocios tienen SQL Date.
SQL_DATE_SINCE = date(2026, 1, 1)

AREAS = ("AM", "Sales", "MKT", "Otros")

# Conversion Channel → MKT (opciones de `prospecting/contact_fields.py`).
MKT_CHANNELS = (
    "website organic", "social media", "ai", "webinar", "paid media", "event",
    "email marketing", "newsletter", "press action",
)


def area_of(channel) -> str:
    """Área de un Conversion Channel o de un Origin (misma regla para los dos)."""
    c = (channel or "").strip().lower()
    if c.startswith("outbound"):
        return "Sales"
    if c in MKT_CHANNELS:
        return "MKT"
    return "Otros"


def _names(cur, emails) -> dict:
    emails = sorted(emails)
    if not emails:
        return {}
    cur.execute(
        f"SELECT e, {_person_name_sql('e')} AS name FROM UNNEST(%s::text[]) AS t(e)",
        (emails,),
    )
    return {r["e"]: r["name"] for r in cur.fetchall()}


def _am_rows(cur, date_from: date, date_to: date) -> list:
    """Misma regla que `new_opps_am_detail.query()`, con el rango Desde/Hasta."""
    cur.execute(
        """
        SELECT o.opportunity_id,
               COALESCE(a.client_name, '')            AS client_name,
               COALESCE(o.opp_position_name, '')      AS position_name,
               COALESCE(o.opp_model, '')              AS opp_model,
               COALESCE(o.opp_stage, '')              AS stage,
               LOWER(TRIM(o.opp_sales_lead))          AS am_email,
               COALESCE(NULLIF(o.nda_signature_or_start_date::text, '')::date,
                        NULLIF(o.opp_close_date::text, '')::date) AS opened
          FROM opportunity o
          LEFT JOIN account a ON a.account_id = o.account_id
         WHERE o.opp_type = 'New'
           AND COALESCE(a.vintti_internal, FALSE) = FALSE
           AND TRIM(LOWER(o.opp_stage)) <> 'closed lost'
           AND TRIM(LOWER(o.opp_sales_lead)) = ANY(%s)
           AND COALESCE(NULLIF(o.nda_signature_or_start_date::text, '')::date,
                        NULLIF(o.opp_close_date::text, '')::date) BETWEEN %s AND %s
         ORDER BY opened, o.opportunity_id
        """,
        (list(am_history()), date_from, date_to),
    )
    rows = [dict(r) for r in cur.fetchall()]
    names = _names(cur, {r["am_email"] for r in rows if r["am_email"]})
    out = []
    for r in rows:
        d = r["opened"].isoformat() if r["opened"] else None
        out.append({
            "area": "AM",
            "date": d,
            "who": r["client_name"],
            "what": r["position_name"],
            "model": r["opp_model"],
            "stage": r["stage"],
            "channel": "",
            "origin": "",
            "area_origin": "AM",
            "owner": names.get(r["am_email"], r["am_email"] or ""),
            "opportunity_id": r["opportunity_id"],
        })
    return out


def _sql_row(r: dict, names: dict) -> dict:
    areas = [area_of(r["channel"]), area_of(r["origin"])]
    if r.get("vintti_ai"):
        areas = ["Otros" if a == "MKT" else a for a in areas]
    # Sales = el panel «SQLs by BDR». Por canal, exactamente sus contactos; por Origin, los de
    # Origin Outbound que el panel cuenta. Las filas viejas (sin negocio) no traen `in_panel`.
    if "in_panel" in r:
        if r["in_panel"]:
            areas[0] = "Sales"
        areas = ["Otros" if a == "Sales" and not r["in_panel"] else a for a in areas]
    return {
        "area": areas[0],
        "date": r["sql_d"].isoformat(),
        "who": r["client_name"] or "",
        "what": r["contact"] or r["email"] or "",
        "model": "",
        "stage": r["stage"] or "",
        "channel": r["channel"] or "",
        "origin": r["origin"] or "",
        "area_origin": areas[1],
        "owner": names.get(r["seller"], r["seller"] or ""),
        "account_id": r["account_id"],
    }


def _deal_rows(cur, date_from: date, date_to: date) -> list:
    """Un SQL por contacto: la SQL Date mínima de sus negocios, desde SQL_DATE_SINCE."""
    cur.execute(
        f"""
        WITH first_deal AS (
            SELECT DISTINCT ON (dc.contact_id) dc.contact_id, d.*,
                   NULLIF(d.props->>'sql_date', '')::date AS sql_d
              FROM prospect_deals d
              JOIN prospect_deal_contacts dc ON dc.deal_id = d.id
             WHERE NOT d.is_dummy AND NULLIF(d.props->>'sql_date', '') IS NOT NULL
             ORDER BY dc.contact_id, NULLIF(d.props->>'sql_date', '')::date,
                      (d.account_id IS NULL), d.id
        )
        SELECT f.sql_d, a.account_id,
               COALESCE(NULLIF(TRIM(a.client_name), ''), NULLIF(TRIM(co.name), ''), f.name) AS client_name,
               TRIM(CONCAT_WS(' ', ct.first_name, ct.last_name)) AS contact,
               ct.email,
               COALESCE(NULLIF(TRIM(ct.props->>'conversion_channel'), ''),
                        NULLIF(TRIM(f.props->>'conversion_channel'), ''),
                        NULLIF(TRIM(a.conversion_channel), '')) AS channel,
               COALESCE(NULLIF(TRIM(ct.props->>'origin'), ''),
                        NULLIF(TRIM(f.props->>'origin'), ''),
                        NULLIF(TRIM(a.where_come_from), '')) AS origin,
               LOWER(TRIM(COALESCE(ct.props->>'vintti_ai', ''))) = 'true' AS vintti_ai,
               (NULLIF(ct.props->>'scheduled_by', '') IS NOT NULL
                AND LOWER(ct.props->>'scheduled_by') <> ALL(%s)
                AND NULLIF(ct.props->>'meeting_datetime', '') IS NOT NULL) AS in_panel,
               COALESCE(NULLIF(TRIM(a.account_status), ''), st.label, f.stage_key) AS stage,
               COALESCE(LOWER(NULLIF(TRIM(a.account_manager), '')), {_SELLER.replace("d.", "f.")}) AS seller
          FROM first_deal f
          JOIN prospect_contacts ct ON ct.id = f.contact_id AND NOT ct.is_dummy
          LEFT JOIN prospect_companies co ON co.id = ct.company_id
          LEFT JOIN account a ON a.account_id = f.account_id
          LEFT JOIN prospect_deal_stages st
            ON st.pipeline_key = f.pipeline_key AND st.stage_key = f.stage_key
         WHERE f.sql_d BETWEEN %s AND %s
           AND COALESCE(a.vintti_internal, FALSE) = FALSE
           AND COALESCE(SPLIT_PART(LOWER(TRIM(ct.email)), '@', 2), '') <> ALL(%s)
         ORDER BY f.sql_d, client_name
        """,
        (list(EXCLUDED_SCHEDULERS), max(date_from, SQL_DATE_SINCE), date_to, list(INTERNAL_DOMAINS)),
    )
    rows = [dict(r) for r in cur.fetchall()]
    names = _names(cur, {r["seller"] for r in rows if r["seller"]})
    return [_sql_row(r, names) for r in rows]


def _old_account_rows(cur, date_from: date, date_to: date) -> list:
    """Antes de SQL_DATE_SINCE los negocios no tienen SQL Date: la fecha y el canal de la cuenta."""
    cur.execute(
        f"""
        SELECT a.account_id, a.client_name, a.mail AS email,
               TRIM(CONCAT_WS(' ', NULLIF(a.name, ''), NULLIF(a.surname, ''))) AS contact,
               NULLIF(TRIM(a.conversion_channel), '') AS channel,
               NULLIF(TRIM(a.where_come_from), '') AS origin,
               NULLIF(TRIM(a.account_status), '') AS stage,
               LOWER(NULLIF(TRIM(a.account_manager), '')) AS seller,
               {SQL_ANCHOR} AS sql_d
          FROM account a
         WHERE COALESCE(a.vintti_internal, FALSE) = FALSE
           AND {SQL_ANCHOR} BETWEEN %s AND %s AND {SQL_ANCHOR} < %s
         ORDER BY sql_d, a.client_name
        """,
        (date_from, date_to, SQL_DATE_SINCE),
    )
    rows = [dict(r) for r in cur.fetchall()]
    names = _names(cur, {r["seller"] for r in rows if r["seller"]})
    return [_sql_row(r, names) for r in rows]


def rows(cur, date_from: date, date_to: date) -> dict:
    am = _am_rows(cur, date_from, date_to)
    sqls = _old_account_rows(cur, date_from, date_to) + _deal_rows(cur, date_from, date_to)
    return {
        "rows": sorted(am + sqls, key=lambda r: (r["date"] or "", r["area"])),
        "areas": list(AREAS),
        "definition": {
            "mkt_channels": list(MKT_CHANNELS),
            "sql_date_since": SQL_DATE_SINCE.isoformat(),
        },
    }
