# HashHaven Coin (HHV) — Qt 6 Desktop Wallet

Official non-custodial desktop wallet for **HashHaven Coin (`HHV`)**, a Neurai-derived KawPoW chain with Bitcoin/Ravencoin-style JSON-RPC.

- **Node / consensus:** https://github.com/Hashhaven-eu/hashhaven-coin
- **Explorer:** https://hashhaven.eu/explorer/hhv
- **Pool:** https://hashhaven.eu

## What changed in v1.2.0

The previous GUI generated addresses and looked up explorer balances, but it could not send HHV and it stored backups as plaintext JSON. This release makes the wallet usable:

- **Send** through a local `hashhavend` wallet: address validation, amount + fee, confirmation dialog, error handling, and the resulting txid
- **Receive** tab with address QR code
- **Transaction history** and balance from the node
- **Encrypted backups** (scrypt + AES-256-GCM) and restore
- **Node wallet encryption / unlock / lock** (`encryptwallet`, `walletpassphrase`, `walletlock`)
- Windows x64 `.exe` and Linux builds from GitHub Actions

Private keys, seeds, and passphrases are never written to the status bar. The GUI does not display WIFs.

## Design

The original GUI never talked to the node. Keys lived in `~/.hashhaven-wallet.json` as plaintext WIF, and balances came from the explorer API. The explorer has no UTXO or broadcast endpoints, so a light client cannot safely spend.

Spending therefore uses the local node wallet over JSON-RPC (`sendtoaddress`, `settxfee`, `listtransactions`, `getbalance`, `getnewaddress`). That is the same model exchanges and the CLI already use. If the node is offline, the GUI stays in watch-only / explorer mode and sending is disabled.

Default RPC ports:

| Network | RPC port | Address prefix |
|---|---|---|
| main | 18766 | `H...` (P2PKH 40), `h...` (P2SH 100) |
| test | 28766 | `t...` |
| regtest | 38766 | `t...` |

The node data directory is still `~/.neurai` (Windows: `%APPDATA%\Neurai`) with `neurai.conf`. Cookie auth is auto-detected when RPC user/password are empty.

## Quick start (from source)

```bash
git clone https://github.com/Hashhaven-eu/hashhaven-wallet-gui.git
cd hashhaven-wallet-gui
pip install -r requirements.txt
python wallet_qt.py
```

A Tkinter fallback is in `wallet_gui.py`.

### Connect to a node

1. Start the daemon with RPC enabled, for example:

```bash
hashhavend -daemon -server -rpcuser=hhv -rpcpassword=choose-a-strong-password
```

2. Open the wallet **Wallet** tab, set host `127.0.0.1`, port `18766` (mainnet), and the RPC user/password. Save & Connect.
3. If the node wallet is encrypted, click **Unlock Wallet** before sending.

On first connect the GUI will create a receive address if the node wallet has none.

### Send HHV

1. Open **Send**.
2. Enter a destination address, amount, and fee (HHV per kB).
3. Review the confirmation dialog (recipient amount, fee, wallet debit).
4. After broadcast the wallet shows the txid.

Invalid addresses, too many decimal places, dust, insufficient funds, a locked wallet, and RPC errors are reported in the GUI.

### Receive

Open **Receive**, copy the address or scan the QR code. Use **New Receive Address** to generate another address from the node wallet.

### Encrypted backups

- **Encrypted Backup...** writes a password-protected `.hhv` file (scrypt + AES-256-GCM). If the node is connected, the backup also contains the node `wallet.dat` bytes from `backupwallet`.
- **Backup Node wallet.dat...** calls the node's `backupwallet` RPC and writes the raw wallet file.
- **Restore Backup...** decrypts a `.hhv` file. GUI-held keys are imported with `importprivkey` when the node is connected. If the backup contains node wallet bytes, they are written next to the backup as `<backup>.wallet.dat` so you can stop the node and replace `wallet.dat`.
- **Encrypt Node Wallet** calls `encryptwallet`. The daemon stops after encryption; restart `hashhavend`, then unlock from the GUI.

Keep the backup password offline. A lost password cannot be recovered.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Covered: address validation, amount/fee math, encrypted backup roundtrip.

### Regtest send test (developers)

The public v1.0.0 Linux node binary starts on mainnet, but its testnet/regtest genesis asserts fail. Current `hashhaven-coin` source still asserts a regtest genesis hash that did not match the hash computed on this Ubuntu 24.04 build, so the local test node used for wallet verification printed the computed hash and continued. Build the node, then:

```bash
./src/neuraid -regtest -daemon -server -rpcuser=hhv -rpcpassword=hhvtest -fallbackfee=0.01
./src/neurai-cli -regtest -rpcuser=hhv -rpcpassword=hhvtest getnewaddress
# mine spendable coins (coinbase maturity is 100 blocks on this chain family)
ADDR=$(./src/neurai-cli -regtest -rpcuser=hhv -rpcpassword=hhvtest getnewaddress)
./src/neurai-cli -regtest -rpcuser=hhv -rpcpassword=hhvtest generatetoaddress 101 "$ADDR"
```

Point the GUI Wallet tab at `127.0.0.1:38766`, network `regtest`, and send a small amount to another regtest address.

This wallet was verified that way: after mining 101 blocks, the GUI sent 1.5 HHV (`ea7cb91d0652df8b958fbd450d2e5d89f55cbbd6681799c1570f09d7ac3a1d25`) and later 0.75 HHV (`7fe402829c60c809996c284f752bd2a3c0eeea917476fe4d9087fa915e7db145`). Node wallet encryption, unlock, and a locked-send rejection were also checked. Encrypted `.hhv` backups round-tripped, including embedded `wallet.dat` bytes.

## Prebuilt binaries

On each `v*` tag, GitHub Actions builds:

- `HashHavenWallet-windows-x64.exe`
- `HashHavenWallet-linux-x86_64`
- `SHA256SUMS`

and uploads them to the GitHub Release. Verify with:

```bash
sha256sum -c SHA256SUMS
```

Windows SmartScreen may warn on an unsigned executable; check the hash before running.

## CLI reminder

```bash
hashhavend -daemon
hashhaven-cli getnewaddress "mining"
hashhaven-cli backupwallet ~/hhv-wallet-backup.dat
hashhaven-cli getbalance
```

Depending on the node build, the binaries may still be named `neuraid` / `neurai-cli`.
