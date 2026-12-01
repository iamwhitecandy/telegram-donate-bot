import asyncio
from aiogram import Bot

from config import config


async def main():
    if not config.BOT_TOKEN or config.BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("Set BOT_TOKEN in .env before running this script.")
        return

    bot = Bot(token=config.BOT_TOKEN)
    try:
        me = await bot.get_me()
        print(f"Connected to @{me.username}, fetching recent Star transactions...")

        tx_data = await bot.get_star_transactions(limit=10)
        if not tx_data or not tx_data.transactions:
            print("No Star transactions found.")
            return

        found = False
        for tx in tx_data.transactions:
            if hasattr(tx, "source") and tx.source and getattr(tx.source, "type", "") == "user":
                user = tx.source.user
                charge_id = tx.id
                amount = tx.amount
                print(f"Found incoming payment: @{user.username} (ID: {user.id}), {amount} Stars, tx={charge_id}")

                success = await bot.refund_star_payment(
                    user_id=user.id,
                    telegram_payment_charge_id=charge_id,
                )
                if success:
                    print(f"Refunded {amount} Stars to @{user.username}.")
                else:
                    print("Telegram API rejected the refund request.")
                found = True
                break

        if not found:
            print("No eligible incoming user Star payments found.")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
