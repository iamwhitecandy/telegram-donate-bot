import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
import pymysql
from pymysql.cursors import DictCursor
from config import config

logger = logging.getLogger(__name__)

class Database:
    def __init__(self):
        self.host = config.DB_HOST
        self.port = config.DB_PORT
        self.user = config.DB_USER
        self.password = config.DB_PASS
        self.db = config.DB_NAME

    def get_connection(self):
        return pymysql.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            database=self.db,
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
            connect_timeout=3
        )

    def check_connection(self) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1;")
                    return True
        except Exception as e:
            logger.error(f"Database connection error: {e}")
            return False

    def auto_migrate(self) -> Tuple[bool, str]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT COUNT(*) AS cnt FROM INFORMATION_SCHEMA.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'balance';"
                    )
                    if cursor.fetchone()["cnt"] == 0:
                        cursor.execute("ALTER TABLE users ADD COLUMN balance INT NOT NULL DEFAULT 0;")
                        logger.info("Auto-migration: Added 'balance' column to 'users' table.")

                    cursor.execute(
                        "SELECT COUNT(*) AS cnt FROM INFORMATION_SCHEMA.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'telegram_id';"
                    )
                    if cursor.fetchone()["cnt"] == 0:
                        cursor.execute("ALTER TABLE users ADD COLUMN telegram_id BIGINT DEFAULT NULL UNIQUE;")
                        logger.info("Auto-migration: Added 'telegram_id' column to 'users' table.")

                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS donate_transactions (
                            id INT AUTO_INCREMENT PRIMARY KEY,
                            username VARCHAR(64) NOT NULL,
                            amount INT NOT NULL,
                            stars_amount INT NOT NULL DEFAULT 0,
                            telegram_payment_id VARCHAR(255) NOT NULL UNIQUE,
                            telegram_id BIGINT DEFAULT NULL,
                            status VARCHAR(32) NOT NULL DEFAULT 'COMPLETED',
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            INDEX idx_username (username),
                            INDEX idx_telegram_id (telegram_id)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """)

                    extra_cols = [
                        ("payment_method", "VARCHAR(32) NOT NULL DEFAULT 'STARS'"),
                        ("promocode", "VARCHAR(32) DEFAULT NULL"),
                        ("fiat_amount", "DECIMAL(10, 2) NOT NULL DEFAULT 0.00"),
                        ("currency", "VARCHAR(16) NOT NULL DEFAULT 'XTR'")
                    ]
                    for col_name, col_def in extra_cols:
                        cursor.execute(
                            "SELECT COUNT(*) AS cnt FROM INFORMATION_SCHEMA.COLUMNS "
                            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'donate_transactions' AND COLUMN_NAME = %s;",
                            (col_name,)
                        )
                        if cursor.fetchone()["cnt"] == 0:
                            cursor.execute(f"ALTER TABLE donate_transactions ADD COLUMN {col_name} {col_def};")
                            logger.info(f"Auto-migration: Added '{col_name}' to 'donate_transactions'.")

                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS promocodes (
                            id INT AUTO_INCREMENT PRIMARY KEY,
                            code VARCHAR(32) NOT NULL UNIQUE,
                            youtuber_name VARCHAR(64) NOT NULL,
                            youtuber_tg_id BIGINT DEFAULT NULL,
                            discount_percent INT NOT NULL DEFAULT 10,
                            commission_percent INT NOT NULL DEFAULT 15,
                            max_uses INT NOT NULL DEFAULT 0,
                            current_uses INT NOT NULL DEFAULT 0,
                            expires_at DATETIME NOT NULL,
                            is_active BOOLEAN NOT NULL DEFAULT TRUE,
                            created_by BIGINT DEFAULT NULL,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            INDEX idx_code (code),
                            INDEX idx_youtuber (youtuber_name),
                            INDEX idx_expires (expires_at)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """)

                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS promocode_usages (
                            id INT AUTO_INCREMENT PRIMARY KEY,
                            promocode_id INT NOT NULL,
                            code VARCHAR(32) NOT NULL,
                            youtuber_name VARCHAR(64) NOT NULL,
                            username VARCHAR(64) NOT NULL,
                            telegram_id BIGINT NOT NULL,
                            payment_method VARCHAR(32) NOT NULL,
                            payment_id VARCHAR(255) NOT NULL UNIQUE,
                            original_price DECIMAL(10, 2) NOT NULL,
                            discount_percent INT NOT NULL,
                            final_price DECIMAL(10, 2) NOT NULL,
                            currency VARCHAR(16) NOT NULL,
                            commission_percent INT NOT NULL,
                            reward_amount DECIMAL(10, 2) NOT NULL,
                            payout_status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
                            payout_id INT DEFAULT NULL,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            INDEX idx_code (code),
                            INDEX idx_youtuber (youtuber_name),
                            INDEX idx_payout_status (payout_status),
                            INDEX idx_username (username),
                            FOREIGN KEY (promocode_id) REFERENCES promocodes(id) ON DELETE CASCADE
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """)

                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS youtuber_payouts (
                            id INT AUTO_INCREMENT PRIMARY KEY,
                            youtuber_name VARCHAR(64) NOT NULL,
                            amount DECIMAL(10, 2) NOT NULL,
                            currency VARCHAR(16) NOT NULL DEFAULT 'USD',
                            payment_details TEXT,
                            admin_id BIGINT NOT NULL,
                            note TEXT,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            INDEX idx_youtuber (youtuber_name)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """)

                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS crypto_invoices (
                            id INT AUTO_INCREMENT PRIMARY KEY,
                            invoice_id BIGINT NOT NULL UNIQUE,
                            hash VARCHAR(128) NOT NULL,
                            username VARCHAR(64) NOT NULL,
                            telegram_id BIGINT NOT NULL,
                            coins_amount INT NOT NULL,
                            price_fiat DECIMAL(10, 2) NOT NULL,
                            currency VARCHAR(16) NOT NULL DEFAULT 'USD',
                            promocode VARCHAR(32) DEFAULT NULL,
                            pay_url TEXT NOT NULL,
                            status VARCHAR(32) NOT NULL DEFAULT 'active',
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            paid_at TIMESTAMP NULL DEFAULT NULL,
                            INDEX idx_invoice_id (invoice_id),
                            INDEX idx_status (status),
                            INDEX idx_username (username)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """)

                    conn.commit()
            return True, "Схема базы данных проверена и готова."
        except Exception as e:
            logger.error(f"Auto-migration error: {e}")
            return False, str(e)

    def get_user_by_telegram_id(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, username, uuid, balance, telegram_id, created_at "
                        "FROM users WHERE telegram_id = %s LIMIT 1;",
                        (telegram_id,)
                    )
                    return cursor.fetchone()
        except Exception as e:
            logger.error(f"Error fetching user by telegram_id {telegram_id}: {e}")
            return None

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, username, uuid, balance, telegram_id, created_at "
                        "FROM users WHERE LOWER(username) = LOWER(%s) LIMIT 1;",
                        (username.strip(),)
                    )
                    return cursor.fetchone()
        except Exception as e:
            logger.error(f"Error fetching user by username '{username}': {e}")
            return None

    def link_telegram_account(self, telegram_id: int, username: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, username, uuid, balance, telegram_id FROM users "
                        "WHERE LOWER(username) = LOWER(%s) LIMIT 1;",
                        (username.strip(),)
                    )
                    user = cursor.fetchone()
                    if not user:
                        return False, f"Игрок с ником <b>{username}</b> не найден в базе лаунчера.\nПожалуйста, сначала зарегистрируйтесь в лаунчере {config.PROJECT_NAME}.", None

                    existing_tg = user.get("telegram_id")
                    if existing_tg and existing_tg != telegram_id:
                        return False, f"Никнейм <b>{user['username']}</b> уже привязан к другому Telegram-аккаунту.", None

                    cursor.execute(
                        "UPDATE users SET telegram_id = NULL WHERE telegram_id = %s;",
                        (telegram_id,)
                    )
                    cursor.execute(
                        "UPDATE users SET telegram_id = %s WHERE id = %s;",
                        (telegram_id, user["id"])
                    )
                    conn.commit()

                    user["telegram_id"] = telegram_id
                    return True, "Успешно привязано!", user
        except Exception as e:
            logger.error(f"Error linking account {username} to TG {telegram_id}: {e}")
            return False, f"Ошибка базы данных: {e}", None

    def unlink_telegram_account(self, telegram_id: int) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "UPDATE users SET telegram_id = NULL WHERE telegram_id = %s;",
                        (telegram_id,)
                    )
                    conn.commit()
                    return True
        except Exception as e:
            logger.error(f"Error unlinking telegram_id {telegram_id}: {e}")
            return False

    def add_donation(
        self,
        username: str,
        telegram_id: int,
        amount: int,
        stars_amount: int,
        payment_id: str,
        payment_method: str = "STARS",
        fiat_amount: float = 0.0,
        currency: str = "XTR",
        promocode: Optional[str] = None,
        original_price: Optional[float] = None
    ) -> Tuple[bool, int, str]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id FROM donate_transactions WHERE telegram_payment_id = %s LIMIT 1;",
                        (payment_id,)
                    )
                    if cursor.fetchone():
                        return False, 0, "Этот платеж уже был обработан ранее!"

                    cursor.execute(
                        "UPDATE users SET balance = balance + %s WHERE LOWER(username) = LOWER(%s);",
                        (amount, username.strip())
                    )
                    if cursor.rowcount == 0:
                        conn.rollback()
                        return False, 0, f"Пользователь '{username}' не найден для начисления!"

                    cursor.execute(
                        """
                        INSERT INTO donate_transactions 
                            (username, amount, stars_amount, telegram_payment_id, telegram_id, status, payment_method, promocode, fiat_amount, currency) 
                        VALUES 
                            (%s, %s, %s, %s, %s, 'COMPLETED', %s, %s, %s, %s);
                        """,
                        (
                            username.strip(),
                            amount,
                            stars_amount,
                            payment_id,
                            telegram_id,
                            payment_method,
                            promocode.upper().strip() if promocode else None,
                            fiat_amount,
                            currency
                        )
                    )

                    if promocode:
                        promo_clean = promocode.upper().strip()
                        cursor.execute(
                            "SELECT id, code, youtuber_name, discount_percent, commission_percent, max_uses, current_uses, expires_at, is_active "
                            "FROM promocodes WHERE code = %s FOR UPDATE;",
                            (promo_clean,)
                        )
                        promo = cursor.fetchone()
                        if promo and promo["is_active"]:
                            cursor.execute(
                                "UPDATE promocodes SET current_uses = current_uses + 1 WHERE id = %s;",
                                (promo["id"],)
                            )
                            
                            paid_val = float(stars_amount if currency == "XTR" else fiat_amount)
                            orig_val = float(original_price) if original_price is not None else paid_val
                            comm_pct = int(promo["commission_percent"])
                            reward = round(paid_val * (comm_pct / 100.0), 2)
                            
                            cursor.execute(
                                """
                                INSERT INTO promocode_usages 
                                    (promocode_id, code, youtuber_name, username, telegram_id, payment_method, payment_id, 
                                     original_price, discount_percent, final_price, currency, commission_percent, reward_amount, payout_status)
                                VALUES 
                                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PENDING');
                                """,
                                (
                                    promo["id"],
                                    promo["code"],
                                    promo["youtuber_name"],
                                    username.strip(),
                                    telegram_id,
                                    payment_method,
                                    payment_id,
                                    orig_val,
                                    promo["discount_percent"],
                                    paid_val,
                                    currency,
                                    comm_pct,
                                    reward
                                )
                            )
                            logger.info(
                                f"Promocode {promo_clean} applied! YouTuber '{promo['youtuber_name']}' earned "
                                f"{reward} {currency} from payment {payment_id}."
                            )

                    cursor.execute(
                        "SELECT balance FROM users WHERE LOWER(username) = LOWER(%s) LIMIT 1;",
                        (username.strip(),)
                    )
                    res = cursor.fetchone()
                    new_balance = res["balance"] if res else 0

                    conn.commit()
                    return True, new_balance, "Оплата успешно зачислена!"
        except Exception as e:
            logger.error(f"Error adding donation for {username}: {e}")
            return False, 0, f"Ошибка транзакции: {e}"

    def get_user_transactions(self, username: str, limit: int = 5) -> List[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, amount, stars_amount, fiat_amount, currency, payment_method, promocode, telegram_payment_id, status, created_at "
                        "FROM donate_transactions WHERE LOWER(username) = LOWER(%s) "
                        "ORDER BY created_at DESC LIMIT %s;",
                        (username.strip(), limit)
                    )
                    return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error getting transactions for {username}: {e}")
            return []

    def get_last_transaction(self) -> Optional[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, username, amount, stars_amount, fiat_amount, currency, payment_method, promocode, telegram_payment_id, telegram_id, status, created_at "
                        "FROM donate_transactions ORDER BY id DESC LIMIT 1;"
                    )
                    return cursor.fetchone()
        except Exception as e:
            logger.error(f"Error getting last transaction: {e}")
            return None

    def get_transaction_by_payment_id(self, payment_id: str) -> Optional[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, username, amount, stars_amount, fiat_amount, currency, payment_method, promocode, telegram_payment_id, telegram_id, status, created_at "
                        "FROM donate_transactions WHERE telegram_payment_id = %s LIMIT 1;",
                        (payment_id.strip(),)
                    )
                    return cursor.fetchone()
        except Exception as e:
            logger.error(f"Error getting transaction by payment id {payment_id}: {e}")
            return None

    def refund_donation(self, payment_id: str) -> Tuple[bool, str]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, username, amount, telegram_id, status FROM donate_transactions "
                        "WHERE telegram_payment_id = %s LIMIT 1;",
                        (payment_id,)
                    )
                    tx = cursor.fetchone()
                    if not tx:
                        return False, "Транзакция не найдена в базе!"
                    if tx["status"] == "REFUNDED":
                        return False, "Эта транзакция уже была возвращена ранее!"

                    cursor.execute(
                        "UPDATE users SET balance = GREATEST(0, balance - %s) WHERE LOWER(username) = LOWER(%s);",
                        (tx["amount"], tx["username"])
                    )
                    cursor.execute(
                        "UPDATE donate_transactions SET status = 'REFUNDED' WHERE telegram_payment_id = %s;",
                        (payment_id,)
                    )
                    cursor.execute(
                        "UPDATE promocode_usages SET payout_status = 'REFUNDED' WHERE payment_id = %s;",
                        (payment_id,)
                    )
                    conn.commit()
                    return True, f"Возврат {tx['amount']} монет для игрока {tx['username']} успешно зафиксирован."
        except Exception as e:
            logger.error(f"Error refunding transaction {payment_id}: {e}")
            return False, f"Ошибка базы: {e}"

    def create_promocode(
        self,
        code: str,
        youtuber_name: str,
        discount_percent: int,
        commission_percent: int,
        expires_days: int = 30,
        max_uses: int = 0,
        youtuber_tg_id: Optional[int] = None,
        created_by: Optional[int] = None
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        clean_code = code.strip().upper()
        clean_name = youtuber_name.strip()
        
        if not clean_code or len(clean_code) < 3 or len(clean_code) > 32:
            return False, "Промокод должен быть от 3 до 32 символов (латиница/цифры).", None
            
        if not clean_name:
            return False, "Укажите имя или канал ютубера.", None
            
        if discount_percent <= 0 or discount_percent > 90:
            return False, "Скидка игроку должна быть от 1% до 90%.", None
            
        if commission_percent < 0 or commission_percent > 90:
            return False, "Комиссия ютубера должна быть от 0% до 90%.", None

        expires_at = datetime.now() + timedelta(days=max(1, expires_days))
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    # Check duplicate
                    cursor.execute("SELECT id FROM promocodes WHERE code = %s LIMIT 1;", (clean_code,))
                    if cursor.fetchone():
                        return False, f"Промокод <b>{clean_code}</b> уже существует!", None
                        
                    cursor.execute(
                        """
                        INSERT INTO promocodes 
                            (code, youtuber_name, youtuber_tg_id, discount_percent, commission_percent, max_uses, expires_at, created_by, is_active)
                        VALUES 
                            (%s, %s, %s, %s, %s, %s, %s, %s, TRUE);
                        """,
                        (clean_code, clean_name, youtuber_tg_id, discount_percent, commission_percent, max_uses, expires_at, created_by)
                    )
                    new_id = cursor.lastrowid
                    conn.commit()
                    
                    promo = self.get_promocode_by_id(new_id)
                    return True, f"Промокод <b>{clean_code}</b> успешно создан!", promo
        except Exception as e:
            logger.error(f"Error creating promocode {clean_code}: {e}")
            return False, f"Ошибка базы данных: {e}", None

    def get_promocode_by_id(self, promo_id: int) -> Optional[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM promocodes WHERE id = %s LIMIT 1;", (promo_id,))
                    return cursor.fetchone()
        except Exception as e:
            logger.error(f"Error getting promocode by id {promo_id}: {e}")
            return None

    def get_promocode_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM promocodes WHERE code = %s LIMIT 1;", (code.strip().upper(),))
                    return cursor.fetchone()
        except Exception as e:
            logger.error(f"Error getting promocode by code {code}: {e}")
            return None

    def validate_promocode(self, code: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        clean_code = code.strip().upper()
        promo = self.get_promocode_by_code(clean_code)
        
        if not promo:
            return False, f"Промокод <code>{clean_code}</code> не найден.", None
            
        if not promo["is_active"]:
            return False, f"Промокод <code>{clean_code}</code> временно отключен администрацией.", None

        if promo["expires_at"] and promo["expires_at"] < datetime.now():
            return False, f"Срок действия промокода <code>{clean_code}</code> истёк ({promo['expires_at'].strftime('%d.%m.%Y')}).", None

        if promo["max_uses"] > 0 and promo["current_uses"] >= promo["max_uses"]:
            return False, f"Лимит активаций промокода <code>{clean_code}</code> исчерпан ({promo['max_uses']} шт.).", None

        return True, f"Промокод действителен! Ваша скидка: <b>{promo['discount_percent']}%</b>.", promo

    def get_all_promocodes(self) -> List[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT p.*, 
                               COUNT(u.id) AS activations_count,
                               COALESCE(SUM(u.final_price), 0.0) AS total_revenue,
                               COALESCE(SUM(u.reward_amount), 0.0) AS total_reward
                        FROM promocodes p
                        LEFT JOIN promocode_usages u ON p.id = u.promocode_id AND u.payout_status != 'REFUNDED'
                        GROUP BY p.id
                        ORDER BY p.created_at DESC;
                        """
                    )
                    return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error fetching all promocodes: {e}")
            return []

    def toggle_promocode_active(self, promo_id: int, is_active: bool) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("UPDATE promocodes SET is_active = %s WHERE id = %s;", (is_active, promo_id))
                    conn.commit()
                    return True
        except Exception as e:
            logger.error(f"Error toggling promocode {promo_id}: {e}")
            return False

    def extend_promocode(self, promo_id: int, days: int) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    # If already expired, extend from now; otherwise add days to existing expires_at
                    cursor.execute("SELECT expires_at FROM promocodes WHERE id = %s LIMIT 1;", (promo_id,))
                    row = cursor.fetchone()
                    if not row:
                        return False
                    curr = row["expires_at"]
                    base = curr if curr and curr > datetime.now() else datetime.now()
                    new_exp = base + timedelta(days=days)
                    cursor.execute("UPDATE promocodes SET expires_at = %s, is_active = TRUE WHERE id = %s;", (new_exp, promo_id))
                    conn.commit()
                    return True
        except Exception as e:
            logger.error(f"Error extending promocode {promo_id}: {e}")
            return False

    def delete_promocode(self, promo_id: int) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("DELETE FROM promocodes WHERE id = %s;", (promo_id,))
                    conn.commit()
                    return True
        except Exception as e:
            logger.error(f"Error deleting promocode {promo_id}: {e}")
            return False

    def get_youtuber_summary(self) -> List[Dict[str, Any]]:
        """
        Calculates revenue, earnings, payouts, and pending balance for each YouTuber.
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT 
                            p.youtuber_name,
                            COUNT(DISTINCT p.id) AS codes_count,
                            COUNT(u.id) AS total_orders,
                            COALESCE(SUM(u.final_price), 0.0) AS total_turnover,
                            COALESCE(SUM(u.reward_amount), 0.0) AS total_earned,
                            COALESCE(
                                (SELECT SUM(amount) FROM youtuber_payouts WHERE youtuber_name = p.youtuber_name),
                                0.0
                            ) AS total_paid
                        FROM promocodes p
                        LEFT JOIN promocode_usages u ON p.id = u.promocode_id AND u.payout_status != 'REFUNDED'
                        GROUP BY p.youtuber_name
                        ORDER BY total_earned DESC;
                        """
                    )
                    rows = cursor.fetchall()
                    for r in rows:
                        r["pending_payout"] = max(0.0, float(r["total_earned"]) - float(r["total_paid"]))
                    return rows
        except Exception as e:
            logger.error(f"Error getting youtuber summary: {e}")
            return []

    def record_youtuber_payout(
        self,
        youtuber_name: str,
        amount: float,
        currency: str,
        payment_details: str,
        admin_id: int,
        note: str = ""
    ) -> Tuple[bool, str]:
        """
        Records a payout to a YouTuber, updates payout records.
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO youtuber_payouts 
                            (youtuber_name, amount, currency, payment_details, admin_id, note)
                        VALUES 
                            (%s, %s, %s, %s, %s, %s);
                        """,
                        (youtuber_name.strip(), amount, currency.strip().upper(), payment_details.strip(), admin_id, note.strip())
                    )
                    payout_id = cursor.lastrowid
                    
                    # Mark pending usages up to this amount as PAID
                    cursor.execute(
                        """
                        UPDATE promocode_usages 
                        SET payout_status = 'PAID', payout_id = %s 
                        WHERE youtuber_name = %s AND payout_status = 'PENDING';
                        """,
                        (payout_id, youtuber_name.strip())
                    )
                    conn.commit()
                    return True, f"Выплата <b>{amount:.2f} {currency}</b> для <b>{youtuber_name}</b> успешно зафиксирована!"
        except Exception as e:
            logger.error(f"Error recording youtuber payout: {e}")
            return False, f"Ошибка базы данных: {e}"

    def get_youtuber_payouts(self, youtuber_name: Optional[str] = None) -> List[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    if youtuber_name:
                        cursor.execute(
                            "SELECT * FROM youtuber_payouts WHERE youtuber_name = %s ORDER BY created_at DESC;",
                            (youtuber_name.strip(),)
                        )
                    else:
                        cursor.execute("SELECT * FROM youtuber_payouts ORDER BY created_at DESC;")
                    return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error fetching youtuber payouts: {e}")
            return []

    def get_recent_promocode_usages(self, code: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    if code:
                        cursor.execute(
                            "SELECT * FROM promocode_usages WHERE code = %s ORDER BY created_at DESC LIMIT %s;",
                            (code.strip().upper(), limit)
                        )
                    else:
                        cursor.execute(
                            "SELECT * FROM promocode_usages ORDER BY created_at DESC LIMIT %s;",
                            (limit,)
                        )
                    return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error fetching promocode usages: {e}")
            return []

    def save_crypto_invoice(
        self,
        invoice_id: int,
        hash_val: str,
        username: str,
        telegram_id: int,
        coins_amount: int,
        price_fiat: float,
        currency: str,
        pay_url: str,
        promocode: Optional[str] = None
    ) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO crypto_invoices 
                            (invoice_id, hash, username, telegram_id, coins_amount, price_fiat, currency, promocode, pay_url, status)
                        VALUES 
                            (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'active');
                        """,
                        (invoice_id, hash_val, username.strip(), telegram_id, coins_amount, price_fiat, currency, promocode, pay_url)
                    )
                    conn.commit()
                    return True
        except Exception as e:
            logger.error(f"Error saving crypto invoice {invoice_id}: {e}")
            return False

    def get_crypto_invoice(self, invoice_id: int) -> Optional[Dict[str, Any]]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM crypto_invoices WHERE invoice_id = %s LIMIT 1;", (invoice_id,))
                    return cursor.fetchone()
        except Exception as e:
            logger.error(f"Error getting crypto invoice {invoice_id}: {e}")
            return None

    def get_active_crypto_invoices(self, max_age_seconds: int = 7200) -> List[Dict[str, Any]]:
        """
        Returns all active crypto invoices created within max_age_seconds for background status polling.
        """
        try:
            cutoff = datetime.now() - timedelta(seconds=max_age_seconds)
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM crypto_invoices WHERE status = 'active' AND created_at >= %s ORDER BY id ASC;",
                        (cutoff,)
                    )
                    return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error getting active crypto invoices: {e}")
            return []

    def mark_crypto_invoice_paid(self, invoice_id: int) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "UPDATE crypto_invoices SET status = 'paid', paid_at = CURRENT_TIMESTAMP WHERE invoice_id = %s;",
                        (invoice_id,)
                    )
                    conn.commit()
                    return True
        except Exception as e:
            logger.error(f"Error marking crypto invoice {invoice_id} as paid: {e}")
            return False

    def mark_crypto_invoice_expired(self, invoice_id: int) -> bool:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("UPDATE crypto_invoices SET status = 'expired' WHERE invoice_id = %s;", (invoice_id,))
                    conn.commit()
                    return True
        except Exception as e:
            logger.error(f"Error marking crypto invoice {invoice_id} as expired: {e}")
            return False

    def get_admin_financial_stats(self) -> Dict[str, Any]:
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT 
                            COUNT(*) AS total_tx_count,
                            COALESCE(SUM(amount), 0) AS total_coins_credited,
                            COALESCE(SUM(CASE WHEN payment_method = 'STARS' THEN stars_amount ELSE 0 END), 0) AS total_stars,
                            COALESCE(SUM(CASE WHEN payment_method = 'CRYPTO' THEN fiat_amount ELSE 0 END), 0.0) AS total_crypto_usd
                        FROM donate_transactions 
                        WHERE status = 'COMPLETED';
                        """
                    )
                    tx_stats = cursor.fetchone() or {}

                    cursor.execute(
                        """
                        SELECT 
                            COUNT(*) AS promo_usages_count,
                            COALESCE(SUM(reward_amount), 0.0) AS total_commissions_earned
                        FROM promocode_usages 
                        WHERE payout_status != 'REFUNDED';
                        """
                    )
                    promo_stats = cursor.fetchone() or {}

                    cursor.execute("SELECT COALESCE(SUM(amount), 0.0) AS total_payouts FROM youtuber_payouts;")
                    payout_stats = cursor.fetchone() or {}

                    return {
                        "total_transactions": tx_stats.get("total_tx_count", 0),
                        "total_coins_credited": tx_stats.get("total_coins_credited", 0),
                        "total_stars": tx_stats.get("total_stars", 0),
                        "total_crypto_usd": float(tx_stats.get("total_crypto_usd", 0.0)),
                        "promo_usages_count": promo_stats.get("promo_usages_count", 0),
                        "total_commissions_earned": float(promo_stats.get("total_commissions_earned", 0.0)),
                        "total_payouts": float(payout_stats.get("total_payouts", 0.0)),
                        "pending_payouts": max(0.0, float(promo_stats.get("total_commissions_earned", 0.0)) - float(payout_stats.get("total_payouts", 0.0)))
                    }
        except Exception as e:
            logger.error(f"Error fetching financial stats: {e}")
            return {}

db = Database()
