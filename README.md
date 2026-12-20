# HashHaven Coin (HHV) — Qt 6 Desktop Wallet & CLI Guide

Official lightweight **non-custodial Qt 6 Desktop Wallet** (`PySide6`) for **HashHaven Coin (`HHV`)** — 100% KawPoW GPU PoW, Fair Launch, 0% Premine.

- **Main Coin Repo:** https://github.com/Hashhaven-eu/hashhaven-coin
- **Live Pool & Mining:** https://hashhaven.eu/pools/hhv
- **Blockchain Explorer:** https://hashhaven.eu/explorer/hhv
- **Supply & Tokenomics:** https://hashhaven.eu/explorer/hhv/supply

---

## Features (Qt 6 Wallet — `wallet_qt.py`)
- Modern dark-glass **Qt 6 (`PySide6`)** UI matching HashHaven.eu
- Generate new offline **`H...`** HHV mainnet addresses (compressed secp256k1 + Base58Check prefix `40`)
- Import / export private keys (`WIF`)
- Live balance & transaction count lookup via `https://hashhaven.eu/explorer/hhv/api`
- One-click clipboard copy & explorer link
- Local JSON wallet backup (`~/.hashhaven-wallet.json`)

## Quick Start (Qt 6 Wallet)
```bash
git clone https://github.com/Hashhaven-eu/hashhaven-wallet-gui.git
cd hashhaven-wallet-gui
pip install -r requirements.txt
python wallet_qt.py
```

*(A lightweight Tkinter fallback is also included as `wallet_gui.py`.)*

---

## CLI Wallet Guide (`hashhavend` / `hashhaven-cli`)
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
