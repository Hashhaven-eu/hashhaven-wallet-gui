"""
HashHaven Coin (HHV) Desktop Wallet GUI
Tkinter fallback. Spending uses a local hashhavend RPC wallet.
Private keys are never displayed.
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import webbrowser

import wallet_core as core
from wallet_backup import BackupError, validate_password
from wallet_session import WalletSession, load_settings

BG = "#0b0f17"
PANEL = "#121826"
BORDER = "#1f2937"
TEXT = "#f3f4f6"
MUTED = "#9ca3af"
ACCENT = "#b7ff5a"
CYAN = "#38bdf8"
DANGER = "#f87171"


class HashHavenWalletApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("HashHaven Coin (HHV) — Desktop Wallet v1.2.0")
        self.geometry("900x620")
        self.minsize(780, 540)
        self.configure(bg=BG)

        self.session = WalletSession(load_settings())
        self.addresses = []

        self._build_ui()
        self._refresh_async()

    def _build_ui(self) -> None:
        hdr = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        hdr.pack(fill="x", padx=16, pady=(14, 8))

        left = tk.Frame(hdr, bg=PANEL)
        left.pack(side="left", padx=14, pady=12)
        tk.Label(left, text="HASHHAVEN WALLET", bg=PANEL, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(
            left, text="Send through a local HHV node · encrypted backups · QR receive",
            bg=PANEL, fg=MUTED, font=("Segoe UI", 9)
        ).pack(anchor="w")

        self.net_lbl = tk.Label(hdr, text="Network: connecting...", bg=PANEL, fg=CYAN, font=("Consolas", 9, "bold"))
        self.net_lbl.pack(side="right", padx=14)

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=16, pady=6)
        self._btn(bar, "+ New HHV Address", self.on_new_address, primary=True).pack(side="left", padx=(0, 6))
        self._btn(bar, "Import WIF", self.on_import_wif).pack(side="left", padx=6)
        self._btn(bar, "Refresh", self._refresh_async).pack(side="left", padx=6)
        self._btn(bar, "Send...", self.on_send).pack(side="left", padx=6)
        self._btn(bar, "Encrypted Backup...", self.on_backup_wallet).pack(side="left", padx=6)
        self._btn(bar, "Restore...", self.on_restore_wallet).pack(side="left", padx=6)
        self._btn(bar, "Open Explorer", lambda: webbrowser.open("https://hashhaven.eu/explorer/hhv")).pack(side="right")

        pnl = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        pnl.pack(fill="both", expand=True, padx=16, pady=8)

        cols = ("label", "address", "balance")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("HHV.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=30, borderwidth=0, font=("Consolas", 10))
        style.configure("HHV.Treeview.Heading", background="#161f33", foreground=CYAN, font=("Segoe UI", 9, "bold"), borderwidth=0)
        style.map("HHV.Treeview", background=[("selected", "#1e293b")])

        self.tree = ttk.Treeview(pnl, columns=cols, show="headings", style="HHV.Treeview")
        self.tree.heading("label", text="Label")
        self.tree.heading("address", text="HHV Address")
        self.tree.heading("balance", text="Balance (HHV)")
        self.tree.column("label", width=120, anchor="w")
        self.tree.column("address", width=420, anchor="w")
        self.tree.column("balance", width=150, anchor="e")
        self.tree.pack(fill="both", expand=True, padx=8, pady=8)

        bot = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        bot.pack(fill="x", padx=16, pady=(4, 14))
        self._btn(bot, "Copy Selected Address", self.on_copy_address).pack(side="left", padx=10, pady=10)
        self._btn(bot, "View on Explorer", self.on_open_selected_explorer).pack(side="left", padx=4, pady=10)
        self.status_lbl = tk.Label(bot, text="Ready", bg=PANEL, fg=MUTED, font=("Consolas", 8))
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
        for idx, e in enumerate(self.addresses):
            self.tree.insert(
                "", "end", iid=str(idx),
                values=(e.get("label", ""), e.get("address", ""), core.format_amount(int(e.get("balance_sats") or 0)))
            )

    def _selected_entry(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("HashHaven Wallet", "Please select an address first.")
            return None
        return self.addresses[int(sel[0])]

    def _refresh_async(self) -> None:
        def worker():
            self.session.connect()
            rows = []
            try:
                if self.session.connected:
                    rows = self.session.node_addresses()
                    bal = core.format_amount(self.session.node_balance_sats())
                    text = f"RPC connected · balance {bal} HHV"
                else:
                    text = self.session.last_error or "Node offline"
                    for entry in self.session.local_entries:
                        rows.append({"label": entry.get("label", ""), "address": entry["address"], "balance_sats": 0})
            except Exception as exc:
                text = str(exc)
            self.addresses = rows
            self.after(0, lambda: (self._refresh_list(), self.net_lbl.config(text=text), self.status_lbl.config(text=text)))

        threading.Thread(target=worker, daemon=True).start()

    def on_new_address(self) -> None:
        label = simpledialog.askstring("New HHV Address", "Optional label:", initialvalue="mining")
        if label is None:
            return
        try:
            addr = self.session.new_address(label.strip() or "main")
        except Exception as ex:
            messagebox.showerror("Error", str(ex))
            return
        self.clipboard_clear()
        self.clipboard_append(addr)
        self._refresh_async()
        messagebox.showinfo("Address Created", f"New HHV Address:\n{addr}\n\nCopied to clipboard.")

    def on_import_wif(self) -> None:
        wif = simpledialog.askstring("Import WIF", "Enter WIF (hidden):", show="*")
        if not wif:
            return
        try:
            addr = self.session.import_wif(wif, "imported", rescan=self.session.connected)
        except Exception as ex:
            messagebox.showerror("Invalid WIF", str(ex))
            return
        self._refresh_async()
        messagebox.showinfo("Imported", f"Imported HHV Address:\n{addr}")

    def on_copy_address(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        self.clipboard_clear()
        self.clipboard_append(e["address"])
        self.status_lbl.config(text=f"Copied: {e['address']}")

    def on_open_selected_explorer(self) -> None:
        e = self._selected_entry()
        if not e:
            return
        webbrowser.open(f"https://hashhaven.eu/explorer/hhv/address/{e['address']}")

    def on_send(self) -> None:
        address = simpledialog.askstring("Send HHV", "Destination address:")
        if not address:
            return
        amount = simpledialog.askstring("Send HHV", "Amount (HHV):")
        if not amount:
            return
        fee = simpledialog.askstring("Send HHV", "Fee rate (HHV/kB):", initialvalue=core.DEFAULT_FEE_HHV)
        if fee is None:
            return
        try:
            prepared = self.session.prepare_send(address, amount, fee or "0")
        except Exception as ex:
            messagebox.showerror("Cannot send", str(ex))
            return
        ok = messagebox.askyesno(
            "Confirm send",
            f"Send {core.format_amount(prepared['amount_sats'])} HHV\n"
            f"To: {prepared['address']}\n"
            f"Fee rate: {core.format_amount(prepared['fee_sats'])} HHV/kB\n"
            f"Estimated debit: {core.format_amount(prepared['debit_sats'])} HHV\n\nBroadcast?",
        )
        if not ok:
            return
        try:
            txid = self.session.send(prepared)
        except Exception as ex:
            messagebox.showerror("Send failed", str(ex))
            return
        messagebox.showinfo("Sent", f"Txid:\n{txid}")
        self._refresh_async()

    def on_backup_wallet(self) -> None:
        dest = filedialog.asksaveasfilename(
            title="Encrypted HashHaven Backup",
            defaultextension=".hhv",
            initialfile="hhv-wallet-backup.hhv",
            filetypes=[("HHV Backup", "*.hhv")],
        )
        if not dest:
            return
        pw = simpledialog.askstring("Backup password", "Password (min 8 characters):", show="*")
        if not pw:
            return
        confirm = simpledialog.askstring("Confirm password", "Confirm password:", show="*")
        try:
            validate_password(pw, confirm)
            self.session.export_encrypted_backup(dest, pw)
        except (BackupError, Exception) as ex:
            messagebox.showerror("Backup failed", str(ex))
            return
        messagebox.showinfo("Backup Saved", f"Encrypted backup written to:\n{dest}")

    def on_restore_wallet(self) -> None:
        src = filedialog.askopenfilename(title="Restore backup", filetypes=[("HHV Backup", "*.hhv *.json")])
        if not src:
            return
        pw = simpledialog.askstring("Restore password", "Backup password:", show="*")
        if not pw:
            return
        try:
            count = self.session.restore_encrypted_backup(src, pw, import_to_node=self.session.connected)
        except Exception as ex:
            messagebox.showerror("Restore failed", str(ex))
            return
        self._refresh_async()
        messagebox.showinfo("Restored", f"Restored {count} entries.")


if __name__ == "__main__":
    app = HashHavenWalletApp()
    app.mainloop()
