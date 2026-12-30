"""Marketing scope = cohorte de contactos MQL/SQL.

Filtro OFICIAL del equipo (HubSpot): la propiedad de contacto `mql_source` ∈
{Inbound MQL, Event MQL}. Es propiedad PROPIA, NO derivada del origin.
Confirmado con sus listas (MQL 9/8/13 en Mar/Abr/May 2026).

R15: se removieron helpers muertos (INBOUND_CHANNELS/ORIGINS, is_inbound_*,
is_marketing_origin, EXCLUDED_ORIGINS, norm_group_by, inbound_sql_clause) — eran
de la vieja lista blanca/negra por origin, ya reemplazada por mql_source y sin uso.
Ver memoria project-mql-source-booking-source.
"""
from __future__ import annotations

# Filtro de marketing OFICIAL: mql_source ∈ {Inbound MQL, Event MQL}.
MARKETING_MQL_SOURCES = ("inbound mql", "event mql")


def is_marketing_mql_source(value) -> bool:
    """True si el contacto cuenta como marketing: mql_source ∈ {Inbound MQL, Event MQL}."""
    return str(value or "").strip().lower() in MARKETING_MQL_SOURCES



# --- Lo mismo, a nivel CUENTA (2026-12-30) -------------------------------------------
# Pedido de la owner: toda la pestaña Marketing con una sola definición (MQL Source).
# Antes clientes, tasa de cierre, revenue, CLTV y opps filtraban por el origin de la
# cuenta (`where_come_from`), que queda viejo y no coincidía con las cards de SQL.
# Sin signos de porcentaje en el SQL: psycopg2 los leería como placeholder.

# Contactos de Prospecting de cada cuenta. prio: 1 = id de HubSpot, 2 = email, 3 = negocio.
ACCOUNT_CONTACT_LINKS = """(
    SELECT la.account_id, lc.id AS contact_id, 1 AS prio
      FROM account la
      JOIN prospect_contacts lc ON lc.hubspot_contact_id = NULLIF(TRIM(la.hubspot_contact_id::text), '')
     WHERE NOT lc.is_dummy
    UNION ALL
    SELECT la.account_id, lc.id, 2
      FROM account la
      JOIN prospect_contacts lc ON LOWER(TRIM(lc.email)) = LOWER(NULLIF(TRIM(la.mail), ''))
     WHERE NOT lc.is_dummy
    UNION ALL
    SELECT ld.account_id, lc.id, 3
      FROM prospect_deals ld
      JOIN prospect_deal_contacts ldc ON ldc.deal_id = ld.id
      JOIN prospect_contacts lc ON lc.id = ldc.contact_id AND NOT lc.is_dummy
     WHERE ld.account_id IS NOT NULL AND NOT ld.is_dummy
)"""

# El contacto principal de cada cuenta: una fila por cuenta que tenga alguno.
ACCOUNT_MAIN_CONTACT = f"""(
    SELECT DISTINCT ON (mk.account_id) mk.account_id, mk.contact_id
      FROM {ACCOUNT_CONTACT_LINKS} mk
     ORDER BY mk.account_id, mk.prio, mk.contact_id
)"""

_SOURCES_SQL = ", ".join(f"'{v}'" for v in MARKETING_MQL_SOURCES)

# Condición para el WHERE; la query tiene que llamar `a` a `account`. Una cuenta sin
# contacto en Prospecting no tiene MQL Source: para no perderla decide su origin.
# Mismas reglas que `_mkt_contacts.py` (MQL Source Inbound/Event, sin Vintti AI, sin mirar el
# Origin): si cambia una, cambiar la otra.
MKT_ACCOUNT_SQL = f"""a.account_id IN (
    SELECT ma.account_id
      FROM account ma
      LEFT JOIN {ACCOUNT_MAIN_CONTACT} mm ON mm.account_id = ma.account_id
      LEFT JOIN prospect_contacts mc ON mc.id = mm.contact_id
     WHERE CASE WHEN mc.id IS NULL
                THEN LOWER(TRIM(COALESCE(ma.where_come_from, '')))
                     NOT IN ('outbound', 'connected inbox', 'referral', 'import')
                ELSE LOWER(TRIM(COALESCE(mc.props->>'mql_source', ''))) IN ({_SOURCES_SQL})
                     AND LOWER(TRIM(COALESCE(mc.props->>'vintti_ai', ''))) <> 'true'
           END
)"""
