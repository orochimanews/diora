"""Account view: connect through browser cookies, see the current session, log out."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from diora.domain.models import AccountInfo
from diora.services.account_service import AccountService
from diora.ui import icons
from diora.ui.bridge import UiBridge
from diora.ui.theme import Theme

CARD_WIDTH = 580
WRAP = 500


class AccountView(tk.Frame):
    def __init__(self, master: tk.Misc, theme: Theme, service: AccountService, bridge: UiBridge) -> None:
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.theme = theme
        self._service = service
        self._browsers = service.browsers()
        self._busy = False

        self.columnconfigure(0, weight=1)
        self.columnconfigure(2, weight=1)
        self.rowconfigure(0, weight=1)

        card = ctk.CTkFrame(self, fg_color=theme.c("panel"), corner_radius=14, border_width=1, border_color=theme.c("border"))
        card.grid(row=0, column=1, sticky="n", pady=18)
        card.columnconfigure(0, weight=1)

        head = tk.Frame(card, bg=theme.c("panel"))
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 4))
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
        self._detail.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 12))

        tk.Frame(card, bg=theme.c("border"), height=1).grid(row=2, column=0, sticky="ew", padx=20)

        form = tk.Frame(card, bg=theme.c("panel"))
        form.grid(row=3, column=0, sticky="ew", padx=20, pady=14)
        form.columnconfigure(1, weight=1)

        tk.Label(
            form,
            text="Navigateur",
            font=theme.font("small"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
        ).grid(row=0, column=0, sticky="w", padx=(0, 12))

        firefox_available = any(profile.supported for profile in self._browsers)
        self._browser_menu = ctk.CTkOptionMenu(
            form,
            values=["Firefox"] if firefox_available else ["Aucun navigateur détecté"],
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
            state="normal" if firefox_available else "disabled",
        )
        self._browser_menu.grid(row=0, column=1, sticky="ew")

        buttons = tk.Frame(card, bg=theme.c("panel"))
        buttons.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 6))

        self._connect = ctk.CTkButton(
            buttons,
            text="Se connecter",
            font=theme.font("body", "bold"),
            height=40,
            width=150,
            corner_radius=10,
            fg_color=theme.c("accent"),
            hover_color=theme.c("accent_hover"),
            text_color=theme.c("on_accent"),
            command=self._connect_browser,
            state="normal" if firefox_available else "disabled",
        )
        self._connect.pack(side="left")

        self._import = ctk.CTkButton(
            buttons,
            text="Importer cookies.txt",
            font=theme.font("body"),
            height=40,
            width=170,
            corner_radius=10,
            fg_color=theme.c("panel_alt"),
            hover_color=theme.c("panel_hover"),
            text_color=theme.c("text"),
            command=self._import_file,
        )
        self._import.pack(side="left", padx=(10, 0))

        self._logout = ctk.CTkButton(
            buttons,
            text="Se déconnecter",
            font=theme.font("body"),
            height=40,
            width=140,
            corner_radius=10,
            fg_color="transparent",
            hover_color=theme.c("panel_hover"),
            border_width=1,
            border_color=theme.c("danger"),
            text_color=theme.c("danger"),
            command=self._logout_now,
        )
        self._logout.pack(side="right")

        unsupported = sorted({profile.label.split(" - ")[0] for profile in self._browsers if not profile.supported})
        help_text = (
            "Firefox : import direct, sans fermer le navigateur.\n"
            "Chrome, Edge et Brave chiffrent leurs cookies : exportez un fichier cookies.txt "
            "depuis le navigateur, puis utilisez le bouton d'import."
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
        ).grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 18))

        self._progress = ctk.CTkProgressBar(card, height=3, corner_radius=0, progress_color=theme.c("accent"))
        self._progress.grid(row=6, column=0, sticky="ew", padx=20, pady=(0, 12))
        self._progress.set(0)

        bridge.on("account.changed", self._on_changed)
        bridge.on("account.busy", self._on_busy)
        self._render(service.info)

    # ---------------------------------------------------------------- render
    def _render(self, info: AccountInfo) -> None:
        connected = info.connected
        self._status_icon.configure(fg=self.theme.c("success") if connected else self.theme.c("text_muted"))
        self._title.configure(
            text=info.display_name or ("Compte YouTube connecté" if connected else "Compte YouTube"),
        )
        if connected:
            imported = info.imported_at.replace("T", " ")[:16] if info.imported_at else ""
            detail = f"Connecté · {info.cookie_count} cookies · importé le {imported}"
            self._detail.configure(text=detail, fg=self.theme.c("text_muted"))
            self._logout.pack(side="right")
            self._connect.configure(text="Réimporter")
        else:
            self._detail.configure(
                text="Non connecté. L'import utilise la session YouTube de votre navigateur ; "
                "vos cookies restent dans data/account/.",
                fg=self.theme.c("text_muted"),
            )
            self._logout.pack_forget()
            self._connect.configure(text="Se connecter")

    def _on_changed(self, info: AccountInfo) -> None:
        self._browsers = self._service.browsers()
        self._render(info)

    def _on_busy(self, busy: bool, message: str | None = None) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self._connect.configure(state=state)
        self._import.configure(state=state)
        if busy:
            self._progress.configure(mode="indeterminate")
            self._progress.start()
            if message:
                self._detail.configure(text=message, fg=self.theme.c("text_muted"))
        else:
            self._progress.stop()
            self._progress.set(0)

    # --------------------------------------------------------------- actions
    def _connect_browser(self) -> None:
        browser = "firefox" if any(profile.supported for profile in self._browsers) else "none"
        self._service.connect_from_browser(browser)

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

    def on_show(self) -> None:
        pass

    def update_playing(self, track_id: str | None) -> None:
        """This view has no track list; kept for the common view interface."""
