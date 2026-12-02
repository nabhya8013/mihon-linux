"""
Browse/Explore view — mirrors the Android Mihon Browse tab with two sections:
  1. Sources — list of installed sources to browse manga from
  2. Extensions — manage/install Tachiyomi APK extensions
"""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, Gio, Gdk
import logging
import threading
from ..core.models import SearchFilter
from ..core.database import get_db
from ..extensions.registry import get_registry
from ..extensions.repo_manager import get_repo_manager
from ..extensions.health_check import HealthChecker, HealthStatus, get_cached_health, set_cached_health
from .widgets import MangaGridView, EmptyState, LoadingSpinner
from .filters import FilterDialog
from .notify import notify, notify_error, notify_retry
from ..core.global_search import (
    GlobalSearch,
    STATUS_EMPTY,
    STATUS_ERROR,
    STATUS_OK,
    STATUS_TIMEOUT,
)

logger = logging.getLogger("browse")

# Per-source budget for a global search. One unresponsive source must not
# hold up every other source's results.
SOURCE_SEARCH_TIMEOUT = 10.0


class BrowseView(Gtk.Box):
    """
    The main Browse tab content.
    Contains a ViewStack with 'Sources' and 'Extensions' tabs
    matching Mihon Android's Browse layout.
    """

    def __init__(self, on_source_selected=None, on_manga_selected=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_source_selected = on_source_selected
        self._on_manga_selected = on_manga_selected
        self._build_ui()

    def _build_ui(self):
        # ── Tab Switcher ──────────────────────────────────────────────────
        self._view_stack = Adw.ViewStack()

        # Nested ToolbarView for the inline tab bar at top
        tab_bar = Adw.ViewSwitcher()
        tab_bar.set_stack(self._view_stack)
        tab_bar.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        tab_bar.set_margin_start(16)
        tab_bar.set_margin_end(16)
        tab_bar.set_margin_top(8)
        tab_bar.set_margin_bottom(8)
        self.append(tab_bar)
        self.append(Gtk.Separator())

        # ── Sources Tab ───────────────────────────────────────────────────
        sources_page = self._build_sources_tab()
        self._view_stack.add_titled_with_icon(sources_page, "sources", "Sources", "folder-publicshare-symbolic")

        # ── Extensions Tab ────────────────────────────────────────────────
        extensions_page = self._build_extensions_tab()
        self._view_stack.add_titled_with_icon(extensions_page, "extensions", "Extensions", "application-x-addon-symbolic")

        # ── Migrate Tab ───────────────────────────────────────────────────
        migrate_page = self._build_migrate_tab()
        self._view_stack.add_titled_with_icon(
            migrate_page, "migrate", "Global Search", "system-search-symbolic"
        )

        self._view_stack.set_visible_child_name("sources")

        # Content fills remaining space
        self._view_stack.set_vexpand(True)
        self.append(self._view_stack)

    # ══════════════════════════════════════════════════════════════════════
    #  SOURCES TAB
    # ══════════════════════════════════════════════════════════════════════

    def _build_sources_tab(self) -> Gtk.Widget:
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.set_margin_start(16)
        box.set_margin_end(16)
        box.set_margin_top(16)
        box.set_margin_bottom(16)

        # Sources group
        self._sources_group = Adw.PreferencesGroup(title="Installed Sources")
        self._sources_group.set_description("Tap a source to browse its catalog")
        box.append(self._sources_group)

        self._sources_list = Gtk.ListBox()
        self._sources_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._sources_list.add_css_class("boxed-list")
        self._sources_group.add(self._sources_list)

        scroll.set_child(box)
        self._load_sources()
        return scroll

    def _load_sources(self):
        # Clear existing
        child = self._sources_list.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self._sources_list.remove(child)
            child = nxt

        registry = get_registry()
        extensions = registry.get_all()

        if not extensions:
            row = Adw.ActionRow(title="No sources installed")
            row.set_subtitle("Install extensions from the Extensions tab")
            self._sources_list.append(row)
            return

        for ext in extensions:
            row = Adw.ActionRow(title=ext.name)
            row.set_subtitle(ext.info.description or ext.info.language.upper())

            # Source type icon
            is_jvm = ext.info.id.startswith("jvm_")
            icon_name = "application-x-addon-symbolic" if is_jvm else "folder-publicshare-symbolic"
            icon = Gtk.Image.new_from_icon_name(icon_name)
            row.add_prefix(icon)

            # Health status badge
            health = get_cached_health(ext.info.id)
            status_icon = self._health_status_icon(health.status if health else HealthStatus.UNKNOWN)
            status_icon.set_tooltip_text(self._health_tooltip(health))
            row.add_suffix(status_icon)

            # Language badge
            lang_label = Gtk.Label(label=ext.info.language.upper())
            lang_label.add_css_class("caption")
            lang_label.add_css_class("dim-label")
            lang_label.set_valign(Gtk.Align.CENTER)
            row.add_suffix(lang_label)

            # Test button
            test_btn = Gtk.Button(icon_name="system-run-symbolic")
            test_btn.add_css_class("flat")
            test_btn.set_tooltip_text("Run health check")
            test_btn.set_valign(Gtk.Align.CENTER)
            test_btn.connect("clicked", self._on_test_source_clicked, ext)
            row.add_suffix(test_btn)

            # Navigate arrow
            arrow = Gtk.Image.new_from_icon_name("go-next-symbolic")
            arrow.add_css_class("dim-label")
            row.add_suffix(arrow)

            row.set_activatable(True)
            row.connect("activated", lambda r, e=ext: self._on_source_selected(e) if self._on_source_selected else None)
            self._sources_list.append(row)

        # Start background health checks for sources without cached results
        self._start_background_health_checks(extensions)

    def _health_status_icon(self, status: HealthStatus) -> Gtk.Image:
        """Return an icon representing the health status."""
        icon_map = {
            HealthStatus.WORKING: ("emblem-ok-symbolic", "success"),
            HealthStatus.DEGRADED: ("emblem-important-symbolic", "warning"),
            HealthStatus.BROKEN: ("emblem-unreadable-symbolic", "error"),
            HealthStatus.UNKNOWN: ("help-about-symbolic", "dim-label"),
        }
        icon_name, css = icon_map.get(status, ("help-about-symbolic", "dim-label"))
        img = Gtk.Image.new_from_icon_name(icon_name)
        img.add_css_class(css)
        img.set_pixel_size(16)
        img.set_valign(Gtk.Align.CENTER)
        return img

    def _health_tooltip(self, health) -> str:
        if not health:
            return "Not tested yet — click the play button to run a health check"
        if health.status == HealthStatus.WORKING:
            return f"Working ✓ (last checked: {health.last_checked:.0f})"
        return f"{health.status.value.title()}: {health.error_summary}"

    def _on_test_source_clicked(self, button, extension):
        """Run a health check on the source and update the row."""
        button.set_sensitive(False)
        button.set_icon_name("view-refresh-symbolic")
        button.add_css_class("pulse")

        def on_complete(health):
            set_cached_health(health)
            # Find and update the row
            self._update_source_row(extension.info.id, health)
            button.set_sensitive(True)
            button.remove_css_class("pulse")
            button.set_icon_name("system-run-symbolic")
            return False

        checker = HealthChecker(on_complete=on_complete)
        checker.check_async(extension)

    def _update_source_row(self, source_id: str, health):
        """Update the status icon and tooltip for a source row."""
        child = self._sources_list.get_first_child()
        while child:
            # Check if this row matches the source_id (by checking the test button's data)
            # We'll identify by the row's title matching the extension name
            # Since we can't easily map, we'll reload the whole list for simplicity
            # A more efficient approach would store row references
            self._load_sources()
            break

    def _start_background_health_checks(self, extensions):
        """Run health checks in background for sources without cached results."""
        for ext in extensions:
            if get_cached_health(ext.info.id) is None:
                checker = HealthChecker(on_complete=lambda h: (set_cached_health(h), self._load_sources()))
                checker.check_async(ext)

    def reload_sources(self):
        """Rebuild the sources list (call after installing an extension)."""
        self._load_sources()

    # ══════════════════════════════════════════════════════════════════════
    #  EXTENSIONS TAB
    # ══════════════════════════════════════════════════════════════════════

    def _enable_apk_drop(self, widget):
        """
        Accept an APK dropped onto the Extensions tab.

        GTK4 hands over a Gio.File, so the drop is the same install path as
        the file chooser once the path is read off it.
        """
        target = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        target.connect("drop", self._on_apk_dropped)
        widget.add_controller(target)

    def _on_apk_dropped(self, _target, value, _x, _y):
        path = value.get_path() if hasattr(value, "get_path") else None
        if not path:
            notify_error(self, "That item is not a file on this machine.")
            return False
        if not path.lower().endswith(".apk"):
            notify_error(self, "Only .apk extension files can be installed.")
            return False
        self._install_apk(path)
        return True

    def _build_extensions_tab(self) -> Gtk.Widget:
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.set_margin_start(16)
        box.set_margin_end(16)
        box.set_margin_top(16)
        box.set_margin_bottom(16)

        # ── Install Section ───────────────────────────────────────────────
        install_group = Adw.PreferencesGroup(title="Install Extension")
        install_group.set_description("Install Tachiyomi-compatible extensions from APK files")

        install_row = Adw.ActionRow(title="Install from file…")
        install_row.set_subtitle("Select an APK, or drop one anywhere on this tab")
        install_icon = Gtk.Image.new_from_icon_name("document-open-symbolic")
        install_row.add_prefix(install_icon)
        install_btn = Gtk.Button(icon_name="list-add-symbolic")
        install_btn.add_css_class("flat")
        install_btn.set_valign(Gtk.Align.CENTER)
        install_btn.connect("clicked", self._on_install_apk_clicked)
        install_row.add_suffix(install_btn)
        install_row.set_activatable_widget(install_btn)
        install_group.add(install_row)

        box.append(install_group)

        # ── Built-in Extensions ───────────────────────────────────────────
        builtin_group = Adw.PreferencesGroup(title="Built-in")
        builtin_group.set_description("Native extensions bundled with Mihon Linux")
        box.append(builtin_group)

        self._builtin_list = Gtk.ListBox()
        self._builtin_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._builtin_list.add_css_class("boxed-list")
        builtin_group.add(self._builtin_list)

        # ── JVM Extensions ────────────────────────────────────────────────
        jvm_group = Adw.PreferencesGroup(title="Tachiyomi Extensions")
        jvm_group.set_description("Extensions loaded from APK files via the JVM bridge")
        box.append(jvm_group)

        self._jvm_list = Gtk.ListBox()
        self._jvm_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._jvm_list.add_css_class("boxed-list")
        jvm_group.add(self._jvm_list)

        self._jvm_empty = Adw.ActionRow(title="No extensions installed")
        self._jvm_empty.set_subtitle("Browse the catalog below or install an APK from file")
        self._jvm_list.append(self._jvm_empty)

        # ── Available (from configured extension repos) ────────────────────
        available_group = Adw.PreferencesGroup(title="Available")
        available_group.set_description(
            "Extensions published by your configured repositories"
        )
        box.append(available_group)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        controls.set_margin_bottom(8)

        self._repo_search = Gtk.SearchEntry()
        self._repo_search.set_placeholder_text("Search available extensions…")
        self._repo_search.set_hexpand(True)
        self._repo_search.connect("search-changed", lambda *_: self._render_available())
        controls.append(self._repo_search)

        self._repo_refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic")
        self._repo_refresh_btn.add_css_class("flat")
        self._repo_refresh_btn.set_tooltip_text("Refresh extension catalog")
        self._repo_refresh_btn.connect("clicked", lambda *_: self._load_available(force=True))
        controls.append(self._repo_refresh_btn)
        available_group.add(controls)

        self._repo_status = Gtk.Label(label="Loading extension catalog…")
        self._repo_status.add_css_class("dim-label")
        self._repo_status.set_xalign(0)
        self._repo_status.set_margin_bottom(4)
        available_group.add(self._repo_status)

        self._available_list = Gtk.ListBox()
        self._available_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._available_list.add_css_class("boxed-list")
        available_group.add(self._available_list)

        self._repo_entries = []
        self._repo_loading = False

        scroll.set_child(box)
        self._enable_apk_drop(scroll)
        self._load_extensions()
        self._load_available()
        return scroll

    # ── Extension catalog (remote repos) ──────────────────────────────────

    #: Rendering every entry would build thousands of widgets; the list is a
    #: search surface, not something anyone scrolls end to end.
    MAX_AVAILABLE_ROWS = 60

    def reload_available(self):
        """Re-fetch the repository index. Called when the repo set changes."""
        self._load_available(force=True)

    def _load_available(self, force: bool = False):
        """Fetch repo indexes on a background thread."""
        if self._repo_loading:
            return
        self._repo_loading = True
        self._repo_status.set_text("Loading extension catalog…")

        def work():
            try:
                from ..extensions.repo_manager import get_repo_manager
                entries = get_repo_manager().fetch_all(force=force)
                GLib.idle_add(self._on_available_loaded, entries)
            except Exception as e:
                GLib.idle_add(self._on_available_error, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _on_available_loaded(self, entries):
        self._repo_loading = False
        self._repo_entries = entries
        self._render_available()

    def _on_available_error(self, message: str):
        self._repo_loading = False
        self._repo_entries = []
        self._clear_list(self._available_list)
        self._repo_status.set_text(f"Could not load catalog: {message}")

    def _render_available(self):
        self._clear_list(self._available_list)
        if not self._repo_entries:
            return

        from ..extensions.repo_manager import get_repo_manager
        installed = get_repo_manager().installed_versions()

        query = self._repo_search.get_text().strip().lower()
        matches = [
            e for e in self._repo_entries
            if not query
            or query in e.display_name.lower()
            or query in e.lang.lower()
            or any(query in l.lower() for l in e.languages)
        ]

        updatable = sum(
            1 for e in matches
            if e.pkg in installed and e.version_code > installed[e.pkg]
        )
        shown = matches[: self.MAX_AVAILABLE_ROWS]

        status = f"{len(matches)} extension(s)"
        if len(matches) > len(shown):
            status += f" — showing first {len(shown)}, refine your search"
        if updatable:
            status += f" • {updatable} update(s) available"
        self._repo_status.set_text(status)

        for entry in shown:
            self._available_list.append(self._build_available_row(entry, installed))

    def _build_available_row(self, entry, installed: dict) -> Adw.ActionRow:
        row = Adw.ActionRow(title=entry.display_name)
        langs = ", ".join(entry.languages[:4]).upper()
        row.set_subtitle(f"v{entry.version} • {langs}")

        icon = Gtk.Image.new_from_icon_name("application-x-addon-symbolic")
        icon.set_pixel_size(32)
        row.add_prefix(icon)
        self._load_extension_icon(entry, icon)

        if entry.nsfw:
            badge = Gtk.Label(label="18+")
            badge.add_css_class("caption")
            badge.add_css_class("error")
            badge.set_valign(Gtk.Align.CENTER)
            row.add_suffix(badge)

        current = installed.get(entry.pkg)
        if current is not None and entry.version_code > current:
            label, css = "Update", "suggested-action"
        elif current is not None:
            label, css = "Reinstall", "flat"
        else:
            label, css = "Install", "flat"

        button = Gtk.Button(label=label)
        button.add_css_class(css)
        button.set_valign(Gtk.Align.CENTER)
        button.connect("clicked", self._on_install_from_repo, entry)
        row.add_suffix(button)
        return row

    def _load_extension_icon(self, entry, image: Gtk.Image):
        """
        Swap the generic add-on icon for the extension's own, once cached.

        Icons are fetched on a worker thread and written under the repo icon
        directory, so a second visit to the tab paints them immediately.
        """
        if not entry.icon_url:
            return

        def work():
            try:
                path = get_repo_manager().download_icon(entry)
            except Exception as exc:
                logger.debug("icon fetch failed for %s: %s", entry.pkg, exc)
                return
            if path:
                GLib.idle_add(self._apply_extension_icon, image, path)

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _apply_extension_icon(image: Gtk.Image, path: str):
        try:
            image.set_from_file(path)
            image.set_pixel_size(32)
        except Exception:
            # A truncated or unreadable icon just leaves the placeholder.
            pass
        return False

    def _on_install_from_repo(self, button, entry):
        button.set_sensitive(False)
        button.set_label("Installing…")

        def work():
            try:
                from ..extensions.extension_manager import get_extension_manager
                proxies = get_extension_manager().install_from_repo(entry)
                if proxies:
                    registry = get_registry()
                    for proxy in proxies:
                        registry.register(proxy)
                    GLib.idle_add(self._on_install_success, [entry.display_name])
                else:
                    GLib.idle_add(
                        self._on_install_error,
                        f"{entry.display_name} could not be loaded",
                    )
            except Exception as e:
                GLib.idle_add(self._on_install_error, str(e))
            finally:
                GLib.idle_add(self._render_available)

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _clear_list(listbox: Gtk.ListBox):
        child = listbox.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            listbox.remove(child)
            child = nxt

    # ══════════════════════════════════════════════════════════════════════
    #  MIGRATE TAB
    # ══════════════════════════════════════════════════════════════════════

    def focus_global_search(self, query: str = ""):
        """Open the Global Search tab and put the cursor in its query box."""
        self._view_stack.set_visible_child_name("migrate")
        if query:
            self._migrate_query_entry.set_text(query)
        self._migrate_query_entry.grab_focus()

    def _build_migrate_tab(self) -> Gtk.Widget:
        self._migrate_searching = False
        self._migrate_search = None
        self._migrate_sections = {}
        self._migrate_total = 0

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        controls.set_margin_start(16)
        controls.set_margin_end(16)
        controls.set_margin_top(16)
        controls.set_margin_bottom(8)

        title = Gtk.Label(label="Global Search")
        title.add_css_class("title-4")
        title.set_xalign(0)
        controls.append(title)

        help_text = Gtk.Label(
            label=(
                "Search every installed source at once. Results appear per source "
                "as each one answers, so a slow source does not hold up the rest. "
                "Use this to find a title on a new source before migrating. "
                "Optional query filters: src:<source-name> and id:<source-id>."
            )
        )
        help_text.add_css_class("dim-label")
        help_text.set_wrap(True)
        help_text.set_xalign(0)
        controls.append(help_text)

        self._migrate_reference_entry = Gtk.Entry()
        self._migrate_reference_entry.set_placeholder_text("Reference title (optional)")
        controls.append(self._migrate_reference_entry)

        query_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._migrate_query_entry = Gtk.SearchEntry()
        self._migrate_query_entry.set_placeholder_text("Search query (supports src: and id:)")
        self._migrate_query_entry.set_hexpand(True)
        self._migrate_query_entry.connect("activate", self._start_migrate_search)
        query_row.append(self._migrate_query_entry)

        self._migrate_search_btn = Gtk.Button(label="Search Sources")
        self._migrate_search_btn.add_css_class("suggested-action")
        self._migrate_search_btn.connect("clicked", self._start_migrate_search)
        query_row.append(self._migrate_search_btn)
        controls.append(query_row)

        # Filter chips for source health
        self._migrate_filter_chips = Gtk.FlowBox()
        self._migrate_filter_chips.set_valign(Gtk.Align.CENTER)
        self._migrate_filter_chips.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._migrate_filter_chips.set_max_children_per_line(6)
        self._migrate_filter_chips.set_min_children_per_line(4)
        self._migrate_filter_chips.set_margin_top(4)
        self._migrate_filter_chips.connect("selected-children-changed", self._on_migrate_filter_changed)
        self._build_migrate_filter_chips()
        controls.append(self._migrate_filter_chips)

        self._migrate_status_label = Gtk.Label(label="Ready to search")
        self._migrate_status_label.add_css_class("dim-label")
        self._migrate_status_label.set_xalign(0)
        controls.append(self._migrate_status_label)

        root.append(controls)
        root.append(Gtk.Separator())

        self._migrate_stack = Gtk.Stack()
        self._migrate_stack.set_vexpand(True)
        self._migrate_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)

        self._migrate_loading = LoadingSpinner("Searching installed sources...")
        self._migrate_stack.add_named(self._migrate_loading, "loading")

        self._migrate_empty = EmptyState(
            "system-search-symbolic",
            "No results yet",
            "Search all sources to find a migration target",
        )
        self._migrate_stack.add_named(self._migrate_empty, "empty")

        # One section per source, stacked, so results can stream in per source.
        self._migrate_results_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8
        )
        self._migrate_results_box.set_margin_top(8)
        self._migrate_results_box.set_margin_bottom(16)
        migrate_scroll = Gtk.ScrolledWindow()
        migrate_scroll.set_vexpand(True)
        migrate_scroll.set_child(self._migrate_results_box)
        self._migrate_stack.add_named(migrate_scroll, "results")

        self._migrate_stack.set_visible_child_name("empty")
        root.append(self._migrate_stack)
        return root

    def _start_migrate_search(self, *_):
        if self._migrate_searching:
            return

        raw_query = self._migrate_query_entry.get_text().strip()
        reference_query = self._migrate_reference_entry.get_text().strip()
        query, src_filter, id_filter = self._parse_migrate_query(raw_query)
        if not query:
            query = reference_query
        if not query:
            self._migrate_empty.set_title("Query required")
            self._migrate_status_label.set_text("Enter a title or search term to find migration candidates.")
            self._migrate_stack.set_visible_child_name("empty")
            return

        sources = self._filter_sources_for_migrate(src_filter, id_filter)
        # Apply health filter
        sources = self._filter_sources_by_health(sources)
        if not sources:
            self._migrate_empty.set_title("No matching sources")
            self._migrate_status_label.set_text("No installed source matched the src:/id: filters.")
            self._migrate_stack.set_visible_child_name("empty")
            return

        if self._migrate_search is not None:
            self._migrate_search.cancel()

        self._migrate_searching = True
        self._migrate_search_btn.set_sensitive(False)
        self._clear_migrate_results()
        self._migrate_sections = {}
        self._migrate_total = 0
        self._migrate_status_label.set_text(f"Searching {len(sources)} sources...")
        self._migrate_stack.set_visible_child_name("results")

        # One section per source, all shown up front as pending, so the user
        # can see which sources are still working.
        for ext in sources:
            self._migrate_sections[ext.id] = self._build_migrate_section(ext)

        search = GlobalSearch(sources, timeout=SOURCE_SEARCH_TIMEOUT)
        self._migrate_search = search

        def run():
            search.run(
                query,
                on_source_done=lambda result: GLib.idle_add(
                    self._on_migrate_source_done, search, result
                ),
                on_complete=lambda results: GLib.idle_add(
                    self._on_migrate_search_done, search, results, query
                ),
            )

        threading.Thread(target=run, daemon=True).start()

    def _build_migrate_section(self, ext):
        """A per-source group: header row with status, plus its result rows."""
        group = Adw.PreferencesGroup(title=ext.name)
        group.set_margin_start(16)
        group.set_margin_end(16)
        group.set_margin_top(8)

        status = Gtk.Label(label="Searching…")
        status.add_css_class("dim-label")
        group.set_header_suffix(status)

        rows = Gtk.ListBox()
        rows.set_selection_mode(Gtk.SelectionMode.NONE)
        rows.add_css_class("boxed-list")
        group.add(rows)

        self._migrate_results_box.append(group)
        return {"group": group, "status": status, "rows": rows, "ext": ext}

    def _on_migrate_source_done(self, search, result):
        """Render one source's results as soon as that source answers."""
        if search is not self._migrate_search:
            return False  # A newer search replaced this one.

        section = self._migrate_sections.get(result.source_id)
        if section is None:
            return False

        if result.status == STATUS_OK:
            section["status"].set_text(f"{result.count} results")
            for manga in result.manga:
                section["rows"].append(self._build_migrate_row(section["ext"], manga))
            self._migrate_total += result.count
        elif result.status == STATUS_EMPTY:
            section["status"].set_text("No results")
        elif result.status == STATUS_TIMEOUT:
            section["status"].set_text("Timed out")
            section["status"].set_tooltip_text(result.error)
        else:
            section["status"].set_text("Failed")
            section["status"].set_tooltip_text(result.error)

        pending = sum(
            1 for sid, sec in self._migrate_sections.items()
            if sec["status"].get_text() == "Searching…"
        )
        done = len(self._migrate_sections) - pending
        self._migrate_status_label.set_text(
            f"{done}/{len(self._migrate_sections)} sources answered · "
            f"{self._migrate_total} results"
        )
        return False

    def _build_migrate_row(self, ext, manga) -> Adw.ActionRow:
        row = Adw.ActionRow(title=manga.title or "Untitled")
        if manga.author:
            row.set_subtitle(manga.author)

        open_btn = Gtk.Button(icon_name="go-next-symbolic")
        open_btn.add_css_class("flat")
        open_btn.set_valign(Gtk.Align.CENTER)
        open_btn.set_tooltip_text("Open details")
        open_btn.connect("clicked", lambda *_btn, m=manga: self._open_migrate_candidate(m))

        add_btn = Gtk.Button(icon_name="list-add-symbolic")
        add_btn.add_css_class("flat")
        add_btn.set_valign(Gtk.Align.CENTER)
        add_btn.set_tooltip_text("Add to library")
        add_btn.connect(
            "clicked", lambda *_btn, m=manga: self._add_migrate_candidate_to_library(m)
        )

        row.add_suffix(add_btn)
        row.add_suffix(open_btn)
        row.set_activatable(True)
        row.connect("activated", lambda _row, m=manga: self._open_migrate_candidate(m))
        return row

    def _on_migrate_search_done(self, search, results, query):
        if search is not self._migrate_search:
            return False

        self._migrate_searching = False
        self._migrate_search_btn.set_sensitive(True)

        failed = [r for r in results if r.status in (STATUS_ERROR, STATUS_TIMEOUT)]
        if self._migrate_total == 0:
            self._migrate_empty.set_title("No migration matches")
            self._migrate_status_label.set_text(
                f"No source returned matches for '{query}'."
            )
            self._migrate_stack.set_visible_child_name("empty")
            return False

        if failed:
            self._migrate_status_label.set_text(
                f"Found {self._migrate_total} results across "
                f"{len(results) - len(failed)} sources ({len(failed)} failed)."
            )
        else:
            self._migrate_status_label.set_text(
                f"Found {self._migrate_total} results across {len(results)} sources."
            )
        return False

    def _open_migrate_candidate(self, manga):
        if self._on_manga_selected:
            self._on_manga_selected(manga)

    def _add_migrate_candidate_to_library(self, manga):
        try:
            db = get_db()
            manga_id = db.upsert_manga(manga)
            db.add_to_library(manga_id)
            manga.id = manga_id
            manga.in_library = True
            self._migrate_status_label.set_text(
                f"Added '{manga.title}' to library. Open details to verify before removing old source."
            )
        except Exception as e:
            self._migrate_status_label.set_text(f"Failed to add '{manga.title}': {e}")

    def _clear_migrate_results(self):
        child = self._migrate_results_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self._migrate_results_box.remove(child)
            child = nxt
        self._migrate_sections = {}
        self._migrate_total = 0

    @staticmethod
    def _parse_migrate_query(raw_query: str):
        src_filter = ""
        id_filter = ""
        terms = []
        for token in raw_query.split():
            lower = token.lower()
            if lower.startswith("src:") and len(token) > 4:
                src_filter = token[4:].strip().lower()
            elif lower.startswith("id:") and len(token) > 3:
                id_filter = token[3:].strip().lower()
            else:
                terms.append(token)
        return " ".join(terms).strip(), src_filter, id_filter

    @staticmethod
    def _filter_sources_for_migrate(src_filter: str, id_filter: str):
        sources = get_registry().get_all()
        if id_filter:
            sources = [ext for ext in sources if ext.id.lower() == id_filter]
        if src_filter:
            sources = [
                ext for ext in sources
                if src_filter in ext.name.lower() or src_filter in ext.id.lower()
            ]
        return sources

    def _build_migrate_filter_chips(self):
        """Build filter chips for source health status."""
        from ..extensions.health_check import HealthStatus
        self._migrate_filter_chips.remove_all()

        filters = [
            ("All", None),
            ("Working", HealthStatus.WORKING),
            ("Degraded", HealthStatus.DEGRADED),
            ("Broken", HealthStatus.BROKEN),
            ("JVM", "jvm"),
            ("Python", "python"),
        ]

        self._migrate_active_filter = None  # None = All

        for label, filter_val in filters:
            chip = Gtk.CheckButton(label=label)
            chip.set_group(None)  # We'll manage exclusivity manually
            chip.set_data("filter_val", filter_val)
            chip.connect("toggled", self._on_migrate_filter_chip_toggled)
            self._migrate_filter_chips.append(chip)

        # Select "All" by default
        first_chip = self._migrate_filter_chips.get_first_child()
        if first_chip:
            first_chip.set_active(True)

    def _on_migrate_filter_chip_toggled(self, chip):
        """Handle filter chip toggle - single selection."""
        if not chip.get_active():
            return
        # Deactivate all other chips
        child = self._migrate_filter_chips.get_first_child()
        while child:
            if child != chip:
                child.set_active(False)
            child = child.get_next_sibling()
        self._migrate_active_filter = chip.get_data("filter_val")

    def _on_migrate_filter_changed(self, flowbox):
        """Legacy handler for selection changes (kept for compatibility)."""
        pass

    def _filter_sources_by_health(self, sources):
        """Filter sources by active health filter."""
        if self._migrate_active_filter is None:
            return sources

        from ..extensions.health_check import HealthStatus, get_cached_health
        filter_val = self._migrate_active_filter

        if filter_val == "jvm":
            return [ext for ext in sources if ext.info.id.startswith("jvm_")]
        elif filter_val == "python":
            return [ext for ext in sources if not ext.info.id.startswith("jvm_")]
        elif isinstance(filter_val, HealthStatus):
            filtered = []
            for ext in sources:
                health = get_cached_health(ext.info.id)
                if health and health.status == filter_val:
                    filtered.append(ext)
            return filtered
        return sources

    def _load_extensions(self):
        """Populate the built-in and JVM extension lists."""
        registry = get_registry()

        self._clear_list(self._builtin_list)
        self._clear_list(self._jvm_list)

        has_jvm = False
        for ext in registry.get_all():
            is_jvm = ext.info.id.startswith("jvm_")
            if is_jvm:
                has_jvm = True
                self._add_jvm_extension_row(ext)
            else:
                self._add_builtin_extension_row(ext)

        if not has_jvm:
            self._jvm_empty = Adw.ActionRow(title="No extensions installed")
            self._jvm_empty.set_subtitle("Browse the catalog below or install an APK from file")
            self._jvm_list.append(self._jvm_empty)

    def _add_builtin_extension_row(self, ext):
        row = Adw.ActionRow(title=ext.name)
        row.set_subtitle(f"v{ext.info.version} • {ext.info.language.upper()}")

        icon = Gtk.Image.new_from_icon_name("emblem-ok-symbolic")
        icon.add_css_class("success")
        row.add_prefix(icon)

        badge = Gtk.Label(label="BUILT-IN")
        badge.add_css_class("caption")
        badge.add_css_class("dim-label")
        badge.set_valign(Gtk.Align.CENTER)
        row.add_suffix(badge)

        self._builtin_list.append(row)

    def _add_jvm_extension_row(self, ext):
        row = Adw.ActionRow(title=ext.name)
        row.set_subtitle(f"v{ext.info.version} • {ext.info.language.upper()} • JVM")

        icon = Gtk.Image.new_from_icon_name("application-x-addon-symbolic")
        row.add_prefix(icon)

        # Uninstall button
        uninstall_btn = Gtk.Button(icon_name="user-trash-symbolic")
        uninstall_btn.add_css_class("flat")
        uninstall_btn.add_css_class("error")
        uninstall_btn.set_valign(Gtk.Align.CENTER)
        uninstall_btn.set_tooltip_text("Uninstall")
        uninstall_btn.connect("clicked", lambda *_, eid=ext.info.id: self._on_uninstall(eid))
        row.add_suffix(uninstall_btn)

        self._jvm_list.append(row)

    # ── Actions ───────────────────────────────────────────────────────────

    def _on_install_apk_clicked(self, *_):
        """Open a file chooser dialog to select an APK."""
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Tachiyomi Extension APK")

        apk_filter = Gtk.FileFilter()
        apk_filter.set_name("APK files")
        apk_filter.add_pattern("*.apk")

        filter_model = Gio.ListStore(item_type=Gtk.FileFilter)
        filter_model.append(apk_filter)
        dialog.set_filters(filter_model)
        dialog.set_default_filter(apk_filter)

        # Get the toplevel window
        window = self.get_root()
        dialog.open(window, None, self._on_apk_file_selected)

    def _on_apk_file_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                apk_path = file.get_path()
                self._install_apk(apk_path)
        except Exception as e:
            if "Dismissed" not in str(e):
                logger.error("file dialog error: %s", e)

    def _install_apk(self, apk_path: str):
        """Install an APK extension in a background thread."""
        # Show a toast
        window = self.get_root()

        def do_install():
            try:
                from ..extensions.extension_manager import get_extension_manager
                manager = get_extension_manager()
                proxies = manager.install_from_apk(apk_path)
                if proxies:
                    # Register only newly installed proxies; existing user-installed ones stay.
                    registry = get_registry()
                    for proxy in proxies:
                        registry.register(proxy)
                    GLib.idle_add(self._on_install_success, [p.name for p in proxies])
                else:
                    GLib.idle_add(self._on_install_error, "Installation failed — check the APK file")
            except Exception as e:
                GLib.idle_add(self._on_install_error, str(e))

        threading.Thread(target=do_install, daemon=True).start()

    def _on_install_success(self, names):
        self._load_extensions()
        self._load_sources()
        window = self.get_root()
        if isinstance(window, Adw.ApplicationWindow):
            toast = Adw.Toast(title=f"Installed: {', '.join(names)}")
            toast.set_timeout(3)
            # Try to find the toast overlay
            try:
                window.get_content().add_toast(toast)
            except Exception:
                pass
        logger.info("installed extensions: %s", ", ".join(names))
        notify(self, f"Installed: {', '.join(names)}")

    def _on_install_error(self, message):
        window = self.get_root()
        if isinstance(window, Adw.ApplicationWindow):
            toast = Adw.Toast(title=f"Install failed: {message}")
            toast.set_timeout(5)
            try:
                window.get_content().add_toast(toast)
            except Exception:
                pass
        logger.error("install error: %s", message)
        notify_error(self, f"Extension install failed: {message}")

    def _on_uninstall(self, extension_id: str):
        """
        Uninstall a JVM extension.

        Unregistering alone only dropped it from the in-memory registry, so the
        JAR and its metadata survived and the extension reappeared on the next
        launch. Remove the installed files too.
        """
        registry = get_registry()
        removed = False
        try:
            from ..extensions.extension_manager import get_extension_manager
            manager = get_extension_manager()
            removed = manager.uninstall_by_extension_id(extension_id)
            if removed:
                # Remove any stale JVM proxies no longer present in manager.
                for ext in list(registry.get_all()):
                    if ext.info.id.startswith("jvm_") and manager.get_proxy(ext.info.id) is None:
                        registry.unregister(ext.info.id)
        except Exception as e:
            logger.error("uninstall error: %s", e)

        if not removed:
            registry.unregister(extension_id)
        self._load_extensions()
        self._load_sources()
        if getattr(self, "_repo_entries", None):
            self._render_available()


class SourceCatalogView(Gtk.Box):
    """
    Shows Popular, Latest, and allows searching within a specific source.
    Pushed onto the Navigation Stack when a source is selected.
    """

    def __init__(self, extension, on_manga_selected=None, on_back=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._extension = extension
        self._on_manga_selected = on_manga_selected
        self._on_back = on_back

        self._current_page = 1
        self._has_next = False
        self._loading_more = False
        self._current_mode = "popular"  # popular | latest | search
        self._search_query = ""
        self._manga_list = []
        # Source-defined filters: the FilterList spec as returned by the source,
        # and the state the user last applied to it.
        self._source_filters = None
        self._filter_state = []
        self._filters_loading = False

        self._build_ui()
        self._load_page(1)

    def _build_ui(self):
        # Header bar with back button
        header = Adw.HeaderBar()
        header.set_show_end_title_buttons(True)
        header.set_show_start_title_buttons(False)
        header.set_title_widget(Adw.WindowTitle(title=self._extension.name))

        back_btn = Gtk.Button(icon_name="go-previous-symbolic")
        back_btn.set_tooltip_text("Back")
        back_btn.connect("clicked", lambda *_: self._on_back() if self._on_back else None)
        header.pack_start(back_btn)

        # A label rather than an icon: Adwaita ships no funnel/filter symbolic,
        # so an icon button would render blank on a stock theme.
        self._filter_btn = Gtk.Button(label="Filters")
        self._filter_btn.set_tooltip_text("Filters")
        self._filter_btn.connect("clicked", self._on_filters_clicked)
        header.pack_end(self._filter_btn)

        self.append(header)

        # Mode tabs: Popular | Latest | Search
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        tab_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        tab_box.set_margin_start(16)
        tab_box.set_margin_end(16)
        tab_box.set_margin_top(8)
        tab_box.set_margin_bottom(8)
        tab_box.add_css_class("linked")

        self._popular_btn = Gtk.ToggleButton(label="Popular")
        self._popular_btn.set_active(True)
        self._popular_btn.set_hexpand(True)
        self._popular_btn.connect("toggled", self._on_mode_changed, "popular")

        self._latest_btn = Gtk.ToggleButton(label="Latest")
        self._latest_btn.set_group(self._popular_btn)
        self._latest_btn.set_hexpand(True)
        self._latest_btn.connect("toggled", self._on_mode_changed, "latest")

        self._search_btn = Gtk.ToggleButton(label="Search")
        self._search_btn.set_group(self._popular_btn)
        self._search_btn.set_hexpand(True)
        self._search_btn.connect("toggled", self._on_mode_changed, "search")

        tab_box.append(self._popular_btn)
        tab_box.append(self._latest_btn)
        tab_box.append(self._search_btn)
        top.append(tab_box)

        # Search bar (shown only in search mode)
        self._search_revealer = Gtk.Revealer()
        self._search_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)

        search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search_box.set_margin_start(16)
        search_box.set_margin_end(16)
        search_box.set_margin_bottom(8)

        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text(f"Search {self._extension.name}...")
        self._search_entry.set_hexpand(True)
        self._search_entry.connect("activate", self._on_search_activate)

        search_go = Gtk.Button(label="Go")
        search_go.add_css_class("suggested-action")
        search_go.connect("clicked", self._on_search_activate)

        search_box.append(self._search_entry)
        search_box.append(search_go)
        self._search_revealer.set_child(search_box)
        top.append(self._search_revealer)

        self.append(top)
        self.append(Gtk.Separator())

        # Content stack
        self._stack = Gtk.Stack()
        self._stack.set_vexpand(True)
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)

        self._loading = LoadingSpinner("Loading manga...")
        self._stack.add_named(self._loading, "loading")

        self._empty = EmptyState(
            "find-location-symbolic",
            "No manga found",
            "Try a different search term"
        )
        self._stack.add_named(self._empty, "empty")

        # Grid + load more button
        grid_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        self._grid = MangaGridView(on_manga_click=self._on_manga_selected)
        grid_box.append(self._grid)

        # Load more / pagination row
        self._load_more_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            halign=Gtk.Align.CENTER,
            margin_top=8,
            margin_bottom=16,
        )
        self._load_more_btn = Gtk.Button(label="Load More")
        self._load_more_btn.add_css_class("pill")
        self._load_more_btn.connect("clicked", self._load_more)
        self._load_more_box.append(self._load_more_btn)
        grid_box.append(self._load_more_box)

        self._stack.add_named(grid_box, "grid")

        # Make the grid scrollable
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_child(self._stack)
        self.append(scroll)

    def _on_mode_changed(self, btn, mode):
        if not btn.get_active():
            return
        self._current_mode = mode
        is_search = (mode == "search")
        self._search_revealer.set_reveal_child(is_search)
        if not is_search:
            # Popular/Latest take no filters, so drop the applied state rather
            # than have the button claim filters are active while they are not.
            if self._filter_state:
                self._filter_state = []
                self._filter_btn.remove_css_class("suggested-action")
                self._filter_btn.set_tooltip_text("Filters")
            self._manga_list = []
            self._load_page(1)

    def _on_search_activate(self, *_):
        self._search_query = self._search_entry.get_text().strip()
        if self._search_query or self._filter_state:
            self._manga_list = []
            self._load_page(1)

    # ── Source-defined filters ────────────────────────────────────────────

    def _on_filters_clicked(self, *_):
        if self._filters_loading:
            return

        if self._source_filters is not None:
            self._show_filter_dialog()
            return

        self._filters_loading = True
        self._filter_btn.set_sensitive(False)
        ext = self._extension

        def fetch():
            try:
                filters = ext.get_filters() or []
            except Exception as e:
                logger.error("get_filters failed for %s: %s", ext.name, e)
                filters = []
            GLib.idle_add(self._on_filters_loaded, filters)

        threading.Thread(target=fetch, daemon=True).start()

    def _on_filters_loaded(self, filters):
        self._filters_loading = False
        self._filter_btn.set_sensitive(True)
        self._source_filters = filters
        self._show_filter_dialog()

    def _show_filter_dialog(self):
        if not self._source_filters:
            self._filter_btn.set_tooltip_text("This source has no filters")
            return

        dialog = FilterDialog(
            parent=self.get_root(),
            source_name=self._extension.name,
            filters=self._source_filters,
            on_apply=self._on_filters_applied,
        )
        dialog.present()

    def _on_filters_applied(self, state):
        self._filter_state = state or []

        # Reflect that filters are active so the user can find their way back.
        if self._filter_state:
            self._filter_btn.add_css_class("suggested-action")
            self._filter_btn.set_tooltip_text("Filters (active)")
            self._search_btn.set_active(True)
            self._search_revealer.set_reveal_child(True)
        else:
            self._filter_btn.remove_css_class("suggested-action")
            self._filter_btn.set_tooltip_text("Filters")

        self._manga_list = []
        self._load_page(1)

    def _load_page(self, page: int):
        self._current_page = page
        if page == 1:
            self._stack.set_visible_child_name("loading")

        ext = self._extension
        mode = self._current_mode
        query = self._search_query
        filter_state = list(self._filter_state)

        # Applied filters always go through search, matching Android: Popular
        # and Latest have no filter parameter on the source API.
        if filter_state:
            mode = "search"

        def fetch():
            try:
                if mode == "popular":
                    results, has_next = ext.get_popular(page)
                elif mode == "latest":
                    results, has_next = ext.get_latest(page)
                else:
                    f = SearchFilter(query=query, source_filters=filter_state)
                    results, has_next = ext.search(f, page)
                GLib.idle_add(self._on_results, results, has_next, page)
            except Exception as e:
                GLib.idle_add(self._on_error, str(e))

        threading.Thread(target=fetch, daemon=True).start()

    def _on_results(self, results, has_next, page):
        self._has_next = has_next
        self._loading_more = False
        self._load_more_btn.set_label("Load More")
        self._load_more_btn.set_sensitive(True)
        if page == 1:
            self._manga_list = results
            if results:
                self._grid.set_manga(results)
                self._stack.set_visible_child_name("grid")
            else:
                self._stack.set_visible_child_name("empty")
        else:
            self._manga_list.extend(results)
            self._grid.append_manga(results)

        self._load_more_box.set_visible(has_next)

    def _on_error(self, message):
        self._loading_more = False
        self._load_more_btn.set_label("Load More")
        self._load_more_btn.set_sensitive(True)
        self._stack.set_visible_child_name("empty")
        self._empty.set_title("Could not reach this source")
        logger.error("source catalog error: %s", message)
        notify_retry(
            self,
            f"{self._extension.name}: {message}",
            lambda: self._load_page(self._current_page),
        )

    def _load_more(self, *_):
        if self._loading_more or not self._has_next:
            return
        self._loading_more = True
        self._load_more_btn.set_label("Loading...")
        self._load_more_btn.set_sensitive(False)
        self._load_page(self._current_page + 1)
