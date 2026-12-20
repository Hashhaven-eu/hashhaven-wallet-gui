"""
HashHaven Coin (HHV) Desktop Wallet — Qt 6 (PySide6)
Modern dark-glass Qt wallet built on wallet_core.py.
"""
from __future__ import annotations

import os
import sys
import threading
import webbrowser

from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import wallet_core as core

DEFAULT_WALLET_FILE = os.path.join(os.path.expanduser("~"), ".hashhaven-wallet.json")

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
    letter-spacing: 0.5px;
}
QLabel#SubtitleLabel {
    font-size: 12px;
    color: #9ca3af;
}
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
QPushButton:hover {
    background-color: #273549;
    border-color: #38bdf8;
}
QPushButton#PrimaryBtn {
    background-color: #b7ff5a;
    color: #0b0f17;
    border: 1px solid #b7ff5a;
}
QPushButton#PrimaryBtn:hover {
    background-color: #c9ff82;
}
QPushButton#DangerBtn {
    background-color: #2a161a;
    color: #f87171;
    border: 1px solid #7f1d1d;
}
QPushButton#DangerBtn:hover {
    background-color: #3b1c22;
}
QTableWidget {
    background-color: #0f1623;
    border: 1px solid #1f2937;
    border-radius: 8px;
    gridline-color: #1f2937;
    selection-background-color: #1e293b;
    selection-color: #b7ff5a;
}
QHeaderView::section {
    background-color: #161f33;
    color: #38bdf8;
    padding: 8px;
    border: none;
    border-bottom: 1px solid #1f2937;
    font-weight: 700;
}
"""


class Bridge(QObject):
    network_updated = Signal(str)
    balances_updated = Signal(str)


class HashHavenQtWallet(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("HashHaven Coin (HHV) — Qt Wallet v1.1.0")
        self.resize(880, 600)
        self.setMinimumSize(760, 520)

        self.wallet_path = DEFAULT_WALLET_FILE
        self.entries = core.load_wallet(self.wallet_path)
        self.bridge = Bridge()
        self.bridge.network_updated.connect(self._on_net_text)
        self.bridge.balances_updated.connect(self._on_balances_done)

        self._build_ui()
        self._refresh_table()
        self._refresh_network_async()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main = QVBoxLayout(root)
        main.setContentsMargins(16, 14, 16, 14)
        main.setSpacing(10)

        # Header
        hdr = QWidget()
        hdr.setObjectName("HeaderCard")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 12, 16, 12)
        title_box = QVBoxLayout()
        t = QLabel("HASHHAVEN WALLET (Qt)")
        t.setObjectName("TitleLabel")
        s = QLabel("Non-Custodial HHV Desktop Wallet · 100% KawPoW Fair Launch · 0% Premine")
        s.setObjectName("SubtitleLabel")
        title_box.addWidget(t)
        title_box.addWidget(s)
        hl.addLayout(title_box)
        hl.addStretch()
        self.net_badge = QLabel("Network: connecting...")
        self.net_badge.setObjectName("NetBadge")
        hl.addWidget(self.net_badge)
        main.addWidget(hdr)

        # Action toolbar
        bar = QHBoxLayout()
        btn_new = QPushButton("+ New HHV Address")
        btn_new.setObjectName("PrimaryBtn")
        btn_new.clicked.connect(self.on_new_address)

        btn_imp = QPushButton("Import WIF")
        btn_imp.clicked.connect(self.on_import_wif)

        btn_ref = QPushButton("Refresh Balances")
        btn_ref.clicked.connect(self.on_refresh_balances)

        btn_bak = QPushButton("Backup Wallet...")
        btn_bak.clicked.connect(self.on_backup_wallet)

        btn_exp = QPushButton("Open Explorer")
        btn_exp.clicked.connect(lambda: webbrowser.open("https://hashhaven.eu/explorer/hhv"))

        for b in (btn_new, btn_imp, btn_ref, btn_bak):
            bar.addWidget(b)
        bar.addStretch()
        bar.addWidget(btn_exp)
        main.addLayout(bar)

        # Table panel
        pnl = QWidget()
        pnl.setObjectName("PanelCard")
        pl = QVBoxLayout(pnl)
        pl.setContentsMargins(10, 10, 10, 10)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Label", "HHV Address", "Balance (HHV)", "TXs"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        pl.addWidget(self.table)
        main.addWidget(pnl, 1)

        # Bottom bar
        bot = QWidget()
        bot.setObjectName("BottomBar")
        bl = QHBoxLayout(bot)
        bl.setContentsMargins(12, 10, 12, 10)

        btn_copy = QPushButton("Copy Selected Address")
        btn_copy.clicked.connect(self.on_copy_address)

        btn_wif = QPushButton("Show WIF (Private Key)")
        btn_wif.setObjectName("DangerBtn")
        btn_wif.clicked.connect(self.on_show_wif)

        btn_view = QPushButton("View on Explorer")
        btn_view.clicked.connect(self.on_open_selected_explorer)

        self.status_lbl = QLabel(f"Wallet: {self.wallet_path}")
        self.status_lbl.setStyleSheet("color: #9ca3af; font-family: Consolas, monospace; font-size: 11px;")

        bl.addWidget(btn_copy)
        bl.addWidget(btn_wif)
        bl.addWidget(btn_view)
        bl.addStretch()
        bl.addWidget(self.status_lbl)
        main.addWidget(bot)

    def _refresh_table(self) -> None:
        self.table.setRowCount(len(self.entries))
        mono = QFont("Consolas", 10)
        for row, e in enumerate(self.entries):
            lbl = QTableWidgetItem(e.get("label", "main"))
            addr = QTableWidgetItem(e["address"])
            addr.setFont(mono)
            bal = QTableWidgetItem(str(e.get("_balance", "—")))
            bal.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            bal.setFont(mono)
            txs = QTableWidgetItem(str(e.get("_txs", "—")))
            txs.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 0, lbl)
            self.table.setItem(row, 1, addr)
            self.table.setItem(row, 2, bal)
            self.table.setItem(row, 3, txs)

    def _selected_entry(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.entries):
            QMessageBox.information(self, "HashHaven Qt Wallet", "Please select an address first.")
            return None
        return self.entries[row]

    def on_new_address(self) -> None:
        label, ok = QInputDialog.getText(self, "New HHV Address", "Optional label (e.g. mining):", text="mining")
        if not ok:
            return
        try:
            kp = core.generate_keypair()
        except Exception as ex:
            QMessageBox.critical(self, "Error", str(ex))
            return
        kp["label"] = label.strip() or "main"
        self.entries.append(kp)
        core.save_wallet(self.wallet_path, self.entries)
        self._refresh_table()
        QApplication.clipboard().setText(kp["address"])
        QMessageBox.information(
            self,
            "Address Created & Copied",
            f"New HHV Address:\n{kp['address']}\n\nCopied to clipboard!\n\nClick 'Backup Wallet...' to store a safe offline copy.",
        )

    def on_import_wif(self) -> None:
        wif, ok = QInputDialog.getText(self, "Import WIF", "Enter your HHV Private Key (WIF):", QLineEdit.Password)
        if not ok or not wif.strip():
            return
        try:
            addr = core.wif_to_address(wif)
        except Exception as ex:
            QMessageBox.critical(self, "Invalid WIF", str(ex))
            return
        label, ok2 = QInputDialog.getText(self, "Label", "Label for imported address:", text="imported")
        self.entries.append({"label": (label.strip() if ok2 and label.strip() else "imported"), "address": addr, "wif": wif.strip()})
        core.save_wallet(self.wallet_path, self.entries)
        self._refresh_table()
        QMessageBox.information(self, "Imported", f"Imported HHV Address:\n{addr}")

    def on_copy_address(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        QApplication.clipboard().setText(e["address"])
        self.status_lbl.setText(f"Copied: {e['address']}")

    def on_show_wif(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        ans = QMessageBox.warning(
            self,
            "Security Warning",
            "NEVER share your private key (WIF) with anyone!\n\nReveal WIF for this address?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans == QMessageBox.Yes:
            QMessageBox.information(self, f"WIF — {e['address']}", e.get("wif", "(not stored)"))

    def on_open_selected_explorer(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        webbrowser.open(f"https://hashhaven.eu/explorer/hhv/address/{e['address']}")

    def on_backup_wallet(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            self, "Backup HashHaven Wallet", "hhv-wallet-backup.json", "JSON Wallet Backup (*.json)"
        )
        if not dest:
            return
        core.save_wallet(dest, self.entries)
        QMessageBox.information(self, "Backup Saved", f"Wallet backed up to:\n{dest}\n\nStore this file securely offline!")

    def on_refresh_balances(self) -> None:
        self.status_lbl.setText("Refreshing balances from hashhaven.eu...")
        self._refresh_network_async()

        def worker():
            for e in self.entries:
                try:
                    info = core.fetch_address_info(e["address"])
                    bal = info.get("balance_hhv", info.get("balance", 0))
                    txc = info.get("tx_count", len(info.get("txs", [])))
                    e["_balance"] = f"{float(bal):,.4f}"
                    e["_txs"] = str(txc)
                except Exception:
                    e["_balance"] = "offline"
                    e["_txs"] = "?"
            self.bridge.balances_updated.emit("Balances updated.")

        threading.Thread(target=worker, daemon=True).start()

    def _on_balances_done(self, msg: str) -> None:
        self._refresh_table()
        self.status_lbl.setText(msg)

    def _refresh_network_async(self) -> None:
        def worker():
            try:
                s = core.fetch_network_summary()
                self.bridge.network_updated.emit(f"Mainnet · Block #{s.get('height', '?')} · Diff {s.get('difficulty', '?')}")
            except Exception:
                self.bridge.network_updated.emit("Network: offline")

        threading.Thread(target=worker, daemon=True).start()

    def _on_net_text(self, txt: str) -> None:
        self.net_badge.setText(txt)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    win = HashHavenQtWallet()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
