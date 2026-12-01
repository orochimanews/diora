"""Settings dialog: appearance, window size, playback, YouTube, shortcuts, about.

Everything shown here is wired to a real behaviour. Changes are collected in
the form and applied when the user saves; Escape closes without saving, and a
click outside the dialog closes it too.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

import diora
from diora.config.paths import Paths
from diora.config.settings import SHORTCUTS, Settings
from diora.ui import icons
from diora.ui.shortcuts import conflicts, from_event, normalize, parse, to_display
from diora.ui.theme import Theme
from diora.ui.widgets.number_stepper import NumberStepper
from diora.ui.widgets.scroll_frame import ScrollFrame

QUALITY_LABELS = {"best": "Meilleure", "medium": "Moyenne", "low": "Basse"}
QUALITY_KEYS = {label: key for key, label in QUALITY_LABELS.items()}

# Window presets. ``last`` is not a size: it keeps the geometry of the
# previous session, which is what Diora did before this setting existed.
WINDOW_LABELS = {
    "maximized": "Maximisée",
    "large": "Grande",
    "medium": "Moyenne",
    "small": "Petite",
}
WINDOW_KEYS = {label: key for key, label in WINDOW_LABELS.items()}
WINDOW_NOW_ORDER = ("maximized", "large", "medium", "small")
START_LABELS = {"last": "Dernière taille", **WINDOW_LABELS}
START_KEYS = {label: key for key, label in START_LABELS.items()}

SHORTCUT_LABELS = {
    "play_pause": "Lecture / pause",
    "play_pause_global": "Lecture / pause (global)",
    "stop": "Arrêter la lecture",
    "next_track": "Piste suivante",
    "previous_track": "Piste précédente",
    "seek_forward": "Avancer",
    "seek_backward": "Reculer",
    "volume_up": "Volume +",
    "volume_down": "Volume -",
    "mute": "Couper le son",
    "focus_search": "Aller au champ de recherche",
    "next_tab": "Onglet suivant",
    "previous_tab": "Onglet précédent",
    "nav_playlists": "Onglet Playlists",
    "nav_search": "Onglet Recherche",
    "nav_radio": "Onglet Radio",
    "nav_history": "Onglet Historique",
    "nav_account": "Onglet Compte",
    "nav_local": "Onglet Local",
    "nav_settings": "Ouvrir les paramètres",
    "quit": "Quitter Diora",
}


class SettingsDialog(ctk.CTkToplevel):
    def __init__(
        self,
        parent: tk.Misc,
        theme: Theme,
        settings: Settings,
        paths: Paths,
        *,
        on_saved: Callable[[], None],
        clear_cache: Callable[[], None],
        notify: Callable[[str, str], None],
        apply_window_size: Callable[[str], None] | None = None,
        update_ytdlp: Callable[[], None] | None = None,
        ytdlp_version: str = "",
    ) -> None:
        super().__init__(parent)
        self._parent = parent
        self.theme = theme
        self._settings = settings
        self._paths = paths
        self._on_saved = on_saved
        self._clear_cache = clear_cache
        self._notify = notify
        self._apply_window_size = apply_window_size
        self._update_ytdlp = update_ytdlp
        self._ytdlp_version = ytdlp_version
        self._combos = settings.shortcuts()
        self._capture_action: str | None = None
        self._shortcut_buttons: dict[str, ctk.CTkButton] = {}
        self._parent_binding: str | None = None

        self.title("Paramètres")
        self.geometry("840x680")
        self.minsize(720, 560)
        self.configure(fg_color=theme.c("bg"))
        self.transient(parent)

        self._tabs = ctk.CTkTabview(
            self,
            fg_color=theme.c("panel"),
            segmented_button_selected_color=theme.c("accent"),
            segmented_button_selected_hover_color=theme.c("accent_hover"),
            segmented_button_unselected_color=theme.c("panel_alt"),
            segmented_button_unselected_hover_color=theme.c("panel_hover"),
            text_color=theme.c("text"),
            corner_radius=12,
            border_width=0,
            segmented_button_font=theme.font("body", "bold"),
        )
        self._tabs.pack(fill="both", expand=True, padx=14, pady=(14, 0))
        for name in ("Apparence", "Lecture", "YouTube", "Raccourcis", "À propos"):
            self._tabs.add(name)

        self._build_appearance()
        self._build_playback()
        self._build_youtube()
        self._build_shortcuts()
        self._build_about()

        footer = tk.Frame(self, bg=theme.c("bg"))
        footer.pack(fill="x", padx=16, pady=12)
        tk.Label(
            footer,
            text="Entrée pour enregistrer · Échap pour fermer",
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
        ).pack(side="left")
        self._save_button = ctk.CTkButton(
            footer,
            text="Enregistrer",
            font=theme.font("body", "bold"),
            height=40,
            width=150,
            corner_radius=10,
            fg_color=theme.c("accent"),
            hover_color=theme.c("accent_hover"),
            text_color=theme.c("on_accent"),
            command=self._save,
        )
        self._save_button.pack(side="right")
        ctk.CTkButton(
            footer,
            text="Annuler",
            font=theme.font("body"),
            height=40,
            width=110,
            corner_radius=10,
            fg_color=theme.c("panel_alt"),
            hover_color=theme.c("panel_hover"),
            text_color=theme.c("text"),
            command=self._close,
        ).pack(side="right", padx=(0, 10))

        self.bind("<Escape>", lambda _e: self._close())
        self.bind("<Return>", lambda _e: self._save())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._parent_binding = parent.bind("<Button-1>", self._click_outside, add="+")
        self.after(60, self.focus_force)
        self.after(80, self._center)

    # ---------------------------------------------------------------- building
    def _build_appearance(self) -> None:
        # The tab now holds eight rows: scroll instead of clipping the last
        # one when the dialog is not tall enough.
        scroll = ScrollFrame(self._tabs.tab("Apparence"), self.theme, background=self.theme.c("panel"))
        scroll.pack(fill="both", expand=True, padx=6, pady=(2, 8))
        tab = scroll.body
        self._section(tab, "Apparence")

        def build_theme(box: tk.Misc) -> tk.Misc:
            self._theme_toggle = ctk.CTkSegmentedButton(
                box,
                values=["Sombre", "Clair"],
                font=self.theme.font("body", "bold"),
                fg_color=self.theme.c("panel_alt"),
                selected_color=self.theme.c("accent"),
                selected_hover_color=self.theme.c("accent_hover"),
                unselected_color=self.theme.c("panel_alt"),
                unselected_hover_color=self.theme.c("panel_hover"),
                text_color=self.theme.c("text"),
            )
            self._theme_toggle.set("Clair" if self._settings.get("app", "theme") == "light" else "Sombre")
            return self._theme_toggle

        self._add_control(tab, "Thème", build_theme, "Sombre ou clair, appliqué immédiatement.")

        def build_scale(box: tk.Misc) -> tk.Misc:
            self._scale = ctk.CTkSlider(
                box,
                from_=0.8,
                to=1.6,
                number_of_steps=16,
                width=240,
                height=18,
                progress_color=self.theme.c("accent"),
                fg_color=self.theme.c("slider_track"),
                button_color=self.theme.c("accent"),
                button_hover_color=self.theme.c("accent_hover"),
                command=self._on_scale,
            )
            self._scale.set(float(self._settings.get("app", "ui_scale")))
            return self._scale

        def build_scale_value(box: tk.Misc) -> tk.Misc:
            self._scale_value = tk.Label(
                box,
                text=f"{self._settings.get('app', 'ui_scale'):.2f}x",
                font=self.theme.mono("body"),
                bg=self.theme.c("panel"),
                fg=self.theme.c("text"),
                width=6,
                anchor="e",
            )
            return self._scale_value

        self._add_control(
            tab,
            "Taille du texte et des éléments",
            build_scale,
            "De 0.8x à 1.6x.",
            extra_factory=build_scale_value,
        )

        self._section(tab, "Fenêtre")

        def build_window_now(box: tk.Misc) -> tk.Misc:
            self._window_now = ctk.CTkSegmentedButton(
                box,
                values=[WINDOW_LABELS[key] for key in WINDOW_NOW_ORDER],
                font=self.theme.font("body", "bold"),
                fg_color=self.theme.c("panel_alt"),
                selected_color=self.theme.c("accent"),
                selected_hover_color=self.theme.c("accent_hover"),
                unselected_color=self.theme.c("panel_alt"),
                unselected_hover_color=self.theme.c("panel_hover"),
                text_color=self.theme.c("text"),
                command=self._on_window_now,
            )
            # A window resized by hand matches no preset: leave the buttons
            # unselected rather than lying about the current size.
            self._window_now.set("")
            return self._window_now

        self._add_control(
            tab,
            "Taille maintenant",
            build_window_now,
            "Redimensionne la fenêtre tout de suite. Ce choix n'est pas retenu au démarrage.",
        )

        def build_window_start(box: tk.Misc) -> tk.Misc:
            self._window_start = ctk.CTkOptionMenu(
                box,
                values=list(START_LABELS.values()),
                font=self.theme.font("body"),
                dropdown_font=self.theme.font("body"),
                fg_color=self.theme.c("panel_alt"),
                button_color=self.theme.c("panel_alt"),
                button_hover_color=self.theme.c("panel_hover"),
                text_color=self.theme.c("text"),
                dropdown_fg_color=self.theme.c("panel_alt"),
                dropdown_hover_color=self.theme.c("panel_hover"),
                dropdown_text_color=self.theme.c("text"),
                width=176,
                height=34,
                corner_radius=8,
            )
            self._window_start.set(
                START_LABELS.get(str(self._settings.get("app", "window_size")), "Dernière taille")
            )
            return self._window_start

        self._add_control(
            tab,
            "Taille au démarrage",
            build_window_start,
            "Appliquée à la prochaine ouverture. « Dernière taille » reprend la taille et la position "
            "de la dernière session.",
        )

        def build_compact(box: tk.Misc) -> tk.Misc:
            self._compact = self._switch(box, self._settings.get("app", "compact_nav"))
            return self._compact

        self._add_control(
            tab,
            "Menu compact",
            build_compact,
            "Icônes seules dans le menu. Automatique sur fenêtre étroite.",
        )

        def build_thumbnails(box: tk.Misc) -> tk.Misc:
            self._show_thumbnails = self._switch(box, self._settings.get("app", "show_thumbnails"))
            return self._show_thumbnails

        self._add_control(
            tab,
            "Afficher les miniatures",
            build_thumbnails,
            "Vignettes des vidéos dans les listes. Téléchargées une fois puis gardées en cache.",
        )

        def build_related(box: tk.Misc) -> tk.Misc:
            self._show_related = self._switch(box, self._settings.get("app", "show_related"))
            return self._show_related

        self._add_control(
            tab,
            "Panneau de recommandations",
            build_related,
            "Affiche à droite les vidéos suggérées pour le morceau en cours. Désactivé par défaut.",
        )

    def _build_playback(self) -> None:
        tab = self._tabs.tab("Lecture")
        self._section(tab, "Lecture")

        def build_volume(box: tk.Misc) -> tk.Misc:
            self._volume = ctk.CTkSlider(
                box,
                from_=0,
                to=100,
                number_of_steps=100,
                width=240,
                height=18,
                progress_color=self.theme.c("accent"),
                fg_color=self.theme.c("slider_track"),
                button_color=self.theme.c("accent"),
                button_hover_color=self.theme.c("accent_hover"),
                command=self._on_volume,
            )
            self._volume.set(int(self._settings.get("playback", "volume")))
            return self._volume

        def build_volume_value(box: tk.Misc) -> tk.Misc:
            self._volume_value = tk.Label(
                box,
                text=f"{self._settings.get('playback', 'volume')}%",
                font=self.theme.mono("body"),
                bg=self.theme.c("panel"),
                fg=self.theme.c("text"),
                width=5,
                anchor="e",
            )
            return self._volume_value

        self._add_control(
            tab,
            "Volume",
            build_volume,
            "Appliqué tout de suite et au prochain lancement.",
            extra_factory=build_volume_value,
        )

        def build_remember(box: tk.Misc) -> tk.Misc:
            self._remember_volume = self._switch(box, self._settings.get("playback", "remember_volume"))
            return self._remember_volume

        self._add_control(
            tab,
            "Mémoriser le volume",
            build_remember,
            "Le dernier volume est réutilisé au prochain lancement.",
        )

        def build_seek(box: tk.Misc) -> tk.Misc:
            self._seek = NumberStepper(
                box,
                self.theme,
                int(self._settings.get("playback", "seek_seconds")),
                minimum=1,
                maximum=60,
                suffix=" s",
            )
            return self._seek

        self._add_control(
            tab,
            "Saut avant / arrière",
            build_seek,
            "Secondes sautées par les raccourcis de déplacement.",
        )

        def build_autoplay(box: tk.Misc) -> tk.Misc:
            self._autoplay = self._switch(box, self._settings.get("playback", "autoplay_next"))
            return self._autoplay

        self._add_control(
            tab,
            "Lire la suite automatiquement",
            build_autoplay,
            "Enchaîne sur le résultat suivant en fin de piste.",
        )

        def build_quality(box: tk.Misc) -> tk.Misc:
            self._quality = ctk.CTkOptionMenu(
                box,
                values=list(QUALITY_LABELS.values()),
                font=self.theme.font("body"),
                dropdown_font=self.theme.font("body"),
                fg_color=self.theme.c("panel_alt"),
                button_color=self.theme.c("panel_alt"),
                button_hover_color=self.theme.c("panel_hover"),
                text_color=self.theme.c("text"),
                dropdown_fg_color=self.theme.c("panel_alt"),
                dropdown_hover_color=self.theme.c("panel_hover"),
                dropdown_text_color=self.theme.c("text"),
                width=160,
                height=34,
                corner_radius=8,
            )
            self._quality.set(
                QUALITY_LABELS.get(self._settings.get("playback", "stream_quality"), "Meilleure")
            )
            return self._quality

        self._add_control(tab, "Qualité audio", build_quality, "Appliquée au prochain lancement de Diora.")

    def _build_youtube(self) -> None:
        tab = self._tabs.tab("YouTube")
        self._section(tab, "Recherche")

        def build_results(box: tk.Misc) -> tk.Misc:
            self._results = NumberStepper(
                box,
                self.theme,
                int(self._settings.get("youtube", "search_results")),
                minimum=10,
                maximum=50,
                step=5,
            )
            return self._results

        self._add_control(
            tab,
            "Résultats par recherche",
            build_results,
            "Entre 10 et 50. Plus de résultats = recherche un peu plus lente.",
        )

        def build_send_cookies(box: tk.Misc) -> tk.Misc:
            self._send_cookies = self._switch(box, self._settings.get("youtube", "send_cookies_to_player"))
            return self._send_cookies

        self._add_control(
            tab,
            "Envoyer les cookies au lecteur",
            build_send_cookies,
            "Désactivé par défaut : depuis 2026, YouTube peut refuser le flux audio d'une session connectée. "
            "Pris en compte au redémarrage.",
        )

        def build_clear(box: tk.Misc) -> tk.Misc:
            return ctk.CTkButton(
                box,
                text="Vider le cache",
                font=self.theme.font("body"),
                height=36,
                width=150,
                corner_radius=9,
                fg_color=self.theme.c("panel_alt"),
                hover_color=self.theme.c("panel_hover"),
                text_color=self.theme.c("text"),
                command=self._on_clear_cache,
            )

        self._add_control(
            tab,
            "Cache",
            build_clear,
            "Efface les recherches YouTube et radio, et les miniatures téléchargées.",
        )

        self._section(tab, "Compte")
        tk.Label(
            tab,
            text=(
                "La connexion passe par les cookies de votre navigateur. "
                "L'onglet Compte gère l'import, l'état de la session et la déconnexion."
            ),
            font=self.theme.font("small"),
            bg=self.theme.c("panel"),
            fg=self.theme.c("text_muted"),
            wraplength=620,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=18, pady=(4, 8))

    def _build_shortcuts(self) -> None:
        tab = self._tabs.tab("Raccourcis")
        tk.Label(
            tab,
            text="Cliquez sur une combinaison puis appuyez sur les touches voulues.",
            font=self.theme.font("small"),
            bg=self.theme.c("panel"),
            fg=self.theme.c("text_muted"),
            anchor="w",
        ).pack(fill="x", padx=18, pady=(12, 0))
        tk.Label(
            tab,
            text=(
                "« Lecture / pause (global) » est un raccourci Windows : il agit même "
                "quand Diora est en arrière-plan. Il doit inclure Ctrl, Alt, Maj ou Win."
            ),
            font=self.theme.font("small"),
            bg=self.theme.c("panel"),
            fg=self.theme.c("text_muted"),
            anchor="w",
            justify="left",
            wraplength=680,
        ).pack(fill="x", padx=18, pady=(2, 4))

        self._conflict_label = tk.Label(
            tab,
            text="",
            font=self.theme.font("small"),
            bg=self.theme.c("panel"),
            fg=self.theme.c("danger"),
            anchor="w",
            justify="left",
            wraplength=680,
        )
        self._conflict_label.pack(fill="x", padx=18)

        scroll = ScrollFrame(tab, self.theme, background=self.theme.c("panel"))
        scroll.pack(fill="both", expand=True, padx=6, pady=(2, 8))
        body = scroll.body

        for action in SHORTCUTS:
            row = tk.Frame(body, bg=self.theme.c("panel"))
            row.pack(fill="x", padx=8, pady=3)
            tk.Label(
                row,
                text=SHORTCUT_LABELS.get(action, action),
                font=self.theme.font("body"),
                bg=self.theme.c("panel"),
                fg=self.theme.c("text"),
                anchor="w",
                width=30,
            ).pack(side="left")
            button = ctk.CTkButton(
                row,
                text=to_display(self._combos[action]),
                font=self.theme.mono("body"),
                height=34,
                width=190,
                corner_radius=8,
                fg_color=self.theme.c("panel_alt"),
                hover_color=self.theme.c("panel_hover"),
                text_color=self.theme.c("text"),
                command=lambda a=action: self._start_capture(a),
            )
            button.pack(side="right")
            self._shortcut_buttons[action] = button

        self._refresh_conflicts()

    def _build_about(self) -> None:
        tab = self._tabs.tab("À propos")
        self._section(tab, "Diora")
        for line in (
            f"Diora {diora.__version__}",
            self._ytdlp_version or "yt-dlp inconnu",
            "Lecteur audio : mpv (audio seul, sans publicité)",
            f"Dossier de données : {self._paths.data}",
        ):
            tk.Label(
                tab,
                text=line,
                font=self.theme.font("body"),
                bg=self.theme.c("panel"),
                fg=self.theme.c("text_muted"),
                anchor="w",
            ).pack(fill="x", padx=18, pady=2)

        actions = tk.Frame(tab, bg=self.theme.c("panel"))
        actions.pack(fill="x", padx=18, pady=(14, 6))
        self._button(actions, "Ouvrir les données", self._open_data, icon_name="folder").pack(side="left")
        self._button(actions, "Ouvrir les logs", self._open_logs, icon_name="folder").pack(side="left", padx=8)
        if self._update_ytdlp is not None:
            self._button(actions, "Mettre à jour yt-dlp", self._do_update, icon_name="refresh").pack(side="left")

        tk.Label(
            tab,
            text=(
                "Mettre à jour yt-dlp est indispensable quand YouTube change : "
                "c'est la première chose à essayer en cas d'erreur de lecture."
            ),
            font=self.theme.font("small"),
            bg=self.theme.c("panel"),
            fg=self.theme.c("text_muted"),
            wraplength=660,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=18, pady=(6, 10))

    # ----------------------------------------------------------------- helpers
    def _section(self, parent: tk.Misc, title: str) -> None:
        tk.Label(
            parent,
            text=title.upper(),
            font=self.theme.font("small", "bold"),
            bg=self.theme.c("panel"),
            fg=self.theme.c("accent"),
            anchor="w",
        ).pack(fill="x", padx=18, pady=(14, 6))

    def _add_control(
        self,
        parent: tk.Misc,
        label: str,
        factory: Callable[[tk.Misc], tk.Misc],
        hint: str = "",
        extra_factory: Callable[[tk.Misc], tk.Misc] | None = None,
    ) -> tk.Misc:
        """Add a labelled row. The control is *created inside* its container.

        Creating the widget with the tab as parent and repacking it with
        ``pack(in_=...)`` looks tempting but does not render reliably with
        CustomTkinter widgets, so each row builds its own control.
        """
        row = tk.Frame(parent, bg=self.theme.c("panel"))
        row.pack(fill="x", padx=18, pady=7)

        left = tk.Frame(row, bg=self.theme.c("panel"))
        left.pack(side="left", fill="x", expand=True)
        tk.Label(
            left,
            text=label,
            font=self.theme.font("body"),
            bg=self.theme.c("panel"),
            fg=self.theme.c("text"),
            anchor="w",
        ).pack(anchor="w")
        if hint:
            tk.Label(
                left,
                text=hint,
                font=self.theme.font("small"),
                bg=self.theme.c("panel"),
                fg=self.theme.c("text_muted"),
                anchor="w",
                justify="left",
                wraplength=440,
            ).pack(anchor="w")

        box = tk.Frame(row, bg=self.theme.c("panel"))
        box.pack(side="right", padx=(12, 0))
        control = factory(box)
        control.pack(side="left")
        if extra_factory is not None:
            extra = extra_factory(box)
            extra.pack(side="left", padx=(8, 0))
        return control

    def _switch(self, parent: tk.Misc, value: bool) -> ctk.CTkSwitch:
        switch = ctk.CTkSwitch(
            parent,
            text="",
            switch_width=46,
            switch_height=24,
            progress_color=self.theme.c("accent"),
            fg_color=self.theme.c("panel_alt"),
        )
        if value:
            switch.select()
        return switch

    def _button(self, parent: tk.Misc, text: str, command, icon_name: str | None = None) -> ctk.CTkButton:
        return ctk.CTkButton(
            parent,
            text=(icons.icon(icon_name) + "  " + text) if icon_name else text,
            font=self.theme.font("body"),
            height=38,
            corner_radius=9,
            fg_color=self.theme.c("panel_alt"),
            hover_color=self.theme.c("panel_hover"),
            text_color=self.theme.c("text"),
            command=command,
        )

    def _on_scale(self, value: float) -> None:
        self._scale_value.configure(text=f"{float(value):.2f}x")

    def _on_window_now(self, label: str) -> None:
        key = WINDOW_KEYS.get(label)
        if key is not None and self._apply_window_size is not None:
            self._apply_window_size(key)

    def _on_volume(self, value: float) -> None:
        self._volume_value.configure(text=f"{int(round(float(value)))}%")

    def _on_clear_cache(self) -> None:
        self._clear_cache()
        self._notify("Cache vidé.", "success")

    def _open_data(self) -> None:
        self._open_folder(self._paths.data)

    def _open_logs(self) -> None:
        self._open_folder(self._paths.logs_dir)

    @staticmethod
    def _open_folder(path) -> None:
        try:
            os.startfile(str(path))  # noqa: S606 - Windows-only desktop app
        except OSError:
            pass

    def _do_update(self) -> None:
        if self._update_ytdlp is not None:
            callback = self._update_ytdlp
            self._close()
            callback()

    # --------------------------------------------------------------- shortcuts
    def _start_capture(self, action: str) -> None:
        if self._capture_action is not None:
            self._stop_capture()
        self._capture_action = action
        button = self._shortcut_buttons[action]
        button.configure(text="Appuyez sur une touche…", fg_color=self.theme.c("accent_soft"))
        self.focus_force()
        self.bind("<KeyPress>", self._on_capture_key, add="+")

    def _on_capture_key(self, event: tk.Event) -> str | None:
        if self._capture_action is None:
            return None
        combo = from_event(event)
        if combo is None:
            return "break"
        action = self._capture_action
        self._combos[action] = combo
        self._stop_capture()
        self._refresh_conflicts()
        return "break"

    def _stop_capture(self) -> None:
        if self._capture_action is None:
            return
        action = self._capture_action
        self._capture_action = None
        try:
            self.unbind("<KeyPress>")
        except tk.TclError:
            pass
        button = self._shortcut_buttons.get(action)
        if button is not None:
            button.configure(text=to_display(self._combos[action]), fg_color=self.theme.c("panel_alt"))

    def _refresh_conflicts(self) -> None:
        messages: list[str] = []
        modifiers, key = parse(self._combos.get("play_pause_global", ""))
        if key and not modifiers:
            messages.append(
                "Le raccourci global doit inclure Ctrl, Alt, Maj ou Win."
            )
        duplicates = conflicts(self._combos)
        if duplicates:
            parts = [
                " / ".join(SHORTCUT_LABELS.get(action, action) for action in actions)
                for actions in duplicates.values()
            ]
            messages.append("Conflit : " + " · ".join(parts) + " partagent la même combinaison.")
        self._conflict_label.configure(text=" ".join(messages))

    # ------------------------------------------------------------------ saving
    def _collect(self) -> None:
        self._settings.set("app", "theme", "light" if self._theme_toggle.get() == "Clair" else "dark")
        self._settings.set("app", "ui_scale", round(float(self._scale.get()), 2))
        self._settings.set("app", "window_size", START_KEYS.get(self._window_start.get(), "last"))
        self._settings.set("app", "compact_nav", bool(self._compact.get()))
        self._settings.set("app", "show_thumbnails", bool(self._show_thumbnails.get()))
        self._settings.set("app", "show_related", bool(self._show_related.get()))
        self._settings.set("playback", "volume", int(round(float(self._volume.get()))))
        self._settings.set("playback", "remember_volume", bool(self._remember_volume.get()))
        self._settings.set("playback", "seek_seconds", self._seek.get())
        self._settings.set("playback", "autoplay_next", bool(self._autoplay.get()))
        self._settings.set("playback", "stream_quality", QUALITY_KEYS.get(self._quality.get(), "best"))
        self._settings.set("youtube", "search_results", self._results.get())
        self._settings.set("youtube", "send_cookies_to_player", bool(self._send_cookies.get()))
        for action, combo in self._combos.items():
            self._settings.set("shortcuts", action, normalize(combo))

    def _save(self) -> None:
        self._stop_capture()
        self._collect()
        self._settings.save(self._paths.settings_file)
        self._close()
        self._on_saved()

    # ----------------------------------------------------------------- closing
    def _click_outside(self, _event: tk.Event) -> None:
        self._close()

    def _center(self) -> None:
        try:
            self.update_idletasks()
            parent_x = self._parent.winfo_rootx()
            parent_y = self._parent.winfo_rooty()
            parent_w = self._parent.winfo_width()
            parent_h = self._parent.winfo_height()
            width = self.winfo_width()
            height = self.winfo_height()
            x = parent_x + max(0, (parent_w - width) // 2)
            y = parent_y + max(0, (parent_h - height) // 3)
            self.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    def _close(self) -> None:
        if self._parent_binding is not None:
            try:
                self._parent.unbind("<Button-1>", self._parent_binding)
            except tk.TclError:
                pass
            self._parent_binding = None
        try:
            self.destroy()
        except tk.TclError:
            pass
