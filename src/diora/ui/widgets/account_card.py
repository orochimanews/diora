"""Connection card of the account tab: browser import, cookies.txt, logout.

The card only knows ``AccountService``. It never loads the feed: the account
view owns the ``FeedPanel`` and decides when recommendations are refreshed.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from diora.domain.models import AccountInfo
from diora.services.account_service import AccountService
from diora.ui import icons
from diora.ui.theme import Theme

SIDEBAR_WIDTH = 360
WRAP = 300


class AccountCard(tk.Frame):
    def __init__(self, master: tk.Misc, theme: Theme, service: AccountService) -> None:
        super().__init__(master, bg=theme.c("bg"), width=SIDEBAR_WIDTH)
        self.theme = theme
        self._service = service
        self._browsers = service.browsers()
        self._busy = False
        self._connected = service.info.connected
        self.grid_propagate(False)
        self._build()
        self.refresh(service.info)

    @property
    def connected(self) -> bool:
        return self._connected

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        theme = self.theme
        card = ctk.CTkFrame(
            self,
            fg_color=theme.c("panel"),
            corner_radius=14,
            border_width=1,
            border_color=theme.c("border"),
        )
        card.pack(fill="x")
        card.columnconfigure(0, weight=1)

        head = tk.Frame(card, bg=theme.c("panel"))
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 4))
        self._status_icon = tk.Label(
            head,
            text=icons.icon("account"),
            font=theme.icon_font("icon_large"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
        )
        self._status_icon.pack(side="left")
        self._title = tk.Label(
            head,
            text="Compte YouTube",
            font=theme.font("title", "bold"),
            bg=theme.c("panel"),
            fg=theme.c("text"),
            padx=10,
        )
        self._title.pack(side="left")

        self._detail = tk.Label(
            card,
            text="",
            font=theme.font("body"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
            wraplength=WRAP,
            justify="left",
            anchor="w",
        )
        self._detail.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))

        tk.Frame(card, bg=theme.c("border"), height=1).grid(row=2, column=0, sticky="ew", padx=18)

        form = tk.Frame(card, bg=theme.c("panel"))
        form.grid(row=3, column=0, sticky="ew", padx=18, pady=14)
        form.columnconfigure(1, weight=1)

        tk.Label(
            form,
            text="Navigateur",
            font=theme.font("small"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
        ).grid(row=0, column=0, sticky="w", padx=(0, 12))

        self._browser_menu = ctk.CTkOptionMenu(
            form,
            values=["Firefox"] if self._firefox() else ["Aucun navigateur détecté"],
            font=theme.font("body"),
            dropdown_font=theme.font("body"),
            fg_color=theme.c("panel_alt"),
            button_color=theme.c("panel_alt"),
            button_hover_color=theme.c("panel_hover"),
            text_color=theme.c("text"),
            dropdown_fg_color=theme.c("panel_alt"),
            dropdown_hover_color=theme.c("panel_hover"),
            dropdown_text_color=theme.c("text"),
            height=32,
            corner_radius=8,
            state="normal" if self._firefox() else "disabled",
        )
        self._browser_menu.grid(row=0, column=1, sticky="ew")

        buttons = tk.Frame(card, bg=theme.c("panel"))
        buttons.grid(row=4, column=0, sticky="ew", padx=18)

        self._connect = ctk.CTkButton(
            buttons,
            text="Se connecter",
            font=theme.font("body", "bold"),
            height=40,
            corner_radius=10,
            fg_color=theme.c("accent"),
            hover_color=theme.c("accent_hover"),
            text_color=theme.c("on_accent"),
            command=self._connect_browser,
            state="normal" if self._firefox() else "disabled",
        )
        self._connect.pack(fill="x")

        self._import = ctk.CTkButton(
            buttons,
            text="Importer cookies.txt",
            font=theme.font("body"),
            height=40,
            corner_radius=10,
            fg_color=theme.c("panel_alt"),
            hover_color=theme.c("panel_hover"),
            text_color=theme.c("text"),
            command=self._import_file,
        )
        self._import.pack(fill="x", pady=(8, 0))

        self._logout = ctk.CTkButton(
            buttons,
            text="Se déconnecter",
            font=theme.font("body"),
            height=38,
            corner_radius=10,
            fg_color="transparent",
            hover_color=theme.c("panel_hover"),
            border_width=1,
            border_color=theme.c("danger"),
            text_color=theme.c("danger"),
            command=self._logout_now,
        )

        unsupported = sorted(
            {profile.label.split(" - ")[0] for profile in self._browsers if not profile.supported}
        )
        help_text = (
            "Firefox : import direct, sans fermer le navigateur.\n"
            "Chrome, Edge et Brave chiffrent leurs cookies : exportez un cookies.txt, "
            "puis utilisez l'import."
        )
        if unsupported:
            help_text += f"\nDétectés mais non supportés en direct : {', '.join(unsupported)}."
        tk.Label(
            card,
            text=help_text,
            font=theme.font("small"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
            wraplength=WRAP,
            justify="left",
            anchor="w",
        ).grid(row=5, column=0, sticky="ew", padx=18, pady=(14, 0))

        self._progress = ctk.CTkProgressBar(
            card, height=3, corner_radius=0, progress_color=theme.c("accent")
        )
        self._progress.grid(row=6, column=0, sticky="ew", padx=18, pady=(14, 18))
        self._progress.set(0)

    # ----------------------------------------------------------------- render
    def refresh(self, info: AccountInfo) -> None:
        self._connected = info.connected
        connected = info.connected
        self._status_icon.configure(
            fg=self.theme.c("success") if connected else self.theme.c("text_muted")
        )
        self._title.configure(
            text=info.display_name or ("Compte YouTube connecté" if connected else "Compte YouTube")
        )
        if connected:
            imported = info.imported_at.replace("T", " ")[:16] if info.imported_at else ""
            self._detail.configure(
                text=f"Connecté · {info.cookie_count} cookies · importé le {imported}",
                fg=self.theme.c("text_muted"),
            )
            self._logout.pack(fill="x", pady=(8, 0))
            self._connect.configure(text="Réimporter")
        else:
            self._detail.configure(
                text="Non connecté. L'import utilise la session YouTube de votre navigateur ; "
                "vos cookies restent dans data/account/.",
                fg=self.theme.c("text_muted"),
            )
            self._logout.pack_forget()
            self._connect.configure(text="Se connecter")

    def reload_browsers(self) -> None:
        self._browsers = self._service.browsers()

    def set_busy(self, busy: bool, message: str | None = None) -> None:
        self._busy = busy
        self._connect.configure(state="disabled" if busy or not self._firefox() else "normal")
        self._import.configure(state="disabled" if busy else "normal")
        if busy:
            self._progress.configure(mode="indeterminate")
            self._progress.start()
            if message:
                self._detail.configure(text=message, fg=self.theme.c("text_muted"))
        else:
            self._progress.stop()
            self._progress.set(0)

    # ---------------------------------------------------------------- actions
    def _firefox(self) -> bool:
        return any(profile.supported for profile in self._browsers)

    def _connect_browser(self) -> None:
        self._service.connect_from_browser("firefox" if self._firefox() else "none")

    def _import_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Choisir un fichier cookies.txt",
            filetypes=[("Cookies Netscape", "*.txt"), ("Tous les fichiers", "*.*")],
        )
        if path:
            self._service.connect_from_file(path)

    def _logout_now(self) -> None:
        self._service.disconnect()
