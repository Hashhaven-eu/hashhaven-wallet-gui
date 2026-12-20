"""
HashHaven Coin (HHV) Desktop Wallet GUI
Sleek dark-mode desktop wallet built with Python + Tkinter.
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import webbrowser

import wallet_core as core

BG = "#0b0f17"
PANEL = "#121826"
BORDER = "#1f2937"
TEXT = "#f3f4f6"
MUTED = "#9ca3af"
ACCENT = "#b7ff5a"
CYAN = "#38bdf8"
DANGER = "#f87171"

DEFAULT_WALLET_FILE = os.path.join(os.path.expanduser("~"), ".hashhaven-wallet.json")


class HashHavenWalletApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("HashHaven Coin (HHV) — Desktop Wallet v1.0.0")
        self.geometry("820x580")
        self.minsize(740, 520)
        self.configure(bg=BG)

        self.wallet_path = DEFAULT_WALLET_FILE
        self.entries = core.load_wallet(self.wallet_path)

        self._build_ui()
        self._refresh_list()
        self._refresh_network_async()

    def _build_ui(self) -> None:
        # Header
        hdr = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        hdr.pack(fill="x", padx=16, pady=(14, 8))

        left = tk.Frame(hdr, bg=PANEL)
        left.pack(side="left", padx=14, pady=12)
        tk.Label(
            left, text="HASHHAVEN WALLET", bg=PANEL, fg=TEXT,
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")
        tk.Label(
            left, text="Non-Custodial HHV Desktop Wallet · 100% KawPoW Fair Launch",
            bg=PANEL, fg=MUTED, font=("Segoe UI", 9)
        ).pack(anchor="w")

        self.net_lbl = tk.Label(
            hdr, text="Network: connecting...", bg=PANEL, fg=CYAN,
            font=("Consolas", 9, "bold")
        )
        self.net_lbl.pack(side="right", padx=14)

        # Toolbar
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=16, pady=6)

        self._btn(bar, "+ New HHV Address", self.on_new_address, primary=True).pack(side="left", padx=(0, 6))
        self._btn(bar, "Import WIF", self.on_import_wif).pack(side="left", padx=6)
        self._btn(bar, "Refresh Balances", self.on_refresh_balances).pack(side="left", padx=6)
        self._btn(bar, "Backup Wallet...", self.on_backup_wallet).pack(side="left", padx=6)
        self._btn(bar, "Open Explorer", lambda: webbrowser.open("https://hashhaven.eu/explorer/hhv")).pack(side="right")

        # Main list panel
        pnl = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        pnl.pack(fill="both", expand=True, padx=16, pady=8)

        cols = ("label", "address", "balance", "txs")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "HHV.Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            rowheight=30,
            borderwidth=0,
            font=("Consolas", 10),
        )
        style.configure(
            "HHV.Treeview.Heading",
            background="#161f33",
            foreground=CYAN,
            font=("Segoe UI", 9, "bold"),
            borderwidth=0,
        )
        style.map("HHV.Treeview", background=[("selected", "#1e293b")])

        self.tree = ttk.Treeview(pnl, columns=cols, show="headings", style="HHV.Treeview")
        self.tree.heading("label", text="Label")
        self.tree.heading("address", text="HHV Address")
        self.tree.heading("balance", text="Balance (HHV)")
        self.tree.heading("txs", text="TXs")
        self.tree.column("label", width=120, anchor="w")
        self.tree.column("address", width=360, anchor="w")
        self.tree.column("balance", width=150, anchor="e")
        self.tree.column("txs", width=70, anchor="center")
        self.tree.pack(fill="both", expand=True, padx=8, pady=8)

        # Bottom action bar
        bot = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        bot.pack(fill="x", padx=16, pady=(4, 14))

        self._btn(bot, "Copy Selected Address", self.on_copy_address).pack(side="left", padx=10, pady=10)
        self._btn(bot, "Show WIF (Private Key)", self.on_show_wif, danger=True).pack(side="left", padx=4, pady=10)
        self._btn(bot, "View on Explorer", self.on_open_selected_explorer).pack(side="left", padx=4, pady=10)

        self.status_lbl = tk.Label(
            bot, text=f"Wallet: {self.wallet_path}", bg=PANEL, fg=MUTED, font=("Consolas", 8)
        )
        self.status_lbl.pack(side="right", padx=12)

    def _btn(self, parent, text, cmd, primary=False, danger=False):
        if primary:
            bg, fg = ACCENT, "#0b0f17"
        elif danger:
            bg, fg = "#2a161a", DANGER
        else:
            bg, fg = "#1e293b", TEXT
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=CYAN, activeforeground="#0b0f17",
            relief="flat", bd=0, padx=12, pady=7,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        )

    def _refresh_list(self) -> None:
        for row in self.tree.get_children():
            self.tree.delete(row)
        for idx, e in enumerate(self.entries):
            self.tree.insert(
                "", "end", iid=str(idx),
                values=(
                    e.get("label", "main"),
                    e["address"],
                    e.get("_balance", "—"),
                    e.get("_txs", "—"),
                )
            )

    def _selected_entry(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("HashHaven Wallet", "Please select an address first.")
            return None
        return self.entries[int(sel[0])]

    def on_new_address(self) -> None:
        label = simpledialog.askstring("New HHV Address", "Optional label (e.g. mining):", initialvalue="mining")
        if label is None:
            return
        try:
            kp = core.generate_keypair()
        except Exception as ex:
            messagebox.showerror("Error", str(ex))
            return
        kp["label"] = label.strip() or "main"
        self.entries.append(kp)
        core.save_wallet(self.wallet_path, self.entries)
        self._refresh_list()
        self.clipboard_clear()
        self.clipboard_append(kp["address"])
        messagebox.showinfo(
            "Address Created & Copied",
            f"New HHV Address:\n{kp['address']}\n\nCopied to clipboard!\n\nPlease click 'Backup Wallet...' to save a safe copy."
        )

    def on_import_wif(self) -> None:
        wif = simpledialog.askstring("Import WIF", "Enter your HHV Private Key (WIF):", show="*")
        if not wif:
            return
        try:
            addr = core.wif_to_address(wif)
        except Exception as ex:
            messagebox.showerror("Invalid WIF", str(ex))
            return
        label = simpledialog.askstring("Label", "Label for imported address:", initialvalue="imported") or "imported"
        self.entries.append({"label": label.strip(), "address": addr, "wif": wif.strip()})
        core.save_wallet(self.wallet_path, self.entries)
        self._refresh_list()
        messagebox.showinfo("Imported", f"Imported HHV Address:\n{addr}")

    def on_copy_address(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        self.clipboard_clear()
        self.clipboard_append(e["address"])
        self.status_lbl.config(text=f"Copied: {e['address']}")

    def on_show_wif(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        if not messagebox.askyesno(
            "Security Warning",
            "NEVER share your private key (WIF) with anyone!\n\nReveal WIF for this address?"
        ):
            return
        messagebox.showwarning(f"Private Key (WIF) — {e['address']}", e.get("wif", "(not stored)"))

    def on_open_selected_explorer(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        webbrowser.open(f"https://hashhaven.eu/explorer/hhv/address/{e['address']}")

    def on_backup_wallet(self) -> None:
        dest = filedialog.asksaveasfilename(
            title="Backup HashHaven Wallet",
            defaultextension=".json",
            initialfile="hhv-wallet-backup.json",
            filetypes=[("JSON Wallet Backup", "*.json")],
        )
        if not dest:
            return
        core.save_wallet(dest, self.entries)
        messagebox.showinfo("Backup Saved", f"Wallet backed up to:\n{dest}\n\nStore this file securely offline!")

    def on_refresh_balances(self) -> None:
        self.status_lbl.config(text="Refreshing balances from hashhaven.eu...")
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
            self.after(0, lambda: (self._refresh_list(), self.status_lbl.config(text="Balances updated.")))

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_network_async(self) -> None:
        def worker():
            try:
                s = core.fetch_network_summary()
                h = s.get("height", "?")
                diff = s.get("difficulty", "?")
                self.after(0, lambda: self.net_lbl.config(text=f"Mainnet · Block #{h} · Diff {diff}"))
            except Exception:
                self.after(0, lambda: self.net_lbl.config(text="Network: offline"))

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    app = HashHavenWalletApp()
    app.mainloop()
