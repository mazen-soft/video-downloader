import gettext
import threading
import urllib.request

from gi.repository import GdkPixbuf, GLib, Gtk

N_ = gettext.gettext

THUMBNAIL_SIZE = 72


def _format_duration(seconds):
    if not seconds:
        return ''
    seconds = int(seconds)
    h, m, s = seconds // 3600, seconds % 3600 // 60, seconds % 60
    if h > 0:
        return '%d:%02d:%02d' % (h, m, s)
    return '%d:%02d' % (m, s)


class PlaylistSelectionDialog(Gtk.Dialog):
    __gtype_name__ = 'VideoDownloaderPlaylistSelectionDialog'

    def __init__(self, parent, videos_info):
        super().__init__(modal=True, destroy_with_parent=True,
                         title=N_('Select Videos'),
                         use_header_bar=True,
                         transient_for=parent,
                         default_width=640, default_height=520)
        self._videos_info = videos_info
        self._selected = [True] * len(videos_info)
        self._rows = []
        self._updating = False

        self.add_button(N_('Cancel'), Gtk.ResponseType.CANCEL)
        self._download_btn = self.add_button('', Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)

        area = self.get_content_area()

        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header_box.set_margin_start(18)
        header_box.set_margin_end(18)
        header_box.set_margin_top(18)

        count_label = Gtk.Label()
        count_label.add_css_class('heading')
        self._count_label = count_label
        header_box.append(count_label)

        spacer = Gtk.Label(hexpand=True)
        header_box.append(spacer)

        select_all_btn = Gtk.Button(label=N_('Select All'))
        select_all_btn.add_css_class('flat')
        select_all_btn.connect('clicked', self._on_select_all)
        header_box.append(select_all_btn)

        deselect_all_btn = Gtk.Button(label=N_('Deselect All'))
        deselect_all_btn.add_css_class('flat')
        deselect_all_btn.connect('clicked', self._on_deselect_all)
        header_box.append(deselect_all_btn)

        area.append(header_box)

        scrolled = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scrolled.set_propagate_natural_height(True)

        list_box = Gtk.ListBox()
        list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        list_box.add_css_class('boxed-list')
        self._list_box = list_box

        for i, info in enumerate(videos_info):
            row = self._build_row(i, info)
            list_box.append(row)
            self._rows.append(row)

        scrolled.set_child(list_box)
        area.append(scrolled)

        self._update_count()

    def _update_count(self):
        selected_count = sum(1 for s in self._selected if s)
        total = len(self._videos_info)
        total_secs = sum(
            int(v.get('duration') or 0) for i, v in enumerate(self._videos_info)
            if self._selected[i])
        dur_str = _format_duration(total_secs)
        label = N_('{} of {} selected').format(selected_count, total)
        if dur_str:
            label += '  ·  ' + dur_str
        self._count_label.set_text(label)
        self._download_btn.set_sensitive(selected_count > 0)
        self._download_btn.set_label(
            N_('Download ({})').format(selected_count) if selected_count > 0
            else N_('Download'))

    def _build_row(self, index, info):
        row = Gtk.ListBoxRow()
        row.set_margin_top(3)
        row.set_margin_bottom(3)

        main_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        main_box.set_margin_start(6)
        main_box.set_margin_end(12)
        main_box.set_margin_top(6)
        main_box.set_margin_bottom(6)

        check = Gtk.CheckButton()
        check.set_active(True)
        check.set_valign(Gtk.Align.CENTER)
        check.connect('toggled', self._on_toggle, index)
        main_box.append(check)

        thumb_box = Gtk.Box(valign=Gtk.Align.CENTER)
        thumb_box.set_size_request(THUMBNAIL_SIZE + 8, THUMBNAIL_SIZE + 8)

        placeholder = Gtk.Image(icon_name='video-x-generic-symbolic',
                                pixel_size=THUMBNAIL_SIZE // 2)
        placeholder.set_size_request(THUMBNAIL_SIZE, THUMBNAIL_SIZE)
        placeholder.add_css_class('dim-label')
        thumb_box.append(placeholder)

        main_box.append(thumb_box)

        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                           vexpand=True, hexpand=True)

        title = info.get('title') or info.get('id') or N_('Unknown')
        title_label = Gtk.Label(label=title, xalign=0, wrap=True,
                                max_width_chars=50, hexpand=True)
        title_label.add_css_class('body')
        info_box.append(title_label)

        meta_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        duration_secs = info.get('duration')
        if duration_secs:
            dur_label = Gtk.Label(label=_format_duration(duration_secs),
                                  xalign=0)
            dur_label.add_css_class('caption')
            dur_label.add_css_class('dim-label')
            meta_box.append(dur_label)

        video_id = info.get('id', '')
        if video_id:
            id_label = Gtk.Label(label=video_id, xalign=0)
            id_label.add_css_class('caption')
            id_label.add_css_class('dim-label')
            meta_box.append(id_label)

        info_box.append(meta_box)
        main_box.append(info_box)
        row.set_child(main_box)
        row.check_button = check

        thumb_url = info.get('thumbnail')
        if thumb_url:
            _start_thumbnail_load(thumb_url, placeholder, thumb_box)

        return row

    def _on_toggle(self, button, index):
        if self._updating:
            return
        self._selected[index] = button.get_active()
        self._update_count()

    def _set_all(self, selected):
        self._updating = True
        for i in range(len(self._selected)):
            self._selected[i] = selected
        for row in self._rows:
            row.check_button.handler_block_by_func(self._on_toggle)
            row.check_button.set_active(selected)
            row.check_button.handler_unblock_by_func(self._on_toggle)
        self._updating = False
        self._update_count()

    def _on_select_all(self, _btn):
        self._set_all(True)

    def _on_deselect_all(self, _btn):
        self._set_all(False)

    @property
    def selected_indices(self):
        return [i for i, s in enumerate(self._selected) if s]


def _start_thumbnail_load(url, placeholder, thumb_box):
    def on_pixbuf(pixbuf):
        if pixbuf and placeholder.get_visible():
            placeholder.set_visible(False)
            pic = Gtk.Picture.new_for_pixbuf(pixbuf)
            pic.set_size_request(THUMBNAIL_SIZE, THUMBNAIL_SIZE)
            pic.add_css_class('rounded-rect')
            thumb_box.append(pic)

    def fetch():
        try:
            data = urllib.request.urlopen(url, timeout=10).read()
            GLib.idle_add(_process_thumbnail_data, data, on_pixbuf)
        except Exception:
            pass

    threading.Thread(target=fetch, daemon=True).start()


def _process_thumbnail_data(data, callback):
    try:
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        pixbuf = loader.get_pixbuf()
        scaled = pixbuf.scale_simple(
            THUMBNAIL_SIZE, THUMBNAIL_SIZE, GdkPixbuf.InterpType.BILINEAR)
        callback(scaled)
    except Exception:
        pass
    return False
