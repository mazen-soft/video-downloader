import gettext
import os

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from video_downloader.util import gobject_log
from video_downloader.util.connection import (CloseStack, PropertyBinding,
                                               SignalConnection)

N_ = gettext.gettext


class SettingsDialog(Adw.PreferencesWindow):
    def __init__(self, parent, settings):
        super().__init__(title=N_('Settings'), transient_for=parent)
        self._cs = CloseStack()
        self._settings = settings

        # General page
        general_page = Adw.PreferencesPage(title=N_('General'))
        self.add(general_page)

        # Download folder
        folder_group = Adw.PreferencesGroup(
            title=N_('Download Location'))
        self._build_folder_row(folder_group)
        general_page.add(folder_group)

        # Mode group
        mode_group = Adw.PreferencesGroup(
            title=N_('Default Mode'))
        mode_row = Adw.ComboRow(title=N_('Mode'))
        model = Gtk.StringList()
        model.append(N_('Audio'))
        model.append(N_('Video'))
        mode_row.set_model(model)
        mode_row.connect('notify::selected', self._on_mode_changed)
        initial_mode = settings.get_string('mode')
        mode_row.set_selected(0 if initial_mode == 'audio' else 1)
        mode_group.add(mode_row)
        general_page.add(mode_group)

        # Video page
        video_page = Adw.PreferencesPage(title=N_('Video'))
        self.add(video_page)

        video_group = Adw.PreferencesGroup(
            title=N_('Video Settings'))

        # Resolution
        resolution_row = Adw.ComboRow(title=N_('Resolution'))
        res_model = Gtk.StringList()
        self._resolution_values = []
        for name, label in [
                ('best', N_('Best')),
                ('4320', '4320p (8K)'),
                ('2160', '2160p (4K)'),
                ('1440', '1440p (HD)'),
                ('1080', '1080p (HD)'),
                ('720', '720p (HD)'),
                ('480', '480p'),
                ('360', '360p'),
                ('240', '240p'),
                ('144', '144p')]:
            res_model.append(label)
            self._resolution_values.append(int(name) if name != 'best'
                                           else 2**16-1)
        resolution_row.set_model(res_model)
        current_res = settings.get_uint('resolution')
        resolution_row.set_selected(
            self._resolution_values.index(current_res)
            if current_res in self._resolution_values
            else self._resolution_values.index(1080))
        resolution_row.connect('notify::selected',
                               self._on_resolution_changed)
        video_group.add(resolution_row)

        # Prefer MPEG
        mpeg_row = Adw.ActionRow(
            title=N_('Prefer MPEG format'),
            subtitle=N_('Prefer MPEG (MP4) format when available'))
        mpeg_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        mpeg_switch.set_active(settings.get_boolean('prefer-mpeg'))
        mpeg_switch.connect('state-set', self._on_mpeg_changed)
        mpeg_row.add_suffix(mpeg_switch)
        mpeg_row.set_activatable_widget(mpeg_switch)
        video_group.add(mpeg_row)

        video_page.add(video_group)

        # Subtitles page
        subs_page = Adw.PreferencesPage(title=N_('Subtitles'))
        self.add(subs_page)

        subs_group = Adw.PreferencesGroup(
            title=N_('Automatic Subtitles'),
            description=N_('Additional subtitle languages to download. '
                            'Use language codes like "en", "de", "ar", '
                            'or "all" for all languages.'))
        self._build_subtitles_row(subs_group)
        subs_page.add(subs_group)

    def _build_folder_row(self, group):
        current_path = self._settings.get_string('download-folder')
        folder_row = Adw.ActionRow(
            title=N_('Download Folder'),
            subtitle=current_path or N_('Not set'))
        folder_btn = Gtk.Button(label=N_('Browse…'))
        folder_btn.add_css_class('flat')
        folder_btn.connect('clicked', self._on_folder_clicked, folder_row)
        folder_row.add_suffix(folder_btn)

        reset_btn = Gtk.Button(label=N_('Reset'))
        reset_btn.add_css_class('flat')
        reset_btn.connect('clicked', lambda _b: self._on_folder_reset(
            folder_row))
        folder_row.add_suffix(reset_btn)

        group.add(folder_row)
        self._folder_row = folder_row

    def _on_folder_clicked(self, _btn, folder_row):
        def on_dialog(dialog, task):
            try:
                file = dialog.select_folder_finish(task)
            except GLib.GError:
                return
            if file and file.get_path():
                path = file.get_path()
                home = os.path.expanduser('~')
                if os.path.commonpath([home, path]) == home:
                    path = '~' + path[len(home):]
                self._settings.set_string('download-folder', path)
                folder_row.set_subtitle(path)

        dialog = Gtk.FileDialog(modal=True,
                                title=N_('Choose Download Folder'))
        dialog.select_folder(self, None, on_dialog)

    def _on_folder_reset(self, folder_row):
        self._settings.reset('download-folder')
        default = self._settings.get_string('download-folder')
        folder_row.set_subtitle(default)

    def _on_mode_changed(self, row, _pspec):
        mode = 'audio' if row.get_selected() == 0 else 'video'
        self._settings.set_string('mode', mode)

    def _on_resolution_changed(self, row, _pspec):
        res = self._resolution_values[row.get_selected()]
        self._settings.set_uint('resolution', res)

    def _on_mpeg_changed(self, switch, state):
        self._settings.set_boolean('prefer-mpeg', state)
        return True

    def _build_subtitles_row(self, group):
        current = self._settings.get_strv('automatic-subtitles')

        entry_row = Adw.EntryRow(title=N_('Language codes'))
        entry_row.set_input_hints(
            Gtk.InputHints.NO_SPELLCHECK | Gtk.InputHints.NO_EMOJI)
        entry_row.connect('activate', self._on_subtitle_add, group)

        group.add(entry_row)

        add_btn = Gtk.Button(label=N_('Add'))
        add_btn.add_css_class('flat')
        add_btn.connect('clicked', self._on_subtitle_add, group)
        entry_row.add_suffix(add_btn)

        self._subtitle_list = group
        for lang in current:
            self._add_subtitle_tag(lang, group)

    def _on_subtitle_add(self, widget, group):
        if isinstance(widget, Adw.EntryRow):
            entry = widget
        else:
            entry = None
            for child in group:
                if isinstance(child, Adw.EntryRow):
                    entry = child
                    break
        if not entry:
            return
        text = entry.get_text().strip()
        if not text:
            return
        entry.set_text('')
        langs = self._settings.get_strv('automatic-subtitles')
        if text not in langs:
            langs.append(text)
            self._settings.set_strv('automatic-subtitles', langs)
            self._add_subtitle_tag(text, group)

    def _add_subtitle_tag(self, lang, group):
        tag = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tag.set_margin_start(12)
        tag.set_margin_end(12)
        tag.set_margin_top(3)
        tag.set_margin_bottom(3)

        label = Gtk.Label(label=lang)
        label.add_css_class('caption')
        tag.append(label)

        remove_btn = Gtk.Button(label='✕')
        remove_btn.add_css_class('flat')
        remove_btn.add_css_class('circular')
        remove_btn.set_valign(Gtk.Align.CENTER)
        remove_btn.connect('clicked', self._on_subtitle_remove,
                           lang, tag)
        tag.append(remove_btn)

        group.add(tag)

    def _on_subtitle_remove(self, _btn, lang, tag):
        self._subtitle_list.remove(tag)
        langs = self._settings.get_strv('automatic-subtitles')
        if lang in langs:
            langs = [l for l in langs if l != lang]
            self._settings.set_strv('automatic-subtitles', langs)

    def destroy(self):
        self._cs.close()
        super().destroy()
