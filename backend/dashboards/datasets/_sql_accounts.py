"""De dónde salen los SQLs: las cuentas del CRM + los negocios con SQL Date que no tienen cuenta.

La cuenta se crea recién cuando el negocio llega a la etapa SQL (`deal_to_hub.run`), así que uno
con la SQL Date cargada a mano que está en Intro Call, o que se perdió desde ahí, no tiene.
Decisión de la owner (2026-12-29): manda la SQL Date, no la etapa (casos Commited Staff y LeadIQ,
nov-2026: 11 en el dashboard contra 13 en «SQLs by BDR»).

`DEAL_ONLY_SQL`: una fila por negocio sin cuenta, con SQL Date desde el corte. Para no contar dos
veces: una por contacto (si no hay, por empresa; si no, por negocio) con la SQL Date mínima, y nada
que ya tenga cuenta con SQL con el mismo mail, o atada a otro negocio del mismo contacto o empresa
(C5 Restaurants tiene negocios repetidos). Lo usa también `dashboards/sqls_by_area.py`.

`SQL_ACCOUNTS`: reemplaza a `account` en `FROM {SQL_ACCOUNTS} a` y sirve con `SQL_ANCHOR`. Los
negocios sin cuenta llevan `account_id` NEGATIVO (-id del negocio): cuentan como SQL y nunca
matchean una opportunity, o sea que en las tasas suman sólo al denominador. Si una card necesita
otra columna de `account`, agregarla en las dos mitades.

Sin signos de porcentaje en el SQL: psycopg2 los leería como placeholder.
"""
from __future__ import annotations

from prospecting.panels import INTERNAL_DOMAINS
from utils.hubspot_opportunities import PIPELINE_SALES_LEAD

from ._sql_anchor import SQL_ANCHOR, SQL_CUTOVER

_DOMAINS = ", ".join(f"'{d}'" for d in INTERNAL_DOMAINS)
_SELLER = "CASE d.pipeline_key " + " ".join(
    f"WHEN '{k}' THEN '{v}'" for k, v in PIPELINE_SALES_LEAD.items() if v) + " END"

DEAL_ONLY_SQL = f"""(
    SELECT DISTINCT ON (COALESCE('c' || k.contact_id, 'e' || k.company_id, 'd' || k.id)) k.*
      FROM (
        SELECT d.id, d.name AS client_name, d.company_id, d.pipeline_key, d.stage_key,
               NULLIF(d.props->>'sql_date', '')::date AS sql_d,
               {_SELLER} AS seller,
               ct.id AS contact_id, ct.first_name, ct.last_name,
               LOWER(NULLIF(TRIM(ct.email), '')) AS email,
               COALESCE(NULLIF(TRIM(ct.props->>'conversion_channel'), ''),
                        NULLIF(TRIM(d.props->>'conversion_channel'), '')) AS channel,
               COALESCE(NULLIF(TRIM(ct.props->>'origin'), ''),
                        NULLIF(TRIM(d.props->>'origin'), '')) AS origin
          FROM prospect_deals d
          LEFT JOIN LATERAL (
              SELECT c.* FROM prospect_deal_contacts dc
                JOIN prospect_contacts c ON c.id = dc.contact_id AND NOT c.is_dummy
               WHERE dc.deal_id = d.id
               ORDER BY c.id LIMIT 1
          ) ct ON TRUE
         WHERE d.account_id IS NULL AND NOT d.is_dummy
           AND NULLIF(d.props->>'sql_date', '')::date >= DATE '{SQL_CUTOVER}'
      ) k
     WHERE (k.email IS NULL OR SPLIT_PART(k.email, '@', 2) NOT IN ({_DOMAINS}))
       AND NOT EXISTS (
           SELECT 1 FROM account a
            WHERE {SQL_ANCHOR} IS NOT NULL AND LOWER(TRIM(a.mail)) = k.email)
       AND NOT EXISTS (
           SELECT 1 FROM prospect_deals o
             JOIN account a ON a.account_id = o.account_id
             LEFT JOIN prospect_deal_contacts oc ON oc.deal_id = o.id
            WHERE {SQL_ANCHOR} IS NOT NULL
              AND (o.company_id = k.company_id OR oc.contact_id = k.contact_id))
     ORDER BY COALESCE('c' || k.contact_id, 'e' || k.company_id, 'd' || k.id), k.sql_d, k.id
)"""

SQL_ACCOUNTS = f"""(
    SELECT account_id::bigint AS account_id, client_name, name, surname, mail, conversion_channel,
           where_come_from, account_manager, vintti_internal, sql_meeting_date, sql_date
      FROM account
    UNION ALL
    SELECT -u.id::bigint, u.client_name, u.first_name, u.last_name, u.email, u.channel,
           u.origin, u.seller, FALSE, NULL::date, u.sql_d
      FROM {DEAL_ONLY_SQL} u
)"""
