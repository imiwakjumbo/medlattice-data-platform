from fastapi import APIRouter

from app import __version__

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness probe (public, no data)")
def health() -> dict:
    """Returns only service identity. No dataset, user or configuration content."""
    return {"status": "ok", "service": "medlattice-api", "version": __version__}
