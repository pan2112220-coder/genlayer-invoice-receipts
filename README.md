# InvoiceReceipts for GenLayer

A GenLayer Intelligent Contract (Python) port of the Solidity
[`InvoiceReceipts`](https://github.com/pan2112220-coder/aevum-invoice-receipts)
contract, extended with GenLayer's native web + LLM verification.

An issuer (merchant) registers an invoice/receipt record scoped to their own
address. Anyone can settle an open receipt exactly once by sending its exact
amount in GEN; the GEN is forwarded straight to the issuer, so the contract
never holds a balance. The issuer can cancel an unpaid receipt. On top of the
original flow, the issuer can ask the network to **verify** a receipt against
a public evidence page: the contract fetches the page, an LLM judges whether
it shows an invoice matching the registered amount, currency and description,
and the verdict is recorded under the Equivalence Principle.

## What it does

| Method | Type | Behaviour |
|---|---|---|
| `register_receipt(reference, amount, currency, description, evidence_url)` | write | Registers a receipt for the caller (issuer) and returns its deterministic id `"<issuer hex>:<reference>"`. Reverts on empty reference, zero amount, or a duplicate (issuer, reference) pair. |
| `pay_receipt(receipt_id)` | write, payable | Settles an open receipt: the GEN sent with the call must equal the receipt amount. Records the payer, marks the receipt `paid`, and forwards the full amount to the issuer. |
| `cancel_receipt(receipt_id)` | write | Issuer-only; cancels an `open` receipt. |
| `verify_receipt(receipt_id)` | write | Issuer-only. Fetches `evidence_url`, LLM-judges amount/currency/description against the registered claim, and records `verification_status` (`verified` / `mismatch`) plus the per-field verdict. |
| `get_receipt(receipt_id)` | view | Returns one receipt as a dict. |
| `get_receipts_by_issuer(address)` | view | Returns all receipts of one issuer (via the per-issuer index). |
| `get_all_receipts()` | view | Returns every receipt, keyed by id. |

Receipt fields: `id`, `issuer`, `reference`, `amount` (in the currency's
smallest unit — GEN wei for GEN, cents for USD, …), `currency`,
`description`, `evidence_url`, `payer` (empty while unpaid), `status`
(`open` / `paid` / `cancelled`), `verification_status`
(`unverified` / `verified` / `mismatch`), `verification_details` (canonical
JSON of the last verdict), `created_at` (transaction timestamp).

## How it maps from the Solidity original

| Solidity (`InvoiceReceipts.sol`) | GenLayer port | Notes |
|---|---|---|
| `struct Invoice { merchant, amount, payer, cancelled }` | `@allow_storage @dataclass Receipt` | Adds `currency`, `description`, `evidence_url`, a `status` string (replaces the `payer != 0` / `cancelled` flag pair), verification fields, and `created_at`. |
| `invoiceId = keccak256(merchant, invoiceReference)` | `id = "<issuer hex>:<reference>"` | Same scoping rule — ids are deterministic per (issuer, reference) and different issuers may reuse a reference. The id is a readable string instead of a hash. |
| `open(bytes32 invoiceReference, uint256 amount)` | `register_receipt(reference, amount, currency, description, evidence_url)` | Same validation: non-empty reference, non-zero amount, no duplicates. |
| `pay(id)` pulling ERC-20 via `transferFrom(payer → merchant)` | `pay_receipt(id)`, `@gl.public.write.payable`, GEN forwarded to the issuer with `emit_transfer` | Same economics: exact amount, exactly once, contract holds no balance. Difference: the Solidity transfer is atomic, while the GenLayer forward is an external message executed on finalisation (see *Known differences*). |
| `cancel(id)` | `cancel_receipt(id)` | Same rule: issuer only, unpaid only. |
| Events `InvoiceOpened/Paid/Cancelled` | — | No event API is used; state is read through the view methods instead. |
| Errors `InvalidInvoice` / `InvoiceUnavailable` / `TransferFailed` | `gl.vm.UserError` with messages starting `Invalid receipt: …` / `Receipt unavailable` / `Payment must equal the receipt amount` | — |
| Immutable ERC-20 `token` set in the constructor | — | GenLayer value is native GEN, so there is no token address and the constructor takes no arguments. |

### Why the verification step is a genuine GenLayer fit

Checking "does this web page show an invoice for 125.00 USD for consulting
services?" is a judgement call over unstructured data — exactly what
Intelligent Contracts are for. The design follows the official FootballBets
example: the non-deterministic work (web render + `exec_prompt` with
`response_format="json"`) produces a small all-boolean JSON verdict,
canonicalised with `json.dumps(..., sort_keys=True)`, and validators compare
it with `gl.eq_principle.strict_eq`. Free-text LLM output is never compared
directly.

## Project layout

```
contracts/
  invoice_receipts.py      # the Intelligent Contract
tests/
  direct/                  # fast in-memory tests (no Studio needed)
    conftest.py
    test_register_receipt.py
    test_pay_receipt.py
    test_cancel_receipt.py
    test_verify_receipt.py
requirements.txt           # same pins as genlayer-project-boilerplate
gltest.config.yaml         # test network configuration
DEPLOY.md                  # exact deployment command sequence
```

## Run the tests

Direct-mode tests run the contract in memory with web/LLM calls mocked
(~ms per test, no Studio or network needed):

```shell
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# optional but recommended: lint first
genvm-lint check contracts/invoice_receipts.py

pytest tests/direct/ -v
```

The payment tests set the GEN sent with a call through the direct VM's
`value` cheatcode (`direct_vm.value = amount`), and the verification tests
mock the evidence page and the LLM verdict (`mock_web` / `mock_llm`), the
same patterns as the official boilerplate's direct tests.

## Deploy

See [DEPLOY.md](DEPLOY.md) for the exact `genlayer` CLI command sequence for
Studionet and Testnet Bradbury. The contract's constructor takes no
arguments, so deployment needs no `--args`.

## Known differences and limitations

- **Forwarding is not atomic.** In the Solidity original, `transferFrom`
  either moves the tokens or the whole `pay` reverts. On GenLayer the GEN
  forward is an external message that executes when the transaction
  finalises; per the official Value Transfers docs, if that child
  transaction fails the value is not automatically returned. The receipt is
  already marked `paid` at that point. Acceptable for testnet use; worth
  knowing before any mainnet use.
- **Amounts are opaque smallest units.** The contract never converts
  currencies; the verification prompt explains the smallest-unit convention
  to the judging LLM (e.g. registered `12500 USD` matches a page showing
  `125.00 USD`).
- **Evidence pages must be publicly fetchable** by validators at verify
  time, and verification costs a consensus transaction with an LLM call —
  it is a deliberate, issuer-triggered step, not an automatic one.
