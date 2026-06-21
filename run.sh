#!/usr/bin/env bash
cd "$(dirname "$0")/src"
export PYTHONPATH="$PWD:$PYTHONPATH"
exec python3 -c "
import os, sys
sys.path.insert(0, os.getcwd())
# Symlink so 'video_downloader' package resolves to current dir
if not os.path.islink('video_downloader'):
    os.symlink(os.getcwd(), 'video_downloader')
import gi
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gio
import video_downloader.main as m
m.main('0.0.0')
"
