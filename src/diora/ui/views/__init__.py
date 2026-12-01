"""Views: one class per navigation tab."""

from diora.ui.views.account_view import AccountView
from diora.ui.views.history_view import HistoryView
from diora.ui.views.local_view import LocalView
from diora.ui.views.playlists_view import PlaylistsView
from diora.ui.views.radio_view import RadioView
from diora.ui.views.search_view import SearchView

__all__ = [
    "AccountView",
    "HistoryView",
    "LocalView",
    "PlaylistsView",
    "RadioView",
    "SearchView",
]
