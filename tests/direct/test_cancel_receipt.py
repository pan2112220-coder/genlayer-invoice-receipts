"""Tests for receipt cancellation — mirrors the Solidity `cancel` behaviour:
only the issuer can cancel, and only while the receipt is unpaid."""

from tests.direct.conftest import to_hex

CONTRACT = "contracts/invoice_receipts.py"


def _open_receipt(contract):
    return contract.register_receipt("INV-200", 500, "GEN", "Design work", "")


def test_issuer_cancels_open_receipt(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = _open_receipt(contract)

    contract.cancel_receipt(receipt_id)

    receipt = contract.get_receipt(receipt_id)
    assert receipt["status"] == "cancelled"
    assert receipt["payer"] == ""


def test_non_issuer_cannot_cancel(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = _open_receipt(contract)

    direct_vm.sender = direct_bob
    with direct_vm.expect_revert("Only the issuer can cancel"):
        contract.cancel_receipt(receipt_id)

    receipt = contract.get_receipt(receipt_id)
    assert receipt["status"] == "open"


def test_cancel_paid_receipt_fails(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = _open_receipt(contract)

    direct_vm.sender = direct_bob
    direct_vm.value = 500
    contract.pay_receipt(receipt_id)

    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Receipt unavailable"):
        contract.cancel_receipt(receipt_id)


def test_cancel_unknown_receipt_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    alice = to_hex(direct_alice)

    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Receipt unavailable"):
        contract.cancel_receipt(f"{alice}:NOPE")
