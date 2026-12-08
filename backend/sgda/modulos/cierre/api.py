from __future__ import annotations

from fastapi import APIRouter

from sgda.modulos.cierre import registros

router = APIRouter(tags=["cierre"])
router.routes.extend(registros.router.routes)
