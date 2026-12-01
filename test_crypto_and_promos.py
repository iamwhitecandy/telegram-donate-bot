import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from crypto_pay import CryptoPayClient
from database import db


def run_all_tests():
    print("Testing CryptoBot & promocode affiliate flow...")

    test_code = f"TEST_{uuid.uuid4().hex[:6].upper()}"
    expired_code = f"EXP_{uuid.uuid4().hex[:6].upper()}"
    youtuber = f"YT_{uuid.uuid4().hex[:6]}"
    target_user = os.getenv("TEST_USERNAME", "test_player")
    test_admin_id = 123456789

    user_before = db.get_user_by_username(target_user)
    assert user_before is not None, f"User '{target_user}' not found in DB (set TEST_USERNAME env var)"
    initial_balance = user_before["balance"]

    stars_pay_id = f"STARS_TX_{uuid.uuid4().hex[:8].upper()}"
    crypto_pay_id = None
    created_inv_id = None

    try:
        assert db.check_connection(), "Database connection failed"
        migrated, msg = db.auto_migrate()
        assert migrated, f"Auto-migration failed: {msg}"

        discount_pct = 15
        commission_pct = 20

        ok, msg, promo = db.create_promocode(
            code=test_code,
            youtuber_name=youtuber,
            discount_percent=discount_pct,
            commission_percent=commission_pct,
            expires_days=30,
            max_uses=10,
            created_by=test_admin_id,
        )
        assert ok and promo is not None and promo["code"] == test_code

        valid, v_msg, v_promo = db.validate_promocode(test_code)
        assert valid, f"Expected valid promo, got: {v_msg}"
        assert v_promo["discount_percent"] == discount_pct

        inv_valid, _, _ = db.validate_promocode("NONEXISTENT_CODE_XYZ")
        assert not inv_valid

        ok_exp, _, exp_promo = db.create_promocode(
            code=expired_code,
            youtuber_name=youtuber,
            discount_percent=10,
            commission_percent=10,
            expires_days=1,
            created_by=test_admin_id,
        )
        assert ok_exp and exp_promo is not None
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE promocodes SET expires_at = %s WHERE id = %s;",
                    (datetime.now() - timedelta(days=2), exp_promo["id"]),
                )
            conn.commit()
        exp_valid, _, _ = db.validate_promocode(expired_code)
        assert not exp_valid, "Expired promocode was accepted"

        db.toggle_promocode_active(promo["id"], False)
        paused_valid, _, _ = db.validate_promocode(test_code)
        assert not paused_valid, "Paused promocode was accepted"
        db.toggle_promocode_active(promo["id"], True)

        assert db.extend_promocode(promo["id"], 14)
        ext_promo = db.get_promocode_by_id(promo["id"])
        assert ext_promo["expires_at"] > promo["expires_at"]

        crypto_client = CryptoPayClient(token="", testnet=False, test_mode=True)
        me_res = asyncio.run(crypto_client.get_me())
        assert me_res.get("app_id") is not None

        inv = asyncio.run(
            crypto_client.create_invoice(
                amount=1.99,
                currency_type="fiat",
                fiat="USD",
                description="Test 100 Coins",
                payload=f"crypto:pack_100:12345:{target_user}:105:1.99:",
            )
        )
        created_inv_id = inv["invoice_id"]
        crypto_pay_id = f"CRYPTO_{created_inv_id}"
        assert created_inv_id is not None and "pay_url" in inv

        is_paid, _ = asyncio.run(crypto_client.check_invoice_paid(created_inv_id))
        assert not is_paid

        crypto_client.mock_mark_paid(created_inv_id)
        is_paid_after, _ = asyncio.run(crypto_client.check_invoice_paid(created_inv_id))
        assert is_paid_after

        coins_pack = 105
        orig_stars = 100
        discounted_stars = 85

        ok_pay, new_bal, msg_pay = db.add_donation(
            username=target_user,
            telegram_id=test_admin_id,
            amount=coins_pack,
            stars_amount=discounted_stars,
            payment_id=stars_pay_id,
            payment_method="STARS",
            fiat_amount=0.0,
            currency="XTR",
            promocode=test_code,
            original_price=orig_stars,
        )
        assert ok_pay, f"Stars donation failed: {msg_pay}"
        assert new_bal == initial_balance + coins_pack

        usages = db.get_recent_promocode_usages(code=test_code)
        assert len(usages) >= 1
        u = usages[0]
        assert u["payment_id"] == stars_pay_id
        assert u["discount_percent"] == 15
        assert float(u["final_price"]) == 85.0
        assert u["commission_percent"] == 20
        assert float(u["reward_amount"]) == 17.0
        assert u["payout_status"] == "PENDING"

        crypto_coins = 275
        orig_usd = 4.75
        discounted_usd = 4.04

        db.save_crypto_invoice(
            invoice_id=created_inv_id,
            hash_val=inv["hash"],
            username=target_user,
            telegram_id=test_admin_id,
            coins_amount=crypto_coins,
            price_fiat=discounted_usd,
            currency="USD",
            promocode=test_code,
            pay_url=inv["pay_url"],
        )

        ok_crypto, new_bal_crypto, msg_crypto = db.add_donation(
            username=target_user,
            telegram_id=test_admin_id,
            amount=crypto_coins,
            stars_amount=0,
            payment_id=crypto_pay_id,
            payment_method="CRYPTO",
            fiat_amount=discounted_usd,
            currency="USD",
            promocode=test_code,
            original_price=orig_usd,
        )
        assert ok_crypto, f"Crypto donation failed: {msg_crypto}"
        assert new_bal_crypto == new_bal + crypto_coins
        db.mark_crypto_invoice_paid(created_inv_id)

        saved_inv = db.get_crypto_invoice(created_inv_id)
        assert saved_inv["status"] == "paid"

        dup_ok, _, _ = db.add_donation(
            username=target_user,
            telegram_id=test_admin_id,
            amount=crypto_coins,
            stars_amount=0,
            payment_id=crypto_pay_id,
            payment_method="CRYPTO",
        )
        assert not dup_ok, "Duplicate crypto payment accepted"

        summary = db.get_youtuber_summary()
        y_stat = next((s for s in summary if s["youtuber_name"] == youtuber), None)
        assert y_stat is not None and y_stat["total_orders"] >= 2
        pending_before = float(y_stat["pending_payout"])
        assert pending_before > 0

        payout_ok, p_msg = db.record_youtuber_payout(
            youtuber_name=youtuber,
            amount=pending_before,
            currency="USD",
            payment_details="USDT TRC-20: TExampleWalletAddress12345",
            admin_id=test_admin_id,
            note="Monthly affiliate settlement",
        )
        assert payout_ok, f"Payout recording failed: {p_msg}"

        summary_after = db.get_youtuber_summary()
        y_after = next((s for s in summary_after if s["youtuber_name"] == youtuber), None)
        assert y_after is not None
        assert float(y_after["pending_payout"]) == 0.0
        assert float(y_after["total_paid"]) == pending_before

        payout_history = db.get_youtuber_payouts(youtuber)
        assert len(payout_history) >= 1

        fin_stats = db.get_admin_financial_stats()
        assert fin_stats["total_transactions"] >= 2
        assert fin_stats["total_coins_credited"] >= coins_pack + crypto_coins
        assert fin_stats["total_stars"] >= discounted_stars
        assert fin_stats["total_crypto_usd"] >= discounted_usd

    finally:
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE users SET balance = %s WHERE username = %s;", (initial_balance, target_user))
                tx_ids = [t for t in (stars_pay_id, crypto_pay_id) if t]
                if tx_ids:
                    placeholders = ", ".join(["%s"] * len(tx_ids))
                    cur.execute(
                        f"DELETE FROM donate_transactions WHERE telegram_payment_id IN ({placeholders});",
                        tx_ids,
                    )
                cur.execute("DELETE FROM promocodes WHERE code IN (%s, %s);", (test_code, expired_code))
                cur.execute("DELETE FROM youtuber_payouts WHERE youtuber_name = %s;", (youtuber,))
                if created_inv_id:
                    cur.execute("DELETE FROM crypto_invoices WHERE invoice_id = %s;", (created_inv_id,))
            conn.commit()

    print("All CryptoBot and promocode tests passed.")


if __name__ == "__main__":
    run_all_tests()
