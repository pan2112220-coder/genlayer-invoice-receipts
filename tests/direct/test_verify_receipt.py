"""Tests for evidence verification — requires web + LLM mocks.

Follows the official boilerplate's resolve-bet test pattern: the evidence
page fetch is mocked with mock_web and the LLM verdict with mock_llm. The
contract canonicalises the verdict JSON and compares it across validators
with the strict Equivalence Principle, so the mocked JSON below is written
in the contract's canonical field set.
"""

import json

CONTRACT = "contracts/invoice_receipts.py"
EVIDENCE_URL = "https://evidence.example.com/inv-001"


def _setup_evidence_mocks(vm, amount_matches, currency_matches, description_matches):
    """Register web and LLM mocks for evidence verification."""
    vm.mock_web(
        r".*evidence\.example\.com.*",
        {
            "status": 200,
            "body": "Invoice INV-001 — Consulting services, October. "
            "Total due: 125.00 USD.",
        },
    )
    vm.mock_llm(
        r".*Verify this invoice evidence.*",
        json.dumps(
            {
                "amount_matches": amount_matches,
                "currency_matches": currency_matches,
                "description_matches": description_matches,
            }
        ),
    )


def _register_with_evidence(contract):
    return contract.register_receipt(
        "INV-001", 12500, "USD", "Consulting services, October", EVIDENCE_URL
    )


def test_verify_matching_evidence(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = _register_with_evidence(contract)

    _setup_evidence_mocks(direct_vm, True, True, True)
    contract.verify_receipt(receipt_id)

    receipt = contract.get_receipt(receipt_id)
    assert receipt["verification_status"] == "verified"
    details = json.loads(receipt["verification_details"])
    assert details == {
        "amount_matches": True,
        "currency_matches": True,
        "description_matches": True,
    }
    # Verification does not change the payment state.
    assert receipt["status"] == "open"


def test_verify_mismatched_amount(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = _register_with_evidence(contract)

    _setup_evidence_mocks(direct_vm, False, True, True)
    contract.verify_receipt(receipt_id)

    receipt = contract.get_receipt(receipt_id)
    assert receipt["verification_status"] == "mismatch"
    details = json.loads(receipt["verification_details"])
    assert details["amount_matches"] is False


def test_verify_without_evidence_url_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = contract.register_receipt("INV-002", 100, "GEN", "No evidence", "")

    with direct_vm.expect_revert("no evidence URL"):
        contract.verify_receipt(receipt_id)


def test_verify_by_non_issuer_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = _register_with_evidence(contract)

    direct_vm.sender = direct_bob
    with direct_vm.expect_revert("Only the issuer can verify"):
        contract.verify_receipt(receipt_id)


def test_verify_cancelled_receipt_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    receipt_id = _register_with_evidence(contract)
    contract.cancel_receipt(receipt_id)

    with direct_vm.expect_revert("Receipt unavailable"):
        contract.verify_receipt(receipt_id)
