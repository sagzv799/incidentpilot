from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


class Role(StrEnum):
    """Each role can do everything the roles before it can."""

    VIEWER = "viewer"  # read incidents
    RESPONDER = "responder"  # start and retry investigations
    APPROVER = "approver"  # approve or reject proposals
    ADMIN = "admin"  # read the audit log

    def includes(self, other: Role) -> bool:
        order = list(Role)
        return order.index(self) >= order.index(other)


@dataclass(frozen=True)
class Principal:
    """Who is making a request."""

    name: str
    role: Role
    kind: Literal["user", "api_key"]
