from dao.db_base import DBBase
from sqlalchemy.sql import and_, or_, select


def normalize_name_tokens(values):
    """Split a filter_value list, trim tokens, and drop empty ones."""
    if not values:
        return []
    return [token.strip() for token in values.split(",") if token.strip()]


def classify_name_tokens(tokens, rows):
    """Resolve each token by name, then alias, then principal_designation.

    Returns (unresolved, ambiguous). A token is ambiguous when its first
    matching level hits more than one asteroid name.
    """
    by_name = {}
    by_alias = {}
    by_principal = {}
    for row in rows:
        by_name.setdefault(row.get("name"), set()).add(row.get("name"))
        if row.get("alias"):
            by_alias.setdefault(row.get("alias"), set()).add(row.get("name"))
        if row.get("principal_designation"):
            by_principal.setdefault(row.get("principal_designation"), set()).add(
                row.get("name")
            )

    unresolved = []
    ambiguous = []
    for token in tokens:
        if token in by_name:
            matches = by_name[token]
        elif token in by_alias:
            matches = by_alias[token]
        elif token in by_principal:
            matches = by_principal[token]
        else:
            unresolved.append(token)
            continue
        if len(matches) > 1:
            ambiguous.append(token)
    return unresolved, ambiguous


def format_token_report(label, tokens, limit=50, width=64):
    """Log lines for unresolved or ambiguous tokens. Tokens are user input."""
    lines = ["%s count: %s" % (label, len(tokens))]
    shown = ["%r" % token[:width] for token in tokens[:limit]]
    if shown:
        lines.append("%s: %s" % (label, ", ".join(shown)))
    return lines


class AsteroidDao(DBBase):
    def __init__(self):
        super(AsteroidDao, self).__init__()

        self.tbl = self.get_table("tno_asteroid")

    def get_by_name(self, name):

        stm = select(self.tbl.c).where(and_(self.tbl.c.name == name))

        rows = self.fetch_one_dict(stm)

        return rows

    def get_asteroids_by_names(self, names):

        names = [str(name).strip() for name in (names or []) if str(name).strip()]
        if not names:
            return []

        stm = select(
            self.tbl.c.name,
            self.tbl.c.number,
            self.tbl.c.base_dynclass,
            self.tbl.c.dynclass,
            self.tbl.c.alias,
            self.tbl.c.principal_designation,
        ).where(
            or_(
                self.tbl.c.name.in_(names),
                self.tbl.c.alias.in_(names),
                self.tbl.c.principal_designation.in_(names),
            )
        )

        rows = self.fetch_all_dict(stm)

        unique = []
        seen = set()
        for row in rows:
            if row["name"] in seen:
                continue
            seen.add(row["name"])
            unique.append(row)

        return unique

    def get_asteroids_by_base_dynclass(self, dynclass):

        stm = select(self.tbl.c).where(and_(self.tbl.c.base_dynclass == dynclass))

        rows = self.fetch_all_dict(stm)

        return rows

    def get_asteroids_by_dynclass(self, dynclass):

        stm = select(self.tbl.c).where(and_(self.tbl.c.dynclass == dynclass))

        rows = self.fetch_all_dict(stm)

        return rows

    def ccds_by_asteroid(self, asteroid_name):

        # des_exposure
        de = self.get_table("des_exposure")
        # des_ccd
        dc = self.get_table("des_ccd")
        # Des skybot position
        ds = self.get_table("des_skybotposition")
        # Skybot Position
        sp = self.get_table("skybot_position")

        # Clausula where pelo nome do objeto OBRIGATORIO.
        clause = list([sp.c.name == asteroid_name])

        columns = [dc.c.id, de.c.date_obs, de.c.exptime, dc.c.path, dc.c.filename]

        stm = (
            select(columns)
            .select_from(
                ds.join(sp, ds.c.position_id == sp.c.id)
                .join(dc, ds.c.ccd_id == dc.c.id)
                .join(de, ds.c.exposure_id == de.c.id)
            )
            .where(and_(and_(*clause)))
        )

        rows = self.fetch_all_dict(stm)

        return rows
