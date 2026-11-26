"""Tests for receipt registration (deterministic — no mocks needed).

Mirrors the Solidity `open` behaviour: an issuer registers a receipt scoped
to their own address and reference; duplicates and invalid input revert.
"""

from tests.direct.conftest import to_hex

CONTRACT = "contracts/invoice_receipts.py"


def _register(contract, reference="INV-001", amount=12500, currency="USD",
              description="Consulting services, October",
              evidence_url="https://evidence.example.com/inv-001"):
    return contract.register_receipt(
        reference, amount, currency, description, evidence_url
    )


def test_register_and_read_back(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    alice = to_hex(direct_alice)

    receipt_id = _register(contract)

    # The id is deterministic and scoped to the issuer, like the Solidity
    # invoiceId(merchant, reference).
    assert receipt_id == f"{alice}:INV-001"

    receipt = contract.get_receipt(receipt_id)
    assert receipt["id"] == receipt_id
    assert receipt["issuer"] == alice
    assert receipt["reference"] == "INV-001"
    assert receipt["amount"] == 12500
    assert receipt["currency"] == "USD"
    assert receipt["description"] == "Consulting services, October"
    assert receipt["evidence_url"] == "https://evidence.example.com/inv-001"
    assert receipt["payer"] == ""
    assert receipt["status"] == "open"
    assert receipt["verification_status"] == "unverified"
    assert receipt["verification_details"] == ""
    assert receipt["created_at"] != ""


def test_register_duplicate_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice

    _register(contract)

    with direct_vm.expect_revert("already registered"):
        _register(contract)


def test_register_empty_reference_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice

    with direct_vm.expect_revert("reference must not be empty"):
        _register(contract, reference="")


def test_register_zero_amount_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice

    with direct_vm.expect_revert("amount must be positive"):
        _register(contract, amount=0)


def test_same_reference_different_issuers(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    contract = direct_deploy(CONTRACT)
    alice = to_hex(direct_alice)
    bob = to_hex(direct_bob)

    direct_vm.sender = direct_alice
    alice_id = _register(contract)

    direct_vm.sender = direct_bob
    bob_id = _register(contract)

    # Same reference string, different issuers -> different receipts.
    assert alice_id == f"{alice}:INV-001"
    assert bob_id == f"{bob}:INV-001"
    assert alice_id != bob_id

    all_receipts = contract.get_all_receipts()
    assert len(all_receipts) == 2
    assert all_receipts[alice_id]["issuer"] == alice
    assert all_receipts[bob_id]["issuer"] == bob


def test_receipts_by_issuer_index(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)
    alice = to_hex(direct_alice)
    bob = to_hex(direct_bob)

    direct_vm.sender = direct_alice
    _register(contract, reference="INV-001")
    _register(contract, reference="INV-002")

    direct_vm.sender = direct_bob
    _register(contract, reference="INV-001")

    alice_receipts = contract.get_receipts_by_issuer(alice)
    assert [r["reference"] for r in alice_receipts] == ["INV-001", "INV-002"]

    bob_receipts = contract.get_receipts_by_issuer(bob)
    assert len(bob_receipts) == 1
    assert bob_receipts[0]["issuer"] == bob


def test_get_unknown_receipt_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    alice = to_hex(direct_alice)

    with direct_vm.expect_revert("Receipt unavailable"):
        contract.get_receipt(f"{alice}:NOPE")
