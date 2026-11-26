# Deploy notes — InvoiceReceipts (GenLayer)

Exact command sequence for deploying `contracts/invoice_receipts.py`.
The contract's `__init__` takes no arguments, so no `--args` are needed.

> **Status: NOT deployed yet.** The one remaining step is the deployer
> account (step 2): the GenLayer CLI manages its own encrypted keystore and
> the documented CLI flow has no raw-private-key import, so a dedicated CLI
> account must be created (or an existing keystore supplied) before the
> deploy commands below can run. Everything else is ready: contract written,
> direct tests written, commands verified against the official docs.

## 0. Prerequisites

```bash
# GenLayer CLI (Node.js required)
npm install -g genlayer@latest        # stable 0.39 line
# NOTE: for Studio v0.123+ environments (studio-dev), the matching CLI is
# the release candidate instead:
# npm install -g genlayer@rc          # v0.40.0-rc.x

# Python test tooling (for the pre-deploy checks in step 1)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## 1. Pre-deploy checks

```bash
genvm-lint check contracts/invoice_receipts.py
pytest tests/direct/ -v
```

## 2. Create the deployer account (TODO — the remaining step)

```bash
genlayer account create --name invoice-deployer   # --name is required;
                                                  # creates an encrypted keystore
genlayer account                                  # shows address, balance, active network
genlayer account unlock                           # cache the key in the OS keychain
```

On Studionet no funding is needed to deploy: on Studio v0.123+, if the
sender's balance is below the fee deposit, Studio credits the shortfall
before debiting it, so a new 0-GEN account can deploy. To hold a balance
anyway (e.g. to exercise `pay_receipt` from the CLI), fund the CLI address
with the same `sim_fundAccount` RPC the Studio faucet button calls
(amount in wei; below is 100 GEN):

```bash
curl -s https://studio.genlayer.com/api \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"sim_fundAccount","params":["<your-cli-address>",100000000000000000000]}'
```

## 3. Deploy to Studionet

```bash
genlayer network set studionet
genlayer network info                 # confirm RPC + chain ID before signing

genlayer deploy --contract contracts/invoice_receipts.py

genlayer receipt <txId>               # wait for FINALIZED; a tx hash alone
                                      # does not mean the deploy succeeded
```

## 4. Deploy to Testnet Bradbury

```bash
genlayer network set testnet-bradbury
genlayer network info

genlayer deploy --contract contracts/invoice_receipts.py

genlayer receipt <txId>
```

Bradbury notes:

- Bradbury and Clarke share the GenLayer Chain (chain ID 4221,
  RPC `https://rpc.testnet-chain.genlayer.com`); GEN balances are shared.
- Test GEN comes from the official faucet,
  https://testnet-faucet.genlayer.foundation/ — 100 GEN per claim, once per
  week per address, and the faucet requires the claiming address to hold
  **0.01 ETH on Ethereum mainnet** (anti-sybil gate). A fresh zero-balance
  deployer address cannot claim until that condition is met.
- On Consensus v0.6 / Studio v0.123+ environments, a deploy also needs a
  fee distribution from a measured fee profile, otherwise the transaction
  is mined with a *failed* receipt. Generate one from the tests (the suite
  must contain a test that deploys the contract — the direct tests do):

  ```bash
  pip install --pre "genlayer-test>=0.30.0rc2"
  gltest --network studio_devnet --fee-profile fee-profile.json
  genlayer deploy --contract contracts/invoice_receipts.py \
    --fee-profile fee-profile.json
  ```

  (Use the genlayer-test network name of the target environment; for
  Studio-dev it is `studio_devnet` while the CLI alias is `studio-dev`.)

## 5. First interactions (after a successful deploy)

```bash
# Register a receipt (issuer = the CLI account)
genlayer write <contract-address> register_receipt \
  --args "INV-001" 12500 "USD" "Consulting services, October" \
  "https://evidence.example.com/inv-001"

# Read it back
genlayer call <contract-address> get_receipt \
  --args "<issuer-hex>:INV-001"

# Verify it against its evidence page (issuer only, costs a consensus tx)
genlayer write <contract-address> verify_receipt \
  --args "<issuer-hex>:INV-001"
```

Record the deployed contract address and the deploy transaction id here
once step 3 or 4 has been run:

- Network:
- Contract address:
- Deploy tx id:
