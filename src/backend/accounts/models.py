from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.authz.models import Role, user_roles
from backend.db.base import Base
from backend.db.mixins import SoftDeleteMixin, TimeStampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimeStampMixin, SoftDeleteMixin, Base):
    __tablename__ = "users"

    phone: Mapped[str] = mapped_column(unique=True, index=True)
    roles: Mapped[list[Role]] = relationship(secondary=user_roles, back_populates="users")
