from datetime import timezone

from django.db import models
from django.db.models import CharField, Lookup, TextField


class RailsDateTimeField(models.DateTimeField):
    """Rails stores UTC in `timestamp without time zone`; Django expects a time zone."""

    def db_type(self, connection):
        return "timestamp without time zone"

    def from_db_value(self, value, expression, connection):
        return value if value is None else value.replace(tzinfo=timezone.utc)

    def get_db_prep_value(self, value, connection, prepared=False):
        value = super().get_db_prep_value(value, connection, prepared)
        if getattr(value, "tzinfo", None):
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value


@CharField.register_lookup
@TextField.register_lookup
class ILike(Lookup):
    """Case-insensitive match where the person can type % as a wildcard."""

    lookup_name = "ilike"

    def as_sql(self, compiler, connection):
        lhs, lhs_params = self.process_lhs(compiler, connection)
        rhs, rhs_params = self.process_rhs(compiler, connection)
        return f"{lhs} ILIKE {rhs}", [*lhs_params, *rhs_params]
