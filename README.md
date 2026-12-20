# HashHaven Coin (HHV) — Desktop Wallet GUI & CLI Guide

Official lightweight **non-custodial Desktop Wallet GUI** for **HashHaven Coin (`HHV`)** — 100% KawPoW GPU PoW, Fair Launch, 0% Premine.

- **Main Coin Repo:** https://github.com/Hashhaven-eu/hashhaven-coin
- **Live Pool & Mining:** https://hashhaven.eu/pools/hhv
- **Blockchain Explorer:** https://hashhaven.eu/explorer/hhv
- **Supply & Tokenomics:** https://hashhaven.eu/explorer/hhv/supply

---

## Features (Desktop GUI)
- Generate new offline **`H...`** HHV mainnet addresses (compressed secp256k1 + Base58Check prefix `40`)
- Import / export private keys (`WIF`)
- Live balance & transaction count lookup via `https://hashhaven.eu/explorer/hhv/api`
- One-click clipboard copy & explorer link
- Local JSON wallet backup (`~/.hashhaven-wallet.json`)

## Quick Start (Desktop GUI)
```bash
git clone https://github.com/Hashhaven-eu/hashhaven-wallet-gui.git
cd hashhaven-wallet-gui
pip install -r requirements.txt
python wallet_gui.py
```

---

## CLI Wallet Guide (`hashhavend` / `hashhaven-cli`)
If you prefer the full-node CLI wallet from [hashhaven-coin](https://github.com/Hashhaven-eu/hashhaven-coin/releases/latest):

```bash
# 1. Start the daemon
./hashhavend -daemon

# 2. Create a wallet (only once)
./hashhaven-cli createwallet "mywallet"

# 3. Generate a new HHV address (starts with "H...")
./hashhaven-cli getnewaddress "mining"

# 4. Back up your wallet immediately!
./hashhaven-cli backupwallet ~/hhv-wallet-backup.dat

# 5. Check your balance
./hashhaven-cli getbalance
```

> **Security Warning:** Always keep a backup of your wallet file (`hhv-wallet-backup.json` or `.dat`) offline. Never share your private key (WIF).
