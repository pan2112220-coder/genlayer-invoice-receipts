"""Tests for receipt payment — mirrors the Solidity `pay` behaviour.

Payment is in GEN via the payable `pay_receipt`: the direct VM's `value`
cheatcode (direct_vm.value) sets the GEN sent with the call, which the
contract reads as gl.message.value and forwards to the issuer.
"""

from tests.direct.conftest import to_hex

CONTRACT = "contracts/invoice_receipts.py"
AMOUNT = 1000  # GEN wei in these tests; the contract treats it as opaque units


def _open_receipt(contract):
    return contract.register_receipt(
        "INV-100", AMOUNT, "GEN", "Hosting, one month", ""
    )


def test_pay_open_receipt(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)
    bob = to_hex(direct_bob)

    direct_vm.sender = direct_alice
    receipt_id = _open_receipt(contract)

    direct_vm.sender = direct_bob
    direct_vm.value = AMOUNT
    contract.pay_receipt(receipt_id)

    receipt = contract.get_receipt(receipt_id)
    assert receipt["status"] == "paid"
    assert receipt["payer"] == bob


def test_pay_wrong_amount_fails(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)

    direct_vm.sender = direct_alice
    receipt_id = _open_receipt(contract)

    direct_vm.sender = direct_bob
    direct_vm.value = AMOUNT - 1
    with direct_vm.expect_revert("must equal the receipt amount"):
        contract.pay_receipt(receipt_id)

    # Still open and unpaid after the failed attempt.
    receipt = contract.get_receipt(receipt_id)
    assert receipt["status"] == "open"
    assert receipt["payer"] == ""


def test_pay_twice_fails(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)

    direct_vm.sender = direct_alice
    receipt_id = _open_receipt(contract)

    direct_vm.sender = direct_bob
    direct_vm.value = AMOUNT
    contract.pay_receipt(receipt_id)

    with direct_vm.expect_revert("Receipt unavailable"):
        contract.pay_receipt(receipt_id)


def test_pay_unknown_receipt_fails(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)
    alice = to_hex(direct_alice)

    direct_vm.sender = direct_bob
    direct_vm.value = AMOUNT
    with direct_vm.expect_revert("Receipt unavailable"):
        contract.pay_receipt(f"{alice}:NOPE")


def test_pay_cancelled_receipt_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    contract = direct_deploy(CONTRACT)

    direct_vm.sender = direct_alice
    receipt_id = _open_receipt(contract)
    contract.cancel_receipt(receipt_id)

    direct_vm.sender = direct_bob
    direct_vm.value = AMOUNT
    with direct_vm.expect_revert("Receipt unavailable"):
        contract.pay_receipt(receipt_id)
