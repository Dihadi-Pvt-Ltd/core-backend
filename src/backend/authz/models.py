from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base
from backend.db.mixins import TimeStampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    # Import-only for type checkers. At runtime SQLAlchemy resolves "User" via its
    # mapped-class registry; a real import here would be circular
    # (accounts.models imports from this module).
    from backend.accounts.models import User

user_roles = Table(
    "user_roles",
    Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)

role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "permission_id",
        ForeignKey("permissions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Role(UUIDPrimaryKeyMixin, TimeStampMixin, Base):
    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    permissions: Mapped[list[Permission]] = relationship(
        secondary=role_permissions, back_populates="roles"
    )
    users: Mapped[list[User]] = relationship(secondary=user_roles, back_populates="roles")


class Permission(UUIDPrimaryKeyMixin, TimeStampMixin, Base):
    __tablename__ = "permissions"

    # dotted action string, e.g. "invoice:read", "worker:approve"
    code: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    roles: Mapped[list[Role]] = relationship(
        secondary=role_permissions, back_populates="permissions"
    )


# TODO: move to authz/service.py later
def user_has_permission(user: User, code: str) -> bool:
    return any(perm.code == code for role in user.roles for perm in role.permissions)
