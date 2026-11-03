"""
One-to-many relationships must load as lists.

SQLAlchemy 2.1 maps a bare `list` annotation as a scalar, so User.scopes
loaded a single UserScope and the Manager staff list crashed iterating it.
Any one-to-many that is a scalar must be a deliberate one-to-one listed here.
"""

from sqlalchemy.orm import configure_mappers
from sqlalchemy.orm.interfaces import MANYTOMANY, ONETOMANY

import main  # noqa: F401  registers every model
from app.core.database import Base

ONE_TO_ONE = {
    "User.staff_profile",
    "FttxDesignRun.output",
}


def test_one_to_many_relationships_are_lists():
    configure_mappers()
    scalars = {
        f"{m.class_.__name__}.{r.key}"
        for m in Base.registry.mappers
        for r in m.relationships
        if r.direction in (ONETOMANY, MANYTOMANY) and not r.uselist
    }
    assert scalars == ONE_TO_ONE
