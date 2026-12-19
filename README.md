# Dragonfly ProofMesh v0.1 — local reference implementation

**A Solana public-good reference implementation:** independently inspect direct payment evidence without requiring access to a wallet, keys, custody, or a proprietary reconciliation service. This is an experimental implementation, not an audited production service, and not a payment processor.

## Run in 2 minutes
Requires Python 3.11+; no third-party Python dependencies.
```sh
python3 -m unittest discover -s tests -v
python3 server.py
```
Open http://127.0.0.1:8765 on the same computer. Use **Scenario lab** first. The standalone HTML companion is a synthetic-only portable walkthrough.

### Optional live configuration
The default public mainnet RPC is one source. It can only yield a provisional match. Set two operator-selected HTTPS RPC endpoints using environment variables (different hosts **and independently operated providers**). Do not paste private RPC credentials into chat or expose them in shared logs. The service does not expose endpoint paths, query strings or credentials in evidence.

```sh
export PROOFMESH_RPC_A='https://your-first-provider.example'
export PROOFMESH_RPC_B='https://your-independent-provider.example'
python3 server.py
```
Use actual endpoints you are authorized to access, not the illustrative URLs above. Enter the public transaction signature, expected sender/recipient wallets, asset and exact amount. For SPL specify the actual mint and decimal precision; token display names are not trusted. Only direct native SOL and legacy SPL transfers with existing source/destination token accounts are supported, including parsed transferChecked. New accounts, closed accounts, Token-2022, CPI-only transfers, complex netting and unsupported transaction versions may produce conservative non-matches or unverifiable results. Reconcile unsupported cases manually; never interpret absence as loss or fraud.

## Trust tiers
| Outcome | Meaning |
| --- | --- |
| Corroborated | Two configured hosts independently returned the same matching result from finalized mainnet transaction data; provider ownership and independence are not proven. |
| Single source | One configured provider found a match; provisional, not allocated. |
| Inconclusive | Provider observations disagree or a provider failed; retry or obtain independent evidence. |
| Pending / failed / mismatch / not found / unverifiable | Not allocated. A missing transaction does not prove nonpayment; wrong amount is a mismatch, not evidence of intent. |
| Allocation conflict | A local invoice or signature is already associated with another expectation. |

## Architecture
- `engine.py`: strict public identifier and exact integer amount validation, mainnet genesis check, finality and transaction status, direct instruction inspection, balance deltas, host-distinct RPC comparison, SHA-256 canonical evidence digest.
- `ledger.py`: atomic SQLite invoice/signature allocation; demo results never allocate. Allocation is a manual association, not on-chain invoice binding; historical transactions and reuse across other installations are not excluded. Local database is not encrypted or shared across installations.
- `server.py`: limited GET/POST interface on localhost and same-origin checks; operator-controlled RPCs, bounded input and RPC bodies, no signing/broadcast methods.
- `web/`: responsive dashboard and synthetic lab.
- `tests/`: deterministic adversarial tests and local integration checks.
- `verify_evidence.py`: offline content integrity check. A checksum is not a signature; anyone can recalculate it for modified content.
- `docs/ROADMAP.md`: proposed public roadmap and acceptance tests.
- `docs/SECURITY.md`: threat model and limitations.
- `.github/workflows/ci.yml`: configured automated checks for future pushes (not run on GitHub yet).

## Privacy / deployment
Inputs are sent to configured RPC services for live verification. Only corroborated live allocations persist in local SQLite; demo reports do not. Downloaded evidence contains public wallet addresses, invoice references, hostnames and derived facts; treat invoice IDs and files as private. Do not use real invoice IDs in public demos. No public internet hosting, user authentication, encryption at rest, monitoring or professional security review included. Never expose the local server outside localhost. Do not collect wallet seed phrases or private keys. No wallet connection required.

## Re-verification
An independent reviewer can re-query the public transaction signature at their own mainnet RPC provider, recompute the expected payment checks and compare facts. The evidence export is a derived observation record, not a signed validator proof or full archived RPC response. For file integrity only:
```sh
python3 verify_evidence.py SYNTHETIC-proofmesh-DEMO-001.json
```

## Status and license
Open-source release candidate, licensed under Apache License 2.0. The owner has approved public release of this code. No published repository, partner adoption, successful live historical transaction match, or grant submission is represented by this local release candidate. See `docs/TEST_REPORT.txt` for tested scope.

## Contributing
Run the automated tests and include test cases when submitting changes. Never include personal transaction details, private keys, RPC credentials, or evidence databases. See `docs/SECURITY.md`.
