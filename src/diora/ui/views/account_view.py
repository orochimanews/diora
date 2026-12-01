"""Account tab: the connection card on the left, the feed panel on the right.

The view is a thin composition: ``AccountCard`` handles cookies and the
``FeedPanel`` renders recommendations and playlists. Both talk to services;
nothing here touches the network or stores state.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from diora.domain.models import AccountInfo, MediaMode, Track
from diora.services.account_service import AccountService
from diora.services.feed_service import FeedService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.theme import Theme
from diora.ui.widgets.account_card import AccountCard
from diora.ui.widgets.feed_panel import FeedPanel


class AccountView(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        service: AccountService,
        feed: FeedService,
        bridge: UiBridge,
        on_play: Callable[[Track, list[Track], int], None],
        *,
        on_download: Callable[[Track, MediaMode], None] | None = None,
        thumbnails: ThumbnailService | None = None,
        show_thumbnails: bool = False,
    ) -> None:
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.theme = theme
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        self._card = AccountCard(self, theme, service)
        self._card.grid(row=0, column=0, sticky="ns", padx=(16, 8), pady=18)

        self._feed = FeedPanel(
            self,
            theme,
            feed,
            bridge,
            on_play,
            on_download=on_download,
            thumbnails=thumbnails,
            show_thumbnails=show_thumbnails,
        )
        self._feed.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=(18, 4))
        self._feed.set_connected(service.info.connected)

        bridge.on("account.changed", self._on_changed)
        bridge.on("account.busy", self._on_busy)

    def _on_changed(self, info: AccountInfo) -> None:
        self._card.reload_browsers()
        self._card.refresh(info)
        # A successful import (first time or re-import) reloads both panels.
        self._feed.set_connected(info.connected, load=info.connected)

    def _on_busy(self, busy: bool, message: str | None = None) -> None:
        self._card.set_busy(busy, message)

    def on_show(self) -> None:
        self._feed.on_show()

    def update_playing(self, track_id: str | None) -> None:
        self._feed.update_playing(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._feed.set_thumbnails(enabled)
