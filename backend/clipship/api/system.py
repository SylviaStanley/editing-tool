from fastapi import APIRouter, Depends

from clipship import __version__
from clipship.api.deps import AppContext, ctx
from clipship.media.capabilities import system_report

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/check")
def check(c: AppContext = Depends(ctx), refresh: bool = False) -> dict:
    if refresh:
        c.system.update(system_report(c.settings.ffmpeg, c.settings.ffprobe))
    return {**c.system, "version": __version__, "library": str(c.settings.library)}
