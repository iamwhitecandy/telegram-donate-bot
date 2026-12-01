import os
import sys
import uuid

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from database import db


def test_full_flow():
    print("Testing donate bot DB & Stars flow...")

    assert db.check_connection(), "DB connection failed"
    success, msg = db.auto_migrate()
    assert success, f"Auto-migration failed: {msg}"

    target_user = os.getenv("TEST_USERNAME", "test_player")
    user = db.get_user_by_username(target_user)
    assert user is not None, f"User '{target_user}' not found in DB (set TEST_USERNAME env var)"
    initial_balance = user["balance"]

    test_tg_id = 777888999
    success, msg, _ = db.link_telegram_account(test_tg_id, target_user)
    assert success, f"Linking failed: {msg}"

    found_by_tg = db.get_user_by_telegram_id(test_tg_id)
    assert found_by_tg is not None and found_by_tg["username"] == target_user

    test_payment_id = f"TEST_PAY_{uuid.uuid4().hex[:8].upper()}"
    donate_coins = 100
    stars_paid = 100
    success, new_balance, msg = db.add_donation(
        username=target_user,
        telegram_id=test_tg_id,
        amount=donate_coins,
        stars_amount=stars_paid,
        payment_id=test_payment_id,
    )
    assert success, f"Donation failed: {msg}"
    assert new_balance == initial_balance + donate_coins

    dup_success, _, _ = db.add_donation(
        username=target_user,
        telegram_id=test_tg_id,
        amount=donate_coins,
        stars_amount=stars_paid,
        payment_id=test_payment_id,
    )
    assert not dup_success, "Duplicate payment was accepted"

    txs = db.get_user_transactions(target_user, limit=5)
    assert any(t["telegram_payment_id"] == test_payment_id for t in txs)

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET balance = %s, telegram_id = NULL WHERE username = %s;",
                (initial_balance, target_user),
            )
            cur.execute("DELETE FROM donate_transactions WHERE telegram_payment_id = %s;", (test_payment_id,))
        conn.commit()

    print("All tests passed.")


if __name__ == "__main__":
    test_full_flow()
