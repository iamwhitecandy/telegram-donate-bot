from aiogram import Router
from .admin import admin_router
from .common import common_router
from .crypto_donate import crypto_router
from .donate import donate_router
from .promocodes import promocodes_router

router = Router()

# Payment handlers must be registered first so successful_payment is caught regardless of FSM state
router.include_router(donate_router)
router.include_router(crypto_router)
router.include_router(promocodes_router)
router.include_router(admin_router)
router.include_router(common_router)
