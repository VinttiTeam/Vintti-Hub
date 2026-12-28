"""Equipos de BDRs: los 2 fijos (constants.TEAM_LEADS, por `users.lider`) + los que se crean en
Configuración → «Equipos de BDRs» (owner, 2026-12-28).

Un equipo creado es un grupo EXTRA con lista propia de personas: quien entra sigue también en
VinttiKids / NextGen, y no cambia su líder (ni PTO, ni Dream Team, ni offboarding). Su clave es
`t<id>`: no cambia al renombrarlo, así los workflows (`team:t<id>`) y los paneles
(`sqls_by_bdr_t<id>`) no se rompen. Lo leen Paneles, Outbound Review, «Rotar registro al
propietario» y el Slack de Weekly Sales Scores.
"""
from __future__ import annotations

from prospecting.constants import TEAM_LEADS, TEAM_TOKEN_PREFIX

NAME_MAX = 40

_ready = False


def ensure(cur) -> None:
    """Se llama también al leer: el Slack semanal no pasa por store.ensure_schema()."""
    global _ready
    if _ready:
        return
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS prospect_bdr_teams (
            id          BIGSERIAL PRIMARY KEY,
            name        TEXT NOT NULL,
            created_by  TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_prospect_bdr_teams_name ON prospect_bdr_teams (LOWER(name))")
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS prospect_bdr_team_members (
            team_id  BIGINT NOT NULL REFERENCES prospect_bdr_teams(id) ON DELETE CASCADE,
            email    TEXT NOT NULL,
            PRIMARY KEY (team_id, email)
        )
        """
    )
    _ready = True


def custom_teams(cur) -> list[dict]:
    """[{id, key, team, lead: '', custom: True, members: [emails]}], del más viejo al más nuevo.
    `members` incluye a quien ya no es BDR activo: su historia sigue contando."""
    ensure(cur)
    cur.execute(
        """
        SELECT t.id, t.name,
               ARRAY(SELECT m.email FROM prospect_bdr_team_members m
                      WHERE m.team_id = t.id ORDER BY m.email) AS members
          FROM prospect_bdr_teams t
         ORDER BY t.id
        """
    )
    return [{"id": r["id"], "key": f"t{r['id']}", "team": r["name"], "lead": "", "email": None,
             "custom": True, "members": list(r["members"] or [])} for r in cur.fetchall()]


def all_teams(cur) -> list[dict]:
    """Los fijos y después los creados. Los fijos no traen `members` (ver panels.team_map)."""
    return [dict(t, custom=False) for t in TEAM_LEADS] + custom_teams(cur)


def _clean(cur, name, members, team_id: int | None = None) -> tuple[str, list[str]]:
    from prospecting.store import list_bdrs

    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("Poné un nombre para el equipo.")
    if len(name) > NAME_MAX:
        raise ValueError(f"El nombre puede tener hasta {NAME_MAX} caracteres.")
    existing = all_teams(cur)
    if any(t["team"].lower() == name.lower() for t in existing
           if team_id is None or t.get("id") != team_id):
        raise ValueError(f"Ya hay un equipo que se llama «{name}».")
    if not isinstance(members, list):
        raise ValueError("Elegí al menos un BDR.")
    emails = sorted({str(e or "").strip().lower() for e in members} - {""})
    if not emails:
        raise ValueError("Elegí al menos un BDR.")
    # Sólo BDRs activos; al editar también vale quien ya estaba aunque hoy no lo sea.
    allowed = {b["email"] for b in list_bdrs(cur)}
    for t in existing:
        if team_id is not None and t.get("id") == team_id:
            allowed |= set(t["members"])
    bad = [e for e in emails if e not in allowed]
    if bad:
        raise ValueError("No son BDRs activos: " + ", ".join(bad) + ".")
    return name, emails


def _set_members(cur, team_id: int, emails: list[str]) -> None:
    cur.execute("DELETE FROM prospect_bdr_team_members WHERE team_id = %s", (team_id,))
    cur.execute(
        "INSERT INTO prospect_bdr_team_members (team_id, email) SELECT %s, e FROM UNNEST(%s::text[]) AS e",
        (team_id, emails),
    )


def create(cur, name, members, actor: str) -> dict:
    name, emails = _clean(cur, name, members)
    cur.execute("INSERT INTO prospect_bdr_teams (name, created_by) VALUES (%s, %s) RETURNING id", (name, actor))
    team_id = cur.fetchone()["id"]
    _set_members(cur, team_id, emails)
    return {"id": team_id, "key": f"t{team_id}", "team": name, "members": emails}


def update(cur, team_id: int, name, members) -> dict | None:
    if not any(t["id"] == team_id for t in custom_teams(cur)):
        return None
    name, emails = _clean(cur, name, members, team_id)
    cur.execute("UPDATE prospect_bdr_teams SET name = %s, updated_at = NOW() WHERE id = %s", (name, team_id))
    _set_members(cur, team_id, emails)
    return {"id": team_id, "key": f"t{team_id}", "team": name, "members": emails}


def workflows_using(cur, key: str) -> list[str]:
    """Nombres de los workflows (prendidos o no) que reparten en este equipo."""
    # Con las comillas del JSON: "team:t1" no tiene que encontrar "team:t12".
    token = f'"{TEAM_TOKEN_PREFIX}{key}"'
    cur.execute(
        """
        SELECT name FROM prospect_workflows
         WHERE POSITION(%s IN COALESCE(steps::text, '')) > 0
            OR POSITION(%s IN COALESCE(actions::text, '')) > 0
         ORDER BY name
        """,
        (token, token),
    )
    return [r["name"] for r in cur.fetchall()]


def delete(cur, team_id: int) -> bool:
    """Borra el equipo, nunca personas ni SQLs. Si lo usa un workflow, no se puede."""
    ensure(cur)
    used = workflows_using(cur, f"t{team_id}")
    if used:
        raise ValueError("No se puede eliminar: lo usa «Rotar registro al propietario» en "
                         + ", ".join(f"«{n}»" for n in used) + ". Sacalo de ahí primero.")
    cur.execute("DELETE FROM prospect_bdr_teams WHERE id = %s RETURNING id", (team_id,))
    return cur.fetchone() is not None
