#!/usr/bin/env python3
"""
GTK3 AyatanaAppIndicator — envoie des commandes DBus à la fenêtre GTK4.
Lancer après gtk4_window.py : python3 gtk3_indicator.py
"""

import os
import gi

gi.require_version("Gtk", "3.0")
try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator3
    INDICATOR_ID = "AyatanaAppIndicator3"
except ValueError:
    gi.require_version("AppIndicator3", "0.1")
    from gi.repository import AppIndicator3
    INDICATOR_ID = "AppIndicator3"

from gi.repository import Gtk, Gio, GLib

# ─────────────────────────────────────────────────────────────────────
DBUS_PATH = "/org/gy/Pyctorama"
DBUS_IFACE = DBUS_NAME = APP_ID = "org.gy.Pyctorama"
# ─────────────────────────────────────────────────────────────────────

# ── Icône ─────────────────────────────────────────────────────────────────────
#
# Sous Ubuntu/Wayland avec ubuntu-appindicators@ubuntu.com, la méthode
# new_with_path() est ignorée. Il faut :
#   1. Copier l'icône dans un répertoire standard XDG (ex: ~/.local/share/icons)
#      et rafraichir avec : sudo update-icon-caches ~/.local/share/icons/*
#   2. Utiliser new() avec juste le nom (sans extension)
#
# L'icone ne doit pas avoir de tiret bas. Uniquement tiret haut.
ICON_NAME = "gy-PyctoramaIndicator"
ICON_DIR = os.path.expanduser("~/.local/share/icons/hicolor/22x22/apps")
ICON_FILE = os.path.join(ICON_DIR, f"{ICON_NAME}.png")


def install_icon():
    """Installe l'icône dans ~/.local/share/icons/hicolor/22x22/apps/"""
    os.makedirs(ICON_DIR, exist_ok=True)

    if os.path.exists(ICON_FILE):
        print(f"[indicator] Icône déjà présente : {ICON_FILE}")
        return

    try:
        import cairo
        SIZE = 22
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, SIZE, SIZE)
        ctx = cairo.Context(surface)

        ctx.set_source_rgba(0, 0, 0, 0)
        ctx.paint()

        ctx.arc(SIZE / 2, SIZE / 2, SIZE / 2 - 1, 0, 2 * 3.14159265)
        ctx.set_source_rgb(0.15, 0.75, 0.3)
        ctx.fill_preserve()
        ctx.set_source_rgb(0.05, 0.45, 0.1)
        ctx.set_line_width(1.5)
        ctx.stroke()

        ctx.set_source_rgb(1, 1, 1)
        ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(13)
        ext = ctx.text_extents("H")
        ctx.move_to(
            (SIZE - ext.width) / 2 - ext.x_bearing,
            (SIZE + ext.height) / 2 - ext.y_bearing - ext.height,
        )
        ctx.show_text("H")

        surface.write_to_png(ICON_FILE)

    except ImportError:
        from gi.repository import GdkPixbuf
        pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 22, 22)
        pb.fill(0x26BF47FF)
        pb.savev(ICON_FILE, "png", [], [])

    # Mettre à jour le cache d'icônes
    os.system("gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor 2>/dev/null || true")
    print(f"[indicator] Icône installée : {ICON_FILE}")


# ── DBus helper ───────────────────────────────────────────────────────────────

def call_dbus(method: str):
    try:
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        conn.call_sync(
            DBUS_NAME, DBUS_PATH, DBUS_IFACE,
            method, None, None,
            Gio.DBusCallFlags.NONE, 5000, None,
        )
    except GLib.Error as e:
        dialog = Gtk.MessageDialog(
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=f"DBus error : {e.message}\n\nLa fenêtre GTK4 est-elle lancée ?",
        )
        dialog.run()
        dialog.destroy()


# ── Menu ──────────────────────────────────────────────────────────────────────

def on_toggle_fullscreen(_item):
    call_dbus("ToggleFullscreen")


def on_toggle_ecomode(_item):
    call_dbus("ToggleEcomode")


def on_show_options(_item):
    call_dbus("ShowOptions")


def on_say_hello(_item):
    call_dbus("SayHello")    
    
    
def on_quit(_item):
    call_dbus("Quit")
    Gtk.main_quit()


def build_menu() -> Gtk.Menu:
    menu = Gtk.Menu()
 
    item_titre = Gtk.MenuItem(label="--- Menu Pyctorama ---")
    item_titre.set_sensitive(False) 
    menu.append(item_titre)
    menu.append(Gtk.SeparatorMenuItem())
    
    item_fullscreen = Gtk.MenuItem(label="Bascule Plein Ecran (F11)")
    item_fullscreen.connect("activate", on_toggle_fullscreen)
    menu.append(item_fullscreen)
    
    item_ecomode = Gtk.MenuItem(label="Bascule Mode Eco (F12)")
    item_ecomode.connect("activate", on_toggle_ecomode)
    menu.append(item_ecomode)

    menu.append(Gtk.SeparatorMenuItem())
    
    item_options = Gtk.MenuItem(label="Affiche Options")
    item_options.connect("activate", on_show_options)
    menu.append(item_options)

    menu.append(Gtk.SeparatorMenuItem())
        
    item_hello = Gtk.MenuItem(label="Say Hello")
    item_hello.connect("activate", on_say_hello)
    menu.append(item_hello)
    
    item_quit = Gtk.MenuItem(label="Quit")
    item_quit.connect("activate", on_quit)
    menu.append(item_quit)

    menu.show_all()
    return menu


# ── Indicator ─────────────────────────────────────────────────────────────────

def build_indicator():
    # Utilise new() avec le nom d'icône — Ubuntu résout via le cache hicolor
    indicator = AppIndicator3.Indicator.new(
        "hello-indicator",
        ICON_NAME,
        AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
    )
    indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
    indicator.set_title("Hello Indicator")
    indicator.set_menu(build_menu())
    return indicator


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    install_icon()
    ind = build_indicator()
    print(f"[indicator] Démarré avec {INDICATOR_ID}.")
    print(f"[indicator] Icône attendue : {ICON_FILE}")
    Gtk.main()


if __name__ == "__main__":
    main()

