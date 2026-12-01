import os
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


@dataclass
class DonatePack:
    id: str
    stars: int
    coins: int
    usd_price: float
    title: str
    description: str


class Config:
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    BOT_USERNAME: str = os.getenv("BOT_USERNAME", "").strip().lstrip("@")

    DB_HOST: str = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_USER: str = os.getenv("DB_USER", "gravit")
    DB_PASS: str = os.getenv("DB_PASS", "")
    DB_NAME: str = os.getenv("DB_NAME", "gravit")

    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "ServerCandy")
    SITE_URL: str = os.getenv("SITE_URL", "").strip()
    CURRENCY_NAME: str = os.getenv("CURRENCY_NAME", "Candy Coins")
    CURRENCY_SYMBOL: str = os.getenv("CURRENCY_SYMBOL", "🍬")

    TEST_MODE: bool = os.getenv("TEST_MODE", "False").lower() in ("true", "1", "yes")

    CRYPTO_BOT_TOKEN: str = os.getenv("CRYPTO_BOT_TOKEN", "")
    CRYPTO_BOT_NET: str = os.getenv("CRYPTO_BOT_NET", "mainnet").lower()
    COIN_PRICE_USD: float = float(os.getenv("COIN_PRICE_USD", "0.02"))

    ADMIN_IDS: list[int] = [
        int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
    ]

    @property
    def bot_url(self) -> Optional[str]:
        if not self.BOT_USERNAME or self.BOT_USERNAME.startswith("YOUR_"):
            return None
        return f"https://t.me/{self.BOT_USERNAME}"

    def is_admin(self, telegram_id: int) -> bool:
        return telegram_id in self.ADMIN_IDS

    PACKS: list[DonatePack] = [
        DonatePack(
            id="pack_50",
            stars=50,
            coins=50,
            usd_price=1.00,
            title="50 🍬 Стартовый",
            description="50 монет на игровой баланс",
        ),
        DonatePack(
            id="pack_100",
            stars=100,
            coins=105,
            usd_price=1.99,
            title="100 🍬 (+5 бонус)",
            description="105 монет (бонус +5%)",
        ),
        DonatePack(
            id="pack_250",
            stars=250,
            coins=275,
            usd_price=4.75,
            title="250 🍬 (+10% бонус)",
            description="275 монет (бонус +10%)",
        ),
        DonatePack(
            id="pack_500",
            stars=500,
            coins=575,
            usd_price=8.99,
            title="500 🍬 (+15% бонус)",
            description="575 монет (бонус +15%)",
        ),
        DonatePack(
            id="pack_1000",
            stars=1000,
            coins=1200,
            usd_price=15.99,
            title="1000 🍬 (+20% бонус)",
            description="1200 монет (максимальный бонус +20%)",
        ),
    ]


config = Config()
