# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
InvoiceReceipts — GenLayer Intelligent Contract port of the Solidity
`InvoiceReceipts` contract (aevum-invoice-receipts).

An issuer (merchant) registers an invoice/receipt record scoped to their own
address. A payer settles it exactly once by sending the exact amount in GEN;
the GEN is forwarded straight to the issuer, so this contract never holds a
balance — the same flow as the Solidity original, which pulled an ERC-20 from
payer to merchant via `transferFrom` and held no tokens itself.

GenLayer-native addition: an issuer can ask the network to *verify* a receipt
against external evidence. The contract fetches the receipt's evidence URL,
has an LLM judge whether the page shows an invoice matching the registered
amount / currency / description, and records the verdict under the
Equivalence Principle (strict equality over a small, canonical JSON verdict —
the same pattern as the official FootballBets example).
"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone

from genlayer import *


@gl.evm.contract_interface
class _Payee:
    """EVM-layer recipient handle used to forward GEN to the issuer (an EOA).

    Sending value to an EOA is an external message through the contract's
    ghost contract, so it uses the EVM contract-interface form, exactly as in
    the official Value Transfers documentation example.
    """

    class View:
        pass

    class Write:
        pass


@allow_storage
@dataclass
class Receipt:
    id: str
    issuer: str  # checksummed hex address of the issuer (merchant)
    reference: str  # issuer-scoped invoice reference, e.g. "INV-001"
    amount: u256  # amount in the currency's smallest unit (GEN wei for GEN)
    currency: str  # currency code, e.g. "GEN", "USD"
    description: str
    evidence_url: str  # public page showing the invoice (may be "")
    payer: str  # checksummed hex address of the payer, "" while unpaid
    status: str  # "open" | "paid" | "cancelled"
    verification_status: str  # "unverified" | "verified" | "mismatch"
    verification_details: str  # canonical JSON of the last verdict, "" if none
    created_at: str  # ISO 8601 transaction timestamp


class InvoiceReceipts(gl.Contract):
    receipts: TreeMap[str, Receipt]
    # Per-issuer index of receipt ids, stored as a JSON string (the nested
    # collection workaround used by the official PatternTest example).
    issuer_index: TreeMap[Address, str]

    def __init__(self):
        pass

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _receipt_id(self, issuer_hex: str, reference: str) -> str:
        """Deterministic id scoped to the issuer.

        Mirrors the Solidity `invoiceId = keccak256(merchant, reference)`:
        the same (issuer, reference) pair always maps to the same id, and
        different issuers can reuse the same reference string.
        """
        return f"{issuer_hex}:{reference}"

    def _get_receipt(self, receipt_id: str) -> Receipt:
        if receipt_id not in self.receipts:
            raise gl.vm.UserError("Receipt unavailable")
        return self.receipts[receipt_id]

    def _receipt_to_dict(self, receipt: Receipt) -> dict:
        return {
            "id": receipt.id,
            "issuer": receipt.issuer,
            "reference": receipt.reference,
            "amount": int(receipt.amount),
            "currency": receipt.currency,
            "description": receipt.description,
            "evidence_url": receipt.evidence_url,
            "payer": receipt.payer,
            "status": receipt.status,
            "verification_status": receipt.verification_status,
            "verification_details": receipt.verification_details,
            "created_at": receipt.created_at,
        }

    def _check_evidence(self, receipt: Receipt) -> dict:
        """Fetch the evidence page and judge it against the registered claim.

        Non-deterministic block: web render + LLM call. The LLM answers with
        a small all-boolean JSON object, canonicalised with
        ``json.dumps(..., sort_keys=True)`` and compared across validators
        with ``gl.eq_principle.strict_eq`` — the FootballBets pattern.
        """

        def fetch_and_judge() -> str:
            web_data = gl.nondet.web.render(receipt.evidence_url, mode="text")

            task = f"""
Verify this invoice evidence page against the registered receipt.

Registered receipt:
- Reference: {receipt.reference}
- Amount: {int(receipt.amount)} (expressed in the currency's smallest unit;
  e.g. a registered amount of 12500 with currency USD matches a page showing
  125.00 USD)
- Currency: {receipt.currency}
- Description: {receipt.description}

Evidence page content:
{web_data}

Decide whether the evidence page shows an invoice or receipt that matches
the registered receipt on each field. Respond in JSON:
{{
    "amount_matches": bool,
    "currency_matches": bool,
    "description_matches": bool
}}
It is mandatory that you respond only using the JSON format above,
nothing else. Don't include any other words or characters,
your output must be only JSON without any formatting prefix or suffix.
This result should be perfectly parsable by a JSON parser without errors.
        """
            result = gl.nondet.exec_prompt(task, response_format="json")
            return json.dumps(result, sort_keys=True)

        return json.loads(gl.eq_principle.strict_eq(fetch_and_judge))

    # ------------------------------------------------------------------
    # Write methods
    # ------------------------------------------------------------------

    @gl.public.write
    def register_receipt(
        self,
        reference: str,
        amount: u256,
        currency: str,
        description: str,
        evidence_url: str,
    ) -> str:
        """Register a new receipt for the caller (the issuer).

        Port of the Solidity `open(invoiceReference, amount)`. Returns the
        deterministic receipt id.
        """
        if reference == "":
            raise gl.vm.UserError("Invalid receipt: reference must not be empty")
        if int(amount) == 0:
            raise gl.vm.UserError("Invalid receipt: amount must be positive")

        issuer = gl.message.sender_address
        receipt_id = self._receipt_id(issuer.as_hex, reference)
        if receipt_id in self.receipts:
            raise gl.vm.UserError("Invalid receipt: already registered")

        receipt = Receipt(
            id=receipt_id,
            issuer=issuer.as_hex,
            reference=reference,
            amount=u256(int(amount)),
            currency=currency,
            description=description,
            evidence_url=evidence_url,
            payer="",
            status="open",
            verification_status="unverified",
            verification_details="",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self.receipts[receipt_id] = receipt

        ids = json.loads(self.issuer_index.get(issuer) or "[]")
        ids.append(receipt_id)
        self.issuer_index[issuer] = json.dumps(ids)

        return receipt_id

    @gl.public.write.payable
    def pay_receipt(self, receipt_id: str) -> None:
        """Settle an open receipt by sending exactly its amount in GEN.

        Port of the Solidity `pay(id)`. The GEN received with the call is
        forwarded in full to the issuer, so the contract holds no balance —
        the same property the original got from `transferFrom`.
        """
        receipt = self._get_receipt(receipt_id)
        if receipt.status != "open":
            raise gl.vm.UserError("Receipt unavailable")
        if gl.message.value != receipt.amount:
            raise gl.vm.UserError("Payment must equal the receipt amount")

        receipt.payer = gl.message.sender_address.as_hex
        receipt.status = "paid"
        self.receipts[receipt_id] = receipt

        _Payee(Address(receipt.issuer)).emit_transfer(value=gl.message.value)

    @gl.public.write
    def cancel_receipt(self, receipt_id: str) -> None:
        """Cancel an unpaid receipt. Only the issuer can cancel.

        Port of the Solidity `cancel(id)`.
        """
        receipt = self._get_receipt(receipt_id)
        if receipt.issuer != gl.message.sender_address.as_hex:
            raise gl.vm.UserError("Only the issuer can cancel this receipt")
        if receipt.status != "open":
            raise gl.vm.UserError("Receipt unavailable")

        receipt.status = "cancelled"
        self.receipts[receipt_id] = receipt

    @gl.public.write
    def verify_receipt(self, receipt_id: str) -> None:
        """Verify a receipt against its evidence URL via web + LLM consensus.

        Only the issuer can request verification. Records
        ``verification_status`` as "verified" when every judged field
        matches, otherwise "mismatch", plus the per-field verdict JSON.
        """
        receipt = self._get_receipt(receipt_id)
        if receipt.issuer != gl.message.sender_address.as_hex:
            raise gl.vm.UserError("Only the issuer can verify this receipt")
        if receipt.status == "cancelled":
            raise gl.vm.UserError("Receipt unavailable")
        if receipt.evidence_url == "":
            raise gl.vm.UserError("Receipt has no evidence URL")

        verdict = self._check_evidence(receipt)
        all_match = (
            bool(verdict.get("amount_matches"))
            and bool(verdict.get("currency_matches"))
            and bool(verdict.get("description_matches"))
        )
        receipt.verification_status = "verified" if all_match else "mismatch"
        receipt.verification_details = json.dumps(verdict, sort_keys=True)
        self.receipts[receipt_id] = receipt

    # ------------------------------------------------------------------
    # View methods
    # ------------------------------------------------------------------

    @gl.public.view
    def get_receipt(self, receipt_id: str) -> dict:
        return self._receipt_to_dict(self._get_receipt(receipt_id))

    @gl.public.view
    def get_receipts_by_issuer(self, issuer_address: str) -> list:
        ids = json.loads(self.issuer_index.get(Address(issuer_address)) or "[]")
        return [self._receipt_to_dict(self.receipts[i]) for i in ids]

    @gl.public.view
    def get_all_receipts(self) -> dict:
        return {rid: self._receipt_to_dict(r) for rid, r in self.receipts.items()}
