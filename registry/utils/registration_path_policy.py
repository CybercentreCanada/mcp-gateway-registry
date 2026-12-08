"""Admin-only choice of the registration path.

The path is the identity of a server or agent. A user who is refused because a
name is taken can otherwise dodge the check by tweaking the path, which leaves two
near-identical entities. With ``REGISTRATION_PATH_ADMIN_ONLY`` on, everyone except an
administrator gets the path derived from the name (the same one the UI pre-fills),
so a duplicate name collides on the path and the usual "already exists" answer
applies. Administrators keep full control, and re-registering an existing path is
unaffected (overwrite, new version).

Enforced here, on the server, because a read-only field in the UI is only advice.
"""

import logging
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, status

from ..core.config import settings
from .path_utils import derive_registration_path

logger = logging.getLogger(__name__)


def _normalize(
    path: str,
) -> str:
    """Return the path with a leading slash and no trailing slash."""
    path = path.strip()
    if not path.startswith("/"):
        path = "/" + path
    return path.rstrip("/") or "/"


async def enforce_registration_path_policy(
    *,
    name: str,
    path: str | None,
    user_context: dict | None,
    path_exists: Callable[[str], Awaitable[bool]],
    entity_label: str,
) -> str | None:
    """Apply REGISTRATION_PATH_ADMIN_ONLY to a registration request.

    Args:
        name: Submitted entity name
        path: Submitted path, or None when the caller left it out
        user_context: Authenticated caller
        path_exists: Async check for an already registered entity at a path
        entity_label: "server" or "agent", for the message

    Returns:
        The path to use. None means the caller's own value stands (policy off, or the
        caller is an administrator). A string is the derived path to substitute for a
        missing one.

    Raises:
        HTTPException: 422 when the name yields no path, 403 when a non-admin submits a
            path other than the derived one for a path that is not already registered.
    """
    if not settings.registration_path_admin_only:
        return None
    if user_context and user_context.get("is_admin"):
        return None

    derived = derive_registration_path(name)
    if not derived:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"The {entity_label} name must contain at least one letter or digit, "
                "because its path is derived from it."
            ),
        )

    if path is None or not path.strip():
        return derived

    submitted = _normalize(path)
    if submitted == derived:
        return None
    if await path_exists(submitted):
        return None

    logger.warning(
        f"Rejected {entity_label} registration from '{(user_context or {}).get('username')}': "
        f"path {submitted!r} differs from the derived {derived!r}"
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            f"Only administrators can choose a custom {entity_label} path. "
            f"The path for this name is '{derived}'."
        ),
    )
