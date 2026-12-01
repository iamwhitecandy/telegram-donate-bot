import asyncio
import logging
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import config
from database import db
from handlers import router
from handlers.crypto_donate import crypto_client, process_paid_crypto_invoice
from handlers.donate import sync_star_transactions

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("CandyDonateBot")


async def poll_crypto_invoices(bot: Bot):
    logger.info("Started background CryptoBot payment poller.")
    while True:
        try:
            active_invoices = db.get_active_crypto_invoices(max_age_seconds=7200)
            if active_invoices:
                inv_ids = [inv["invoice_id"] for inv in active_invoices]
                remote_invoices = await crypto_client.get_invoices(invoice_ids=inv_ids)
                for r_inv in remote_invoices:
                    inv_id = r_inv.get("invoice_id")
                    status = r_inv.get("status")
                    if status == "paid":
                        logger.info("Detected paid CryptoBot invoice #%s", inv_id)
                        await process_paid_crypto_invoice(bot, inv_id)
                    elif status == "expired":
                        db.mark_crypto_invoice_expired(inv_id)
        except Exception as e:
            logger.debug("Crypto invoice poller error: %s", e)

        await asyncio.sleep(15)


async def main():
    logger.info("Starting %s Donate Telegram Bot", config.PROJECT_NAME)

    if not config.BOT_TOKEN or config.BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        logger.error("BOT_TOKEN is not configured in .env")
        return

    if not db.check_connection():
        logger.error("Failed to connect to database %s at %s:%s", config.DB_NAME, config.DB_HOST, config.DB_PORT)
        return

    migrated, msg = db.auto_migrate()
    if not migrated:
        logger.error("Database migration failed: %s", msg)
        return
    logger.info("%s", msg)

    if crypto_client.is_configured():
        net_label = "Testnet" if crypto_client.testnet else "Mainnet"
        logger.info("CryptoBot API configured (%s)", net_label)
    else:
        logger.info("CryptoBot running in mock/test mode (set CRYPTO_BOT_TOKEN for live payments)")

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    try:
        me = await bot.get_me()
        logger.info("Connected as @%s", me.username)
    except Exception as e:
        logger.error("Failed to connect to Telegram API: %s", e)
        return

    await bot.delete_webhook(drop_pending_updates=True)
    synced = await sync_star_transactions(bot)
    if synced > 0:
        logger.info("Auto-synced missed Stars transactions: %d", synced)

    poller_task = asyncio.create_task(poll_crypto_invoices(bot))
    try:
        await dp.start_polling(bot)
    finally:
        poller_task.cancel()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")
