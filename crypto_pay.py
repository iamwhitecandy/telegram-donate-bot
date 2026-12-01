import hashlib
import hmac
import logging
import time
from typing import Any, Dict, List, Optional
import aiohttp

logger = logging.getLogger("CryptoPay")


class CryptoPayClient:
    MAINNET_URL = "https://pay.crypt.bot/api"
    TESTNET_URL = "https://testnet-pay.crypt.bot/api"

    def __init__(self, token: str, testnet: bool = False, test_mode: bool = False):
        self.token = token.strip() if token else ""
        self.testnet = testnet
        self.test_mode = test_mode or not self.token or self.token == "TEST" or self.token.startswith("YOUR_")
        self.base_url = self.TESTNET_URL if self.testnet else self.MAINNET_URL

        self._mock_invoices: Dict[int, Dict[str, Any]] = {}
        self._mock_counter = 1000

    def is_configured(self) -> bool:
        return bool(self.token and not self.test_mode and not self.token.startswith("YOUR_"))

    async def _request(self, method: str, endpoint: str, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/{endpoint}"
        headers = {
            "Crypto-Pay-API-Token": self.token,
            "Content-Type": "application/json",
        }

        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            if method.upper() == "GET":
                async with session.get(url, headers=headers, params=data) as resp:
                    resp_data = await resp.json()
            else:
                async with session.post(url, headers=headers, json=data) as resp:
                    resp_data = await resp.json()

            if not resp_data.get("ok"):
                error_msg = resp_data.get("error", {}).get("name", "Unknown error")
                error_code = resp_data.get("error", {}).get("code", "NO_CODE")
                logger.error("CryptoPay API error: %s - %s", error_code, error_msg)
                raise RuntimeError(f"CryptoPay error: {error_msg} (code: {error_code})")

            return resp_data.get("result", {})

    async def get_me(self) -> Dict[str, Any]:
        if self.test_mode or not self.token:
            return {
                "app_id": 99999,
                "name": "DonateBot Mock App",
                "payment_processing_bot_username": "CryptoTestnetBot" if self.testnet else "CryptoBot",
            }
        return await self._request("GET", "getMe")

    async def create_invoice(
        self,
        amount: float,
        currency_type: str = "fiat",
        fiat: str = "USD",
        asset: Optional[str] = None,
        description: str = "",
        hidden_message: str = "",
        payload: str = "",
        paid_btn_name: Optional[str] = "openBot",
        paid_btn_url: Optional[str] = None,
        expires_in: int = 3600,
    ) -> Dict[str, Any]:
        amount_str = f"{amount:.2f}" if currency_type == "fiat" else str(amount)

        if self.test_mode:
            self._mock_counter += 1
            inv_id = self._mock_counter
            mock_url = f"https://t.me/{'CryptoTestnetBot' if self.testnet else 'CryptoBot'}?start=IV{inv_id}"
            invoice = {
                "invoice_id": inv_id,
                "hash": f"mock_hash_{inv_id}",
                "currency_type": currency_type,
                "fiat": fiat if currency_type == "fiat" else None,
                "asset": asset if currency_type == "crypto" else None,
                "amount": amount_str,
                "pay_url": mock_url,
                "bot_invoice_url": mock_url,
                "mini_app_invoice_url": mock_url,
                "web_invoice_url": f"https://pay.crypt.bot/invoice/{inv_id}",
                "status": "active",
                "description": description,
                "payload": payload,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + expires_in)),
            }
            self._mock_invoices[inv_id] = invoice
            logger.info("[TEST_MODE] Created mock CryptoPay invoice #%d for %s %s", inv_id, amount_str, fiat or asset)
            return invoice

        req_data: Dict[str, Any] = {
            "amount": amount_str,
            "currency_type": currency_type,
            "description": description[:1024],
            "payload": payload[:1024],
            "expires_in": expires_in,
        }

        if currency_type == "fiat":
            req_data["fiat"] = fiat
        elif asset:
            req_data["asset"] = asset

        if hidden_message:
            req_data["hidden_message"] = hidden_message[:2048]
        if paid_btn_name and paid_btn_url:
            req_data["paid_btn_name"] = paid_btn_name
            req_data["paid_btn_url"] = paid_btn_url

        return await self._request("POST", "createInvoice", req_data)

    async def get_invoices(
        self,
        invoice_ids: Optional[List[int]] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if self.test_mode:
            results = list(self._mock_invoices.values())
            if invoice_ids:
                results = [inv for inv in results if inv["invoice_id"] in invoice_ids]
            if status:
                results = [inv for inv in results if inv["status"] == status]
            return results

        data: Dict[str, Any] = {}
        if invoice_ids:
            data["invoice_ids"] = ",".join(str(i) for i in invoice_ids)
        if status:
            data["status"] = status

        res = await self._request("POST", "getInvoices", data)
        return res.get("items", [])

    async def check_invoice_paid(self, invoice_id: int) -> tuple[bool, Optional[Dict[str, Any]]]:
        try:
            invoices = await self.get_invoices(invoice_ids=[invoice_id])
            if not invoices:
                return False, None
            inv = invoices[0]
            return inv.get("status") == "paid", inv
        except Exception as e:
            logger.error("Error checking invoice %s: %s", invoice_id, e)
            return False, None

    def mock_mark_paid(self, invoice_id: int) -> bool:
        if invoice_id in self._mock_invoices:
            self._mock_invoices[invoice_id]["status"] = "paid"
            self._mock_invoices[invoice_id]["paid_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return True
        return False

    def verify_webhook_signature(self, body_bytes: bytes, signature: str) -> bool:
        # Crypto Pay signs webhook bodies with HMAC-SHA256 using sha256(api_token) as key
        if not self.token or not signature:
            return False
        secret = hashlib.sha256(self.token.encode("utf-8")).digest()
        computed = hmac.new(secret, body_bytes, hashlib.sha256).hexdigest()
        return hmac.compare_digest(computed, signature)
