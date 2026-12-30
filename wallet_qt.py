"""
HashHaven Coin (HHV) Desktop Wallet — Qt 6 (PySide6)

Spends through a local hashhavend JSON-RPC wallet. Private keys, seeds, and
passphrases are never written to the status bar or logs.
"""
from __future__ import annotations

import io
import os
import sys
import threading
import webbrowser
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal, QObject, QTimer
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import wallet_core as core
from wallet_backup import BackupError
from wallet_rpc import RPCError
from wallet_session import WalletSession, load_settings, save_settings

QSS = """
QMainWindow, QWidget {
    background-color: #0b0f17;
    color: #f3f4f6;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QWidget#HeaderCard, QWidget#PanelCard, QWidget#BottomBar {
    background-color: #121826;
    border: 1px solid #1f2937;
    border-radius: 12px;
}
QLabel#TitleLabel {
    font-size: 19px;
    font-weight: 700;
    color: #f8fafc;
}
QLabel#SubtitleLabel { font-size: 12px; color: #9ca3af; }
QLabel#NetBadge {
    color: #38bdf8;
    font-family: "Consolas", monospace;
    font-size: 12px;
    font-weight: 600;
    background-color: #0f172a;
    border: 1px solid #1e3a5f;
    border-radius: 8px;
    padding: 5px 10px;
}
QPushButton {
    background-color: #1e293b;
    color: #f3f4f6;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover { background-color: #273549; border-color: #38bdf8; }
QPushButton#PrimaryBtn {
    background-color: #b7ff5a; color: #0b0f17; border: 1px solid #b7ff5a;
}
QPushButton#PrimaryBtn:hover { background-color: #c9ff82; }
QPushButton#DangerBtn {
    background-color: #2a161a; color: #f87171; border: 1px solid #7f1d1d;
}
QTabWidget::pane { border: 1px solid #1f2937; border-radius: 8px; }
QTabBar::tab {
    background: #121826; color: #9ca3af; padding: 8px 14px; margin-right: 4px;
    border-top-left-radius: 8px; border-top-right-radius: 8px;
}
QTabBar::tab:selected { color: #b7ff5a; background: #1e293b; }
QLineEdit, QComboBox, QTextEdit {
    background: #0f1623; color: #f3f4f6; border: 1px solid #334155;
    border-radius: 6px; padding: 6px;
}
QTableWidget {
    background-color: #0f1623; border: 1px solid #1f2937; border-radius: 8px;
    gridline-color: #1f2937; selection-background-color: #1e293b; selection-color: #b7ff5a;
}
QHeaderView::section {
    background-color: #161f33; color: #38bdf8; padding: 8px; border: none;
    border-bottom: 1px solid #1f2937; font-weight: 700;
}
"""


class Bridge(QObject):
    status = Signal(str)
    refreshed = Signal()
    error = Signal(str)


def qr_pixmap(text: str, size: int = 220) -> QPixmap:
    import qrcode

    img = qrcode.make(text)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    pix = QPixmap()
    pix.loadFromData(buf.getvalue(), "PNG")
    return pix.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class HashHavenQtWallet(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("HashHaven Coin (HHV) — Qt Wallet v1.2.0")
        self.resize(980, 680)
        self.setMinimumSize(860, 600)

        self.session = WalletSession(load_settings())
        self.bridge = Bridge()
        self.bridge.status.connect(self._set_status)
        self.bridge.refreshed.connect(self._apply_refresh)
        self.bridge.error.connect(self._show_error)
        self.addresses: List[Dict[str, Any]] = []
        self.history: List[Dict[str, Any]] = []

        self._build_ui()
        self._connect_and_refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._connect_and_refresh)
        self.timer.start(20000)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main = QVBoxLayout(root)
        main.setContentsMargins(16, 14, 16, 14)
        main.setSpacing(10)

        hdr = QWidget()
        hdr.setObjectName("HeaderCard")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 12, 16, 12)
        title_box = QVBoxLayout()
        t = QLabel("HASHHAVEN WALLET")
        t.setObjectName("TitleLabel")
        s = QLabel("Non-custodial HHV desktop wallet · node RPC spending · encrypted backups")
        s.setObjectName("SubtitleLabel")
        title_box.addWidget(t)
        title_box.addWidget(s)
        hl.addLayout(title_box)
        hl.addStretch()
        self.net_badge = QLabel("Connecting...")
        self.net_badge.setObjectName("NetBadge")
        hl.addWidget(self.net_badge)
        main.addWidget(hdr)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._overview_tab(), "Overview")
        self.tabs.addTab(self._send_tab(), "Send")
        self.tabs.addTab(self._receive_tab(), "Receive")
        self.tabs.addTab(self._history_tab(), "Transactions")
        self.tabs.addTab(self._wallet_tab(), "Wallet")
        main.addWidget(self.tabs, 1)

        bot = QWidget()
        bot.setObjectName("BottomBar")
        bl = QHBoxLayout(bot)
        bl.setContentsMargins(12, 10, 12, 10)
        self.status_lbl = QLabel("Ready")
        self.status_lbl.setStyleSheet("color: #9ca3af; font-family: Consolas, monospace; font-size: 11px;")
        bl.addWidget(self.status_lbl)
        bl.addStretch()
        main.addWidget(bot)

    def _overview_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.balance_lbl = QLabel("Balance: —")
        self.balance_lbl.setFont(QFont("Consolas", 18, QFont.Bold))
        self.lock_lbl = QLabel("Wallet: not connected")
        lay.addWidget(self.balance_lbl)
        lay.addWidget(self.lock_lbl)

        bar = QHBoxLayout()
        btn_ref = QPushButton("Refresh")
        btn_ref.clicked.connect(self._connect_and_refresh)
        btn_new = QPushButton("+ New Address")
        btn_new.setObjectName("PrimaryBtn")
        btn_new.clicked.connect(self.on_new_address)
        btn_imp = QPushButton("Import WIF")
        btn_imp.clicked.connect(self.on_import_wif)
        btn_exp = QPushButton("Open Explorer")
        btn_exp.clicked.connect(lambda: webbrowser.open("https://hashhaven.eu/explorer/hhv"))
        for b in (btn_ref, btn_new, btn_imp):
            bar.addWidget(b)
        bar.addStretch()
        bar.addWidget(btn_exp)
        lay.addLayout(bar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Label", "HHV Address", "Balance (HHV)"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_select_address)
        lay.addWidget(self.table, 1)

        copy_row = QHBoxLayout()
        btn_copy = QPushButton("Copy Selected Address")
        btn_copy.clicked.connect(self.on_copy_address)
        btn_view = QPushButton("View on Explorer")
        btn_view.clicked.connect(self.on_open_selected_explorer)
        copy_row.addWidget(btn_copy)
        copy_row.addWidget(btn_view)
        copy_row.addStretch()
        lay.addLayout(copy_row)
        return w

    def _send_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.send_address = QLineEdit()
        self.send_address.setPlaceholderText("H... destination address")
        self.send_amount = QLineEdit()
        self.send_amount.setPlaceholderText("0.00000000")
        self.send_fee = QLineEdit(core.DEFAULT_FEE_HHV)
        self.send_comment = QLineEdit()
        self.send_subtract = QCheckBox("Subtract fee from amount")
        self.send_preview = QLabel("Recipient gets — · estimated debit —")
        btn = QPushButton("Review && Send")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self.on_send)
        form.addRow("Pay to", self.send_address)
        form.addRow("Amount (HHV)", self.send_amount)
        form.addRow("Fee rate (HHV/kB)", self.send_fee)
        form.addRow("Comment", self.send_comment)
        form.addRow("", self.send_subtract)
        form.addRow("", self.send_preview)
        form.addRow("", btn)
        hint = QLabel(
            "Sending requires a local HHV node wallet (hashhavend). "
            "The GUI validates the address, shows a confirmation dialog, then broadcasts through RPC."
        )
        hint.setWordWrap(True)
        hint.setObjectName("SubtitleLabel")
        form.addRow(hint)
        self.send_amount.textChanged.connect(self._update_send_preview)
        self.send_fee.textChanged.connect(self._update_send_preview)
        self.send_subtract.stateChanged.connect(self._update_send_preview)
        return w

    def _receive_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.recv_address = QLineEdit()
        self.recv_address.setReadOnly(True)
        self.qr_lbl = QLabel("Connect to a node or create an address to show a QR code.")
        self.qr_lbl.setAlignment(Qt.AlignCenter)
        btn_new = QPushButton("New Receive Address")
        btn_new.setObjectName("PrimaryBtn")
        btn_new.clicked.connect(self.on_new_address)
        btn_copy = QPushButton("Copy Address")
        btn_copy.clicked.connect(self.on_copy_receive)
        lay.addWidget(QLabel("Receive HHV at this address"))
        lay.addWidget(self.recv_address)
        lay.addWidget(self.qr_lbl, 1)
        row = QHBoxLayout()
        row.addWidget(btn_new)
        row.addWidget(btn_copy)
        row.addStretch()
        lay.addLayout(row)
        return w

    def _history_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.tx_table = QTableWidget(0, 5)
        self.tx_table.setHorizontalHeaderLabels(["Time", "Type", "Amount (HHV)", "Fee", "Txid"])
        self.tx_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tx_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.tx_table.verticalHeader().setVisible(False)
        header = self.tx_table.horizontalHeader()
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        lay.addWidget(self.tx_table)
        btn = QPushButton("Copy Selected Txid")
        btn.clicked.connect(self.on_copy_txid)
        lay.addWidget(btn)
        return w

    def _wallet_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()
        self.set_network = QComboBox()
        self.set_network.addItems(["main", "test", "regtest"])
        self.set_network.setCurrentText(self.session.settings.get("network", "main"))
        self.set_host = QLineEdit(self.session.settings.get("rpc_host", "127.0.0.1"))
        self.set_port = QLineEdit(str(self.session.settings.get("rpc_port", 18766)))
        self.set_user = QLineEdit(self.session.settings.get("rpc_user", ""))
        self.set_pass = QLineEdit(self.session.settings.get("rpc_password", ""))
        self.set_pass.setEchoMode(QLineEdit.Password)
        self.set_cookie = QLineEdit(self.session.settings.get("rpc_cookie", ""))
        form.addRow("Network", self.set_network)
        form.addRow("RPC host", self.set_host)
        form.addRow("RPC port", self.set_port)
        form.addRow("RPC user", self.set_user)
        form.addRow("RPC password", self.set_pass)
        form.addRow("Cookie file", self.set_cookie)
        lay.addLayout(form)

        row = QHBoxLayout()
        btn_save = QPushButton("Save && Connect")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self.on_save_settings)
        btn_unlock = QPushButton("Unlock Wallet")
        btn_unlock.clicked.connect(self.on_unlock)
        btn_lock = QPushButton("Lock Wallet")
        btn_lock.clicked.connect(self.on_lock)
        btn_enc = QPushButton("Encrypt Node Wallet")
        btn_enc.clicked.connect(self.on_encrypt_node)
        for b in (btn_save, btn_unlock, btn_lock, btn_enc):
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        row2 = QHBoxLayout()
        btn_bak = QPushButton("Encrypted Backup...")
        btn_bak.clicked.connect(self.on_backup_wallet)
        btn_res = QPushButton("Restore Backup...")
        btn_res.clicked.connect(self.on_restore_wallet)
        btn_node = QPushButton("Backup Node wallet.dat...")
        btn_node.clicked.connect(self.on_backup_node_wallet)
        for b in (btn_bak, btn_res, btn_node):
            row2.addWidget(b)
        row2.addStretch()
        lay.addLayout(row2)

        self.wallet_help = QTextEdit()
        self.wallet_help.setReadOnly(True)
        self.wallet_help.setPlainText(
            "Encrypted GUI backups use scrypt + AES-256-GCM and a password you choose.\n"
            "Node wallets can be encrypted with encryptwallet; encrypting stops hashhavend, "
            "so restart the node afterwards and unlock before sending.\n"
            "Private keys are never displayed. Import WIF only into this wallet, never share it."
        )
        lay.addWidget(self.wallet_help, 1)
        return w

    def _set_status(self, text: str) -> None:
        self.status_lbl.setText(text)

    def _show_error(self, text: str) -> None:
        QMessageBox.critical(self, "HashHaven Wallet", text)

    def _password(self, title: str, prompt: str) -> Optional[str]:
        text, ok = QInputDialog.getText(self, title, prompt, QLineEdit.Password)
        if not ok:
            return None
        return text

    def _connect_and_refresh(self) -> None:
        def worker():
            self.session.connect()
            addresses: List[Dict[str, Any]] = []
            history: List[Dict[str, Any]] = []
            balance = "—"
            try:
                if self.session.connected:
                    addresses = self.session.node_addresses()
                    history = self.session.transactions(50)
                    balance = core.format_amount(self.session.node_balance_sats())
                    self.session.refresh_wallet_info()
                else:
                    for entry in self.session.local_entries:
                        info = {"balance_sats": 0}
                        try:
                            raw = self.session.explorer_balance(entry["address"])
                            bal = raw.get("balance_hhv", raw.get("balance", 0))
                            info["balance_sats"] = core.parse_amount(bal, allow_zero=True)
                        except Exception:
                            pass
                        addresses.append(
                            {
                                "label": entry.get("label", ""),
                                "address": entry["address"],
                                "balance_sats": info["balance_sats"],
                            }
                        )
                    if addresses:
                        total = sum(a["balance_sats"] for a in addresses)
                        balance = core.format_amount(total)
            except Exception as exc:
                self.bridge.error.emit(str(exc))
            self.addresses = addresses
            self.history = history
            self._pending_balance = balance
            self.bridge.refreshed.emit()

        threading.Thread(target=worker, daemon=True).start()

    def _apply_refresh(self) -> None:
        if self.session.connected:
            height = self.session.chain_info.get("blocks", "?")
            chain = self.session.chain_info.get("chain", self.session.network)
            self.net_badge.setText(f"{chain} · block {height} · RPC connected")
        else:
            self.net_badge.setText("RPC offline · watch-only / explorer mode")
        self.balance_lbl.setText(f"Balance: {getattr(self, '_pending_balance', '—')} HHV")
        self.lock_lbl.setText(f"Wallet: {self.session.encryption_status() if self.session.connected else 'node not connected'}")
        self.table.setRowCount(len(self.addresses))
        mono = QFont("Consolas", 10)
        for row, item in enumerate(self.addresses):
            self.table.setItem(row, 0, QTableWidgetItem(item.get("label", "")))
            addr = QTableWidgetItem(item.get("address", ""))
            addr.setFont(mono)
            self.table.setItem(row, 1, addr)
            bal = QTableWidgetItem(core.format_amount(int(item.get("balance_sats") or 0)))
            bal.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 2, bal)
        if self.addresses and not self.recv_address.text():
            self._show_receive(self.addresses[0]["address"])
        self.tx_table.setRowCount(len(self.history))
        for row, tx in enumerate(reversed(self.history)):
            ts = tx.get("time") or tx.get("timereceived") or 0
            self.tx_table.setItem(row, 0, QTableWidgetItem(str(ts)))
            self.tx_table.setItem(row, 1, QTableWidgetItem(str(tx.get("category", ""))))
            try:
                amt = core.format_amount(core.parse_amount(tx.get("amount", 0), allow_zero=True))
            except Exception:
                amt = str(tx.get("amount", ""))
            self.tx_table.setItem(row, 2, QTableWidgetItem(amt))
            fee = tx.get("fee", "")
            self.tx_table.setItem(row, 3, QTableWidgetItem("" if fee == "" else str(fee)))
            self.tx_table.setItem(row, 4, QTableWidgetItem(str(tx.get("txid", ""))))
        self.status_lbl.setText("Updated." if self.session.connected else (self.session.last_error or "Node offline."))

    def _selected_address(self) -> Optional[str]:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.addresses):
            QMessageBox.information(self, "HashHaven Wallet", "Please select an address first.")
            return None
        return self.addresses[row]["address"]

    def _on_select_address(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self.addresses):
            self._show_receive(self.addresses[row]["address"])

    def _show_receive(self, address: str) -> None:
        self.recv_address.setText(address)
        try:
            self.qr_lbl.setPixmap(qr_pixmap(address))
        except Exception:
            self.qr_lbl.setText(address)

    def _update_send_preview(self) -> None:
        try:
            prepared = self.session.prepare_send(
                self.send_address.text() or "Hxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
                self.send_amount.text() or "0",
                self.send_fee.text() or "0",
                subtract_fee=self.send_subtract.isChecked(),
            )
            self.send_preview.setText(
                f"Recipient gets {core.format_amount(prepared['recipient_sats'])} HHV · "
                f"estimated debit {core.format_amount(prepared['debit_sats'])} HHV "
                f"(amount + fee rate; actual fee depends on tx size)"
            )
        except Exception:
            self.send_preview.setText("Recipient gets — · wallet debit —")

    def on_new_address(self) -> None:
        label, ok = QInputDialog.getText(self, "New HHV Address", "Optional label:", text="mining")
        if not ok:
            return
        try:
            if not self.session.connected and not self.session.local_password:
                pw = self._password("Local wallet password", "Set a password to store offline addresses:")
                if not pw:
                    return
                confirm = self._password("Confirm password", "Confirm local wallet password:")
                if pw != confirm:
                    QMessageBox.warning(self, "Password", "Passwords do not match.")
                    return
                self.session.local_password = pw
            addr = self.session.new_address(label.strip())
            if not self.session.connected and self.session.local_password:
                self.session.save_local_encrypted(self.session.local_password)
        except Exception as ex:
            QMessageBox.critical(self, "Error", str(ex))
            return
        QApplication.clipboard().setText(addr)
        self._show_receive(addr)
        self._connect_and_refresh()
        QMessageBox.information(self, "Address Created", f"New HHV address:\n{addr}\n\nCopied to clipboard.")

    def on_import_wif(self) -> None:
        wif = self._password("Import WIF", "Enter the private key (WIF). It will not be displayed:")
        if not wif:
            return
        label, ok = QInputDialog.getText(self, "Label", "Label for imported key:", text="imported")
        if not ok:
            label = "imported"
        try:
            addr = self.session.import_wif(wif, label.strip() or "imported", rescan=self.session.connected)
            if not self.session.connected:
                pw = self.session.local_password or self._password("Local wallet password", "Password to store imported key:")
                if not pw:
                    return
                self.session.save_local_encrypted(pw)
        except Exception as ex:
            QMessageBox.critical(self, "Invalid WIF", str(ex))
            return
        QMessageBox.information(self, "Imported", f"Imported address:\n{addr}")
        self._connect_and_refresh()

    def on_copy_address(self) -> None:
        addr = self._selected_address()
        if not addr:
            return
        QApplication.clipboard().setText(addr)
        self.status_lbl.setText(f"Copied: {addr}")

    def on_copy_receive(self) -> None:
        addr = self.recv_address.text().strip()
        if addr:
            QApplication.clipboard().setText(addr)
            self.status_lbl.setText(f"Copied: {addr}")

    def on_open_selected_explorer(self) -> None:
        addr = self._selected_address()
        if addr:
            webbrowser.open(f"https://hashhaven.eu/explorer/hhv/address/{addr}")

    def on_copy_txid(self) -> None:
        row = self.tx_table.currentRow()
        if row < 0:
            return
        item = self.tx_table.item(row, 4)
        if item:
            QApplication.clipboard().setText(item.text())
            self.status_lbl.setText(f"Copied txid: {item.text()}")

    def on_send(self) -> None:
        try:
            prepared = self.session.prepare_send(
                self.send_address.text(),
                self.send_amount.text(),
                self.send_fee.text(),
                subtract_fee=self.send_subtract.isChecked(),
            )
        except Exception as ex:
            QMessageBox.warning(self, "Cannot send", str(ex))
            return
        msg = (
            f"Send {core.format_amount(prepared['amount_sats'])} HHV\n"
            f"To: {prepared['address']}\n"
            f"Fee rate: {core.format_amount(prepared['fee_sats'])} HHV/kB\n"
            f"Recipient receives: {core.format_amount(prepared['recipient_sats'])} HHV\n"
            f"Estimated debit: {core.format_amount(prepared['debit_sats'])} HHV\n\n"
            "Broadcast this transaction?"
        )
        if QMessageBox.question(self, "Confirm send", msg) != QMessageBox.Yes:
            return
        try:
            txid = self.session.send(prepared, self.send_comment.text().strip())
        except Exception as ex:
            QMessageBox.critical(self, "Send failed", str(ex))
            return
        QApplication.clipboard().setText(txid)
        QMessageBox.information(self, "Transaction sent", f"Txid (copied to clipboard):\n{txid}")
        self.status_lbl.setText(f"Sent {txid}")
        self._connect_and_refresh()

    def on_save_settings(self) -> None:
        network = self.set_network.currentText()
        try:
            port = int(self.set_port.text().strip())
        except ValueError:
            QMessageBox.warning(self, "Settings", "RPC port must be a number.")
            return
        self.session.settings.update(
            {
                "network": network,
                "rpc_host": self.set_host.text().strip() or "127.0.0.1",
                "rpc_port": port,
                "rpc_user": self.set_user.text().strip(),
                "rpc_password": self.set_pass.text(),
                "rpc_cookie": self.set_cookie.text().strip(),
            }
        )
        save_settings(self.session.settings)
        self.session = WalletSession(self.session.settings)
        self._connect_and_refresh()

    def on_unlock(self) -> None:
        pw = self._password("Unlock wallet", "Wallet passphrase:")
        if not pw:
            return
        try:
            self.session.unlock(pw)
        except Exception as ex:
            QMessageBox.critical(self, "Unlock failed", str(ex))
            return
        self._connect_and_refresh()

    def on_lock(self) -> None:
        try:
            self.session.lock()
        except Exception as ex:
            QMessageBox.critical(self, "Lock failed", str(ex))
            return
        self._connect_and_refresh()

    def on_encrypt_node(self) -> None:
        pw = self._password("Encrypt node wallet", "New wallet passphrase:")
        if not pw:
            return
        confirm = self._password("Confirm passphrase", "Confirm wallet passphrase:")
        if pw != confirm:
            QMessageBox.warning(self, "Encrypt", "Passphrases do not match.")
            return
        warn = QMessageBox.warning(
            self,
            "Encrypt node wallet",
            "Encrypting the node wallet stops hashhavend. Restart the node afterwards, then unlock before sending.\n\nContinue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if warn != QMessageBox.Yes:
            return
        try:
            self.session.encrypt_node_wallet(pw)
        except Exception as ex:
            # encryptwallet typically stops the daemon after success
            QMessageBox.information(self, "Encrypt wallet", str(ex) or "Wallet encryption requested. Restart hashhavend.")
            return
        QMessageBox.information(self, "Encrypt wallet", "Wallet encrypted. Restart hashhavend, then unlock it in this GUI.")

    def on_backup_wallet(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            self, "Encrypted HashHaven Backup", "hhv-wallet-backup.hhv", "HHV Backup (*.hhv);;JSON (*.json)"
        )
        if not dest:
            return
        pw = self._password("Backup password", "Choose a backup password (min 8 characters):")
        if not pw:
            return
        confirm = self._password("Confirm password", "Confirm backup password:")
        try:
            from wallet_backup import validate_password

            validate_password(pw, confirm)
            if self.session.connected and not self.session.local_entries:
                QMessageBox.information(
                    self,
                    "Backup",
                    "No GUI-held keys to encrypt. Use “Backup Node wallet.dat” for the node wallet, "
                    "and encrypt the node wallet with a passphrase.",
                )
            self.session.export_encrypted_backup(dest, pw)
        except (BackupError, Exception) as ex:
            QMessageBox.critical(self, "Backup failed", str(ex))
            return
        QMessageBox.information(self, "Backup saved", f"Encrypted backup written to:\n{dest}")

    def on_restore_wallet(self) -> None:
        src, _ = QFileDialog.getOpenFileName(self, "Restore HashHaven Backup", "", "HHV Backup (*.hhv *.json)")
        if not src:
            return
        pw = self._password("Restore backup", "Backup password:")
        if not pw:
            return
        try:
            count = self.session.restore_encrypted_backup(src, pw, import_to_node=self.session.connected)
        except Exception as ex:
            QMessageBox.critical(self, "Restore failed", str(ex))
            return
        QMessageBox.information(self, "Restored", f"Restored {count} address entries.")
        self._connect_and_refresh()

    def on_backup_node_wallet(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "Backup node wallet.dat", "hhv-wallet.dat", "Wallet (*.dat)")
        if not dest:
            return
        try:
            self.session.backup_node_wallet(dest)
        except Exception as ex:
            QMessageBox.critical(self, "Node backup failed", str(ex))
            return
        QMessageBox.information(self, "Node backup saved", f"wallet.dat copied to:\n{dest}")


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    win = HashHavenQtWallet()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
