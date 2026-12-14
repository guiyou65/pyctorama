#!/usr/bin/env python3
"""
Diaporama Adwaita/GTK4 - Application de diaporama d'images avec métadonnées, pilotable par un indicateur dans le systray
Compatible Wayland / Ubuntu
Créé par Claude.ai et Mistral.ai et TLG

V2 avec prise en compte d'une liste de mots-clef pour une sélection d'images à afficher
Version sans emoji (mais avec codes hexa)pour l'affichage des metadonnées pour éviter le plantage de Thonny

Usage:
    ./gy_pyctorama.py                # Lancement normal
    ./gy_pyctorama.py --autorun      # Lancement auto en plein écran + lecture
    ./gy_pyctorama.py --debug        # Active les messages de debug
    ./gy_pyctorama.py --fullscreen   # Démarre plein écran sur l'écran annexe (s'il existe)
    ./gy_pyctorama.py --ecomode      # Démarre en mode économiseur
    ./gy_pyctorama.py --ecolock      # Verrouille l'écran à la reprise de l'activité de l'économiseur
    ./gy_pyctorama.py --numview      # Affiche le numéro d'index des images
    
    Arrêt par le bouton fermer (X) de la fenêtre principale ou l'option Quitter de l'indicateur.
    (Arrêt forcé par pkill -f "gy_pyctorama") 
    
    L'application lance automatiquement le script de l'indicateur gy_pyctoramaIndicator.py qui doit se trouver dans le même répertoire que le script principal

>>>  Ce fichier est renomé main.py dans le répertoire du package python  <<<
"""
import sys
import os
import gi
import random
import json
import argparse
from PIL import Image, ImageOps
from PIL.ExifTags import TAGS

gi.require_version("Gtk", "4.0")
gi.require_version('Adw', '1')
from gi.repository import Gtk, Gdk, Gio, Pango, GLib, Adw

import re
from pathlib import Path
import tempfile
from datetime import datetime
import subprocess

# ──  Variables globales  ──────────────────────────────────────────────────────────
DEBUG_MODE = False
HELP_MESSAGE = """
        Usage des touches du clavier : \n       
        F1                Ce message.
        F10               Iconifie la fenêtre.
        F11               Bascule Plein écran.
        F12               Bascule Ecomode.
        Barre d'espace    Bascule Pause/Lecture.
        <- et ->          Image précédente/suivante.
        Esc               Quitter.
 """
# ── Indicator specification ──────────────────────────────────────────────────────────
DBUS_PATH = "/org/gy/Pyctorama"
DBUS_IFACE = DBUS_NAME = APP_ID = "org.gy.Pyctorama"
INDIC_NAME = "gy_pyctoramaIndicator.py"

# gy_pyctoramaIndicator.py doit être dans le même répertoire que ce script
INDICATOR_SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    INDIC_NAME
)
# Mettre en interface name la valeur de DBUS_NAME
INTROSPECTION_XML = """
<node>
  <interface name='org.gy.Pyctorama'>
    <method name='ToggleFullscreen'/>
    <method name='ToggleEcomode'/>
    <method name='ShowOptions'/>
    <method name='SayHello'/>
    <method name='Quit'/>
  </interface>
</node>
"""

# ────────────────────────────────────────────────────────────

def debug_print(*args, **kwargs):
    """Affiche un message uniquement si le mode debug est activé"""
    if DEBUG_MODE:
        print(*args, **kwargs)


def get_idle_seconds():
    """
    Récupère le temps d'inactivité en secondes via gnome-session
    Retourne None en cas d'erreur
    """
    try:
        # Utilise gdbus pour interroger org.gnome.Mutter.IdleMonitor
        result = subprocess.run([
            'gdbus', 'call', '--session',
            '--dest', 'org.gnome.Mutter.IdleMonitor',
            '--object-path', '/org/gnome/Mutter/IdleMonitor/Core',
            '--method', 'org.gnome.Mutter.IdleMonitor.GetIdletime'
        ], capture_output=True, text=True, timeout=2)
        
        if result.returncode == 0:
            # La sortie est au format: (uint64 123456,)
            output = result.stdout.strip()
            # Extrait le nombre entre parenthèses
            idle_s = int(output.split('(')[1].split(',')[0].replace('uint64', '').strip())/1000
            return idle_s
        else:
            return None
            
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, ValueError, IndexError) as e:
        debug_print(f"Erreur lors de la récupération du temps idle: {e}", file=sys.stderr)
        return None


def SysMessage(text_list):
    debug_print(f"SysMessage: {text_list}")
    subprocess.run(text_list)


def InfoMessage(parent_window, Titre, Message, on_close=None):
    debug_print(f"InfoMessage : {Titre}\n{Message}")
    dialog = Gtk.AlertDialog()
    dialog.set_message(Titre)
    dialog.set_detail(Message)
    dialog.set_buttons(["OK"])

    def _on_response(dlg, result):
        try:
            dlg.choose_finish(result)
        except GLib.Error:
            pass  # boîte fermée (Échap) ou annulée
        if on_close:
            on_close()

    dialog.choose(parent_window, None, _on_response)
    
def vers_liste(texte):
    if not texte or not texte.strip():
        return []
    return [mot.strip() for mot in texte.split(",") if mot.strip()]

def vers_texte(liste):
    if not liste:
        return ""
    return ", ".join(str(x) for x in liste if x not in (None, ""))

def contient_tout(a, b):
    return {x.casefold() for x in a}.issubset(x.casefold() for x in b)

class ImageMetadata:
    """Extraction des métadonnées d'image"""
    @staticmethod
    def get_exif_data(image_path):
        """Extrait les données EXIF d'une image"""
        metadata = {
            "date": None,
            "comment": None,
            "tags": [],
            "orientation": 1,
        }
        
        try:
            image = Image.open(image_path)
            exif_data = image._getexif()
            
            if exif_data:
                #debug_print(f"\n=== Métadonnées pour {image_path} ===")
                for tag_id, value in exif_data.items():
                    tag = TAGS.get(tag_id, tag_id)
                    #debug_print(f"Valeur du tag : {tag} = {value}")
                    # Date de prise de vue
                    if tag in ("DateTime", "DateTimeOriginal", "DateTimeDigitized"):
                        if not metadata["date"]:
                            try:
                                metadata["date"] = datetime.strptime(
                                    value, "%Y:%m:%d %H:%M:%S"
                                ).strftime("%d/%m/%Y %H:%M")
                            except:
                                metadata["date"] = value
                    # Orientation de l'image
                    elif tag == "Orientation":
                        metadata["orientation"] = value
                        #debug_print(f"  ✓ Orientation trouvé: {value}\n")
                    # Commentaire
                    elif tag in ("ImageDescription", "UserComment", "XPComment"):
                        if value:
                            comment_text = None
                            if isinstance(value, bytes):
                                try:
                                    if len(value) > 8 and tag == "UserComment":
                                        header = value[:8]
                                        if header == b'ASCII\x00\x00\x00':
                                            comment_text = value[8:].decode('ascii', errors='ignore').strip('\x00 ')
                                        elif header == b'UNICODE\x00':
                                            comment_text = value[8:].decode('utf-16le', errors='ignore').strip('\x00 ')
                                        else:
                                            comment_text = value[8:].decode('utf-8', errors='ignore').strip('\x00 ')
                                    else:
                                        for encoding in ['utf-8', 'utf-16le', 'ascii', 'latin-1']:
                                            try:
                                                comment_text = value.decode(encoding, errors='ignore').strip('\x00 ')
                                                if comment_text:
                                                    break
                                            except:
                                                continue
                                except Exception as e:
                                    debug_print(f"  Erreur décodage: {e}")
                            elif isinstance(value, str):
                                comment_text = value.strip()
                            
                            if comment_text and not metadata["comment"]:
                                metadata["comment"] = comment_text
                                #debug_print(f"  ✓ Commentaire trouvé: {comment_text}\n")
                    
                    # Tags
                    elif tag in ("Keywords", "XPKeywords", "XPSubject", "Subject"):
                        if value and not metadata["tags"]:
                            tags_list = []
                            if isinstance(value, bytes):
                                try:
                                    decoded = value.decode('utf-16le', errors='ignore').strip('\x00 ')
                                    if decoded:
                                        for sep in [';', ',']:
                                            if sep in decoded:
                                                tags_list = [t.strip() for t in decoded.split(sep) if t.strip()]
                                                break
                                        if not tags_list and decoded:
                                            tags_list = [decoded]
                                except:
                                    pass
                            elif isinstance(value, (list, tuple)):
                                tags_list = [str(t).strip() for t in value if str(t).strip()]
                            elif isinstance(value, str):
                                for sep in [';', ',']:
                                    if sep in value:
                                        tags_list = [t.strip() for t in value.split(sep) if t.strip()]
                                        break
                                if not tags_list:
                                    tags_list = [value.strip()]
                            
                            if tags_list:
                                metadata["tags"] = tags_list
                                #debug_print(f"  ✓ Tags trouvés: {tags_list}\n")
            
            # Parser XMP
            if hasattr(image, 'info') and 'xmp' in image.info and not metadata["tags"]:
                xmp_data = image.info['xmp']
                if isinstance(xmp_data, bytes):
                    xmp_str = xmp_data.decode('utf-8', errors='ignore')
                else:
                    xmp_str = str(xmp_data)      
                    
              #debug_print(f"  XMP présent, taille: {len(xmp_str)} bytes\n")

                subject_pattern = r'<dc:subject>.*?<rdf:Bag>(.*?)</rdf:Bag>.*?</dc:subject>'
                subject_match = re.search(subject_pattern, xmp_str, re.DOTALL)
                if subject_match:
                    li_pattern = r'<rdf:li>(.*?)</rdf:li>'
                    tags_found = re.findall(li_pattern, subject_match.group(1))
                    if tags_found:
                        metadata["tags"] = [t.strip() for t in tags_found if t.strip()]
                        #debug_print(f"  ✓ Tags XMP trouvés: {metadata['tags']}\n")
                
        except Exception as e:
            debug_print(f"Erreur lecture EXIF pour {image_path}: {e}")
        
        #debug_print(f"\nMétadonnées trouvées: {metadata}\n")
        return metadata

    @staticmethod
    def correct_orientation(image_path,orientation, temp_dir):
        """Corrige l'orientation de l'image en fonction des métadonnées EXIF."""
        if orientation < 2:
            return image_path
        
        try:
            with Image.open(image_path) as img:
                if orientation == 2:
                    img = ImageOps.mirror(img)
                elif orientation == 3:
                    img = img.rotate(180, expand=True)
                elif orientation == 4:
                    img = ImageOps.mirror(img.rotate(180, expand=True))
                elif orientation == 5:
                    img = ImageOps.mirror(img.rotate(-90, expand=True))
                elif orientation == 6:
                    img = img.rotate(-90, expand=True)
                elif orientation == 7:
                    img = ImageOps.mirror(img.rotate(90, expand=True))
                elif orientation == 8:
                    img = img.rotate(90, expand=True)

                # Sauvegarder l'image corrigée dans un fichier temporaire
                image_name = os.path.basename(image_path)
                corrected_path = os.path.join(temp_dir, image_name)
                img.save(corrected_path)
                #debug_print(f"Image redressée : {corrected_path}")
                return corrected_path
            
        except Exception as e:
            debug_print(f"Type d'erreur : {type(e)}")
            debug_print(f"Erreur lors de la correction de l'orientation : {e}")
            return image_path


class OptionsDialog(Gtk.Window):
    def __init__(self, parent, current_directory, current_duration, show_metadata, shuffle_images, keywords_list, ecomode_delay):
        super().__init__(title="Options", transient_for=parent, modal=True)
        self.set_default_size(400, 250)
        # Forcer le thème sombre
        style_manager = Adw.StyleManager.get_default()
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        # Appliquer le style CSS
        self.add_css_class("options-dialog")

        # Conteneur principal
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.set_margin_top(10)
        self.box.set_margin_bottom(10)
        self.box.set_margin_start(10)
        self.box.set_margin_end(10)
        self.set_child(self.box)

        # Sélection du répertoire
        self.directory_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.box.append(self.directory_box)

        self.directory_label = Gtk.Label(label="Répertoire :")
        self.directory_box.append(self.directory_label)

        self.directory_entry = Gtk.Entry(text=current_directory)
        self.directory_entry.set_hexpand(True)
        self.directory_box.append(self.directory_entry)

        self.directory_button = Gtk.Button(label="Parcourir")
        self.directory_button.connect("clicked", self.on_directory_button_clicked)
        self.directory_box.append(self.directory_button)

        # Durée d'affichage
        self.duration_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.box.append(self.duration_box)

        self.duration_label = Gtk.Label(label="Durée affichage (secondes) :")
        self.duration_box.append(self.duration_label)

        adjustment = Gtk.Adjustment(value=current_duration, lower=1, upper=60, step_increment=1, page_increment=10)
        self.duration_spin = Gtk.SpinButton()
        self.duration_spin.set_adjustment(adjustment)
        self.duration_box.append(self.duration_spin)

        # Affichage des métadonnées
        self.metadata_check = Gtk.CheckButton(label="Afficher les métadonnées")
        self.metadata_check.set_active(show_metadata)
        self.box.append(self.metadata_check)

        # Affichage aléatoire
        self.shuffle_check = Gtk.CheckButton(label="Affichage aléatoire")
        self.shuffle_check.set_active(shuffle_images)
        self.box.append(self.shuffle_check)
        
        # Sélection de Mots-Clef
        self.keywords_label = Gtk.Label(label="Sélection de mots-clef séparés par des virgules :")
        self.box.append(self.keywords_label)
        self.keywords_box = Gtk.Entry()
        self.keywords_box.set_text(vers_texte(keywords_list))
        self.keywords_box.set_size_request(100, -1)
        self.box.append(self.keywords_box)
        
        # Délai avant déclenchement de l'ecomode
        self.delay_label = Gtk.Label(label="Durée avant ecomode (secondes) :")
        self.box.append(self.delay_label)
        self.delay_box = Gtk.Entry()
        self.delay_box.set_text(str(ecomode_delay))
        self.delay_box.set_size_request(100, -1)
        self.box.append(self.delay_box)
        self.delay_box.connect("insert-text",self.on_insert_text)

        # Boutons de validation
        self.ok_button = Gtk.Button(label="OK")
        self.ok_button.connect("clicked", self.on_ok_clicked)
        self.box.append(self.ok_button)
        self.result = None
        
        
    def on_insert_text(self, entry, text, length, position):
        """Filtre pour n'accepter que les chiffres, le point et le signe moins"""
        # Autoriser uniquement : chiffres, point décimal, et signe moins
        if not all(c.isdigit() or c in '.-' for c in text):
            entry.stop_emission_by_name("insert-text")
            return
        # Empêcher plusieurs points ou signes moins
        current_text = entry.get_text()
        if ('.' in text and '.' in current_text) or \
           ('-' in text and ('-' in current_text or position.value != 0)):
            entry.stop_emission_by_name("insert-text")
    
    
    def on_directory_button_clicked(self, button):
        """Ouvre le sélecteur de dossier"""
        dialog = Gtk.FileDialog()
        dialog.set_title("Choisir un répertoire")
        
        current_path = self.directory_entry.get_text()
        if current_path and os.path.exists(current_path):
            initial_folder = Gio.File.new_for_path(current_path)
            dialog.set_initial_folder(initial_folder)
        
        dialog.select_folder(self, None, self.on_directory_dialog_response, None)
        
        
    def on_directory_dialog_response(self, dialog, result, user_data):
        """Callback de sélection de dossier"""
        try:
            folder = dialog.select_folder_finish(result)
            if folder:
                path = folder.get_path()
                self.directory_entry.set_text(path)
        except Exception as e:
            if "dismissed" not in str(e).lower():
                debug_print(f"Erreur sélection dossier: {e}")


    def on_ok_clicked(self, button):
        self.result = {
            "directory": self.directory_entry.get_text(),
            "duration": max(3,self.duration_spin.get_value()),
            "show_metadata": self.metadata_check.get_active(),
            "shuffle_images": self.shuffle_check.get_active(),
            "keywords_list": vers_liste(self.keywords_box.get_text()),
            "ecomode_delay": max(15,float(self.delay_box.get_text()))
        }
        debug_print(f"Liste des options : {self.result}")
        self.close()


class DiaporamaWindow(Adw.ApplicationWindow):
    def __init__(self, application, *args, **kwargs):
        super().__init__(application=application, *args, **kwargs)
        self.set_title("===  Pyctorama  ===")
        self.set_default_size(800, 600)
        # Stocker l'application pour y accéder plus tard
        self.app = application
        opts = application.options
        # Forcer le thème sombre
        style_manager = Adw.StyleManager.get_default()
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        # Image courante
        self.current_image = ""
        self.current_index = 0
        self.move = 1
        # Liste des images
        self.image_paths = []
        self.nb_images = 0
        # Variables du diaporama
        self.timer = None
        self.is_playing = False
        self.is_minimized = False
        self.was_playing = False
        # Variables ecomode
        self.is_ecomode_timer = None
        self.is_ecomode = False
        # vérification de l'activité toutes les 5 secondes
        self.is_ecomode_tak = 2
        self.last_idle_time = 9999 

        # Nom du script déduit du nom de l'application'
        self.app_id = self.get_application().get_application_id()
        app_part = self.app_id.split(".")
        self.script_name = app_part[1] + "_" + app_part[2]
        self.script_name = self.script_name.lower()
         
        # Chemin du fichier de configuration et création du dossier si nécessaire
        self.config_dir = Path.home() / ".config" / self.script_name 
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_name = self.script_name + ".json"
        self.config_path = os.path.join(self.config_dir, self.config_name)

        # Répertoire de travail temporaire
        self.temp_dir = tempfile.TemporaryDirectory(prefix="gy_")
        debug_print(f"Répertoire de temporaire de travail : {self.temp_dir}")

        # Chargement des variables de configuration
        self.load_config()
         
        # Arguments --autorun et --fullscreen et --ecolock et --numview
        self.autorun = opts.autorun
        self.start_fullscreen = opts.fullscreen
        self.go_ecomode = opts.ecomode
        self.ecolock = opts.ecolock
        self.numview = opts.numview
                
        # Installer les fenêtres
        self.setup_wins()
        
        # Charger les images depuis le répertoire et afficher la première
        self.load_images(self.config["image_directory"])
        
        # Afficher ou masquer les métadonnées selon la config
        self.metadata_box.set_visible(self.config["show_metadata"])
        # Afficher numéro d'index si demandé
        self.num_box.set_visible(self.numview)
            

        # Passer en plein écran si demandé
        if self.start_fullscreen:
            self.fullscreen()
            self.toolbar.set_visible(False)
            self.headerbar.set_visible(False)

        # Démarrage du mode eco si demandé en argument
        if self.go_ecomode:
            self.start_ecomode()

        # Démarrer automatiquement si activé
        if self.autorun:
            self.start_slideshow()
 
        # Gestion des événements clavier
        self.key_controller = Gtk.EventControllerKey()
        self.key_controller.connect("key-pressed", self.on_key_press)
        self.add_controller(self.key_controller)

        # Gestion de la demandes de fermeture de la fenêtre
        self.connect("close-request", self.on_close_request)
        

             

    def setup_wins(self):
    # mise en place des fenêtres
        # Charger le CSS
        css_provider = Gtk.CssProvider()
        #css_provider.load_from_path(DIAPORAMA_CSS_FILE)
        css_provider.load_from_string("""
            window {
            /* Pas de couleur de fond pour utiliser le thème par défaut */
            }

            /* Style du bandeau supérieur */
            .toolbar {
                padding: 2px;
                border-bottom: 1px solid;
                border-color: #222;
            }

            /* Style des boutons du bandeau */
            .button {
                border-radius: 5px;
                padding: 2px 2px;
                font-size: 14px;
            }
            /* recopie de slideshow */
            button.slideshow-btn {
                min-height: 29px;
                min-width: 60px;
                padding: 6px 13px;
                margin: 0 2px;
                background-image: linear-gradient(to bottom, #4a4a4a, #3d3d3d);
                color: #e0e0e0;
                border: 1px solid #505050;
                border-radius: 6px;
                font-size: 16px;
                font-weight: bold;
            }

            button.slideshow-btn:hover {
                background-image: linear-gradient(to bottom, #5a5a5a, #4d4d4d);
                border-color: #606060;
                color: #ffffff;
            }

            button.slideshow-btn:active {
                background-image: linear-gradient(to bottom, #2a2a2a, #2d2d2d);
                border-color: #404040;
            }
            button.play-button {
                background-image: linear-gradient(to bottom, #0077ee, #0066cc);
                border-color: #0052a3;
                color: #ffffff;
            }
            
            button.play-button:hover {
                background-image: linear-gradient(to bottom, #1188ff, #0077ee);
                border-color: #0066cc;
            }
            
            button.play-button:active {
                background-image: linear-gradient(to bottom, #0052a3, #004080);
            }
            

            /* Style de l'image */
            picture {
                border: 1px solid;
                border-color: #222;
                background-color: #222;    
            }
            
            /* Style de l'encadré des numéros d'index */
            .num-box {
                background-color: rgba(0, 0, 0, 0.35);
                padding: 2px;
                border-radius: 5px;
                border: 1px solid;
                border-color: white;
            }

            /* Style de l'encadré des métadonnées */
            .metadata-box {
                background-color: rgba(0, 0, 0, 0.35);
                padding: 10px;
                border-radius: 15px;
                border: 1px solid;
                border-color: yellow;
            }

            /* Style des labels des métadonnées */
            .metadata-label {
                font-size: 16px;
                font-weight: 300;
                margin-left: 0;
                margin-right: 0;
                color: yellow;
            }

            /* Styles spécifiques pour la fenêtre d'options */
            .options-dialog {
                /* Pas de couleur de fond pour utiliser le thème par défaut */
            }

            /* Styles des éléments dans la fenêtre d'options */
            .options-dialog label {
                font-size: 14px;
                margin-left: 5px;
            }

            .options-dialog entry {
                border-radius: 3px;
                padding: 2px;
            }

            .options-dialog spinbutton {
                border-radius: 3px;
                padding: 2px;
            }

            .options-dialog checkbutton {
                font-size: 14px;
                margin-left: 5px;
            }

            .options-dialog button {
                border-radius: 5px;
                padding: 2px 2px;
                font-size: 14px;
                margin-top: 5px;
            }
        """)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        ) 
        # Widget principal
        self.main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        # IMPORTANT : Ajouter le HeaderBar
        self.headerbar = Adw.HeaderBar()
        self.headerbar.set_title_widget(Gtk.Label(label=">> Diaporama et Passe-Temps Photographique <<"))
        self.main_box.append(self.headerbar)
        
        # Bannière créée une seule fois, masquée par défaut
        self.banner = Adw.Banner()
        self.banner.set_button_label("⚙ Options")
        self.banner.connect("button-clicked", self.on_banner_button_clicked)
        self.main_box.append(self.banner)
        
        # ToastOverlay - élément clé pour afficher les toasts
        self.toast_overlay = Adw.ToastOverlay()
        self.toast_overlay.set_child(self.main_box)
        self.set_content(self.toast_overlay)        
        
        # Bandeau des boutons
        self.toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.toolbar.add_css_class("toolbar")
        self.main_box.append(self.toolbar)

        # Bouton Précédent
        self.prev_button = Gtk.Button(label="◀ Précédent")
        self.prev_button.connect("clicked", self.prev_image)
        self.prev_button.add_css_class("slideshow-btn")
        self.toolbar.append(self.prev_button)

        # Bouton Départ/Pause
        self.play_button = Gtk.Button(label="▶ Départ")
        self.play_button.connect("clicked", self.toggle_play_pause)
        self.play_button.add_css_class("play-button")
        self.toolbar.append(self.play_button)

        # Bouton Suivant
        self.next_button = Gtk.Button(label="Suivant ▶")
        self.next_button.connect("clicked", self.next_image)
        self.next_button.add_css_class("slideshow-btn")
        self.toolbar.append(self.next_button)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        self.toolbar.append(spacer)
        
        # Bouton Options
        self.options_button = Gtk.Button(label="⚙ Options")
        self.options_button.connect("clicked", self.on_options_clicked)
        self.options_button.add_css_class("slideshow-btn")
        self.toolbar.append(self.options_button)
        
        # Conteneur pour l'image avec superposition
        self.overlay = Gtk.Overlay()
        self.overlay.set_hexpand(True)
        self.overlay.set_vexpand(True)
        self.main_box.append(self.overlay)

        # Image affichée
        self.image = Gtk.Picture()
        self.image.set_hexpand(True)
        self.image.set_vexpand(True)
        self.overlay.set_child(self.image)

        # Encadré pour le numéro d'index (superposé)
        self.num_box = Gtk.Box()
        self.num_box.add_css_class("num-box")
        self.num_box.set_halign(Gtk.Align.END)
        self.num_box.set_valign(Gtk.Align.END)
        self.num_box.set_margin_end(10)
        self.num_box.set_margin_top(10)
        self.num_box.set_margin_bottom(10)
        self.overlay.add_overlay(self.num_box)
        self.num_label = Gtk.Label(label="0/0")
        self.num_box.append(self.num_label)

        # Encadré pour les métadonnées (superposé)
        self.metadata_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.metadata_box.add_css_class("metadata-box")
        self.metadata_box.set_halign(Gtk.Align.START)
        self.metadata_box.set_valign(Gtk.Align.END)
        self.metadata_box.set_margin_start(10)
        self.metadata_box.set_margin_bottom(10)
        self.overlay.add_overlay(self.metadata_box)

        # Libellés pour les métadonnées
        self.metadata_labels = {
            "Filename": Gtk.Label(label="\U0001F4C4 ", halign=Gtk.Align.START),
            "DateTimeOriginal": Gtk.Label(label="\U0001F4C5  ", halign=Gtk.Align.START),
            "UserComment": Gtk.Label(label="\U0001F4AC  ", halign=Gtk.Align.START),
            "Keywords": Gtk.Label(label="\U0001F3F7  ", halign=Gtk.Align.START),
        }
        for label in self.metadata_labels.values():
            label.add_css_class("metadata-label")
            label.set_wrap(True)
            label.set_wrap_mode(Pango.WrapMode.WORD)
            label.set_max_width_chars(60)
            self.metadata_box.append(label)
   

    def load_config(self):
        """Charge la configuration depuis diaporama.json."""
        config = {
            "image_directory": str(Path.home() / "Images"),
            "display_duration": 10,
            "show_metadata": True,
            "shuffle_images": False,
            "last_image_path": None,
            "keywords_list": [],
            "ecomode_delay": 180
        }
        # Si le fichier existe, le charger
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r") as f:
                    loaded_config = json.load(f)
                    config.update(loaded_config)
            except Exception as e:
                debug_print(f"Erreur lors du chargement de la configuration : {e}")
        self.config = config


    def save_config(self):
        """Sauvegarde la configuration dans diaporama.json."""
        self.config["last_image_path"] = self.current_image if self.image_paths else None
        try:
            debug_print(f"\n>>>Fichier de sauvegarde de la conf : {self.config_path}")
            with open(self.config_path, "w") as f:
                json.dump(self.config, f, indent=4)
        except Exception as e:
            debug_print(f"Erreur lors de la sauvegarde de la configuration : {e}")
            
        debug_print(f"Nouvelle conf : {self.config}")


    def on_close_request(self, window):
        SysMessage(['notify-send', f"{self.script_name}", "\n⚠️ Arrêt de l'application"])
        """Arrête proprement l'application lors de la fermeture de la fenêtre."""
        debug_print("Arrêt de l'application par Fermeture de la fenêtre ou par Esc")
        self.stop_slideshow()
        self.stop_ecomode()
        # Sauve la dernière image affichée
        self.save_config()
        #debug_print(f">>> Dernière image affichée : {self.current_image}")

        # Nettoyer le répertoire temporaires
        self.temp_dir.cleanup()
        # Fermer l'indicateur
        Gtk.Application.get_default()._stop_indicator()
        # Quitter l'application
        Gtk.Application.get_default().quit()
        return True


    def on_options_clicked(self, button):
        dialog = OptionsDialog(
            self,
            self.config["image_directory"],
            self.config["display_duration"],
            self.config["show_metadata"],
            self.config["shuffle_images"],
            self.config["keywords_list"],
            self.config["ecomode_delay"]
        )
        dialog.connect("close-request", self.on_options_dialog_closed)
        dialog.present()
        

    def on_options_dialog_closed(self, dialog):
        if hasattr(dialog, "result") and dialog.result:
            result = dialog.result
            self.config["image_directory"] = result["directory"]
            self.config["display_duration"] = result["duration"]
            self.config["show_metadata"] = result["show_metadata"]
            self.config["shuffle_images"] = result["shuffle_images"]
            self.config["keywords_list"] = result["keywords_list"]
            self.config["ecomode_delay"] = result["ecomode_delay"]
            # Sauvegarder la configuration
            self.save_config()
            # Afficher ou Retirer les métadonnées suivant choix
            self.metadata_box.set_visible(self.config["show_metadata"])
            # Recharger les images
            self.load_images(self.config["image_directory"])
            

    def load_images(self, directory):
        """Charge récursivement toutes les images d'un répertoire."""
        if not os.path.isdir(directory):
            debug_print(f"Le répertoire {directory} n'existe pas.")
            return
        self.image_paths = []
        for root, _, files in os.walk(directory):
            for file in files:
                if file.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    self.image_paths.append(os.path.join(root, file))
        # Mélanger les images si l'option est activée
        if self.config["shuffle_images"]:
            random.shuffle(self.image_paths)
        else:
            self.image_paths = sorted(set(self.image_paths))
        # Mémoriser le nombre d'images de la liste
        self.nb_images = len(self.image_paths)
        #
        #Sélectionner la première image de la liste  ou la dernière image sauvegardée
        #
        self.current_index = 0
        if self.image_paths:
            if self.config["last_image_path"] in self.image_paths:
                self.current_image = self.config["last_image_path"]
                self.current_index = self.image_paths.index(self.config["last_image_path"])
                debug_print(f"Reprise à l'image: {self.current_image} (Image index {self.current_index})")
        
        #Affiche l'image de départ
        self.show_image()                  


  
    def show_image(self):
        """Affiche l'image à l'index donné et ses métadonnées."""
        index = 0
        while 0 <= index < self.nb_images:
            self.current_image = self.image_paths[self.current_index]
            debug_print(f"\n>>>>>> Image index : {self.current_index}/{len(self.image_paths)} \t\t {self.current_image} <<<<<<")
            # Extraire les métadonnées EXIF    
            metadata = ImageMetadata.get_exif_data(self.current_image)
            # Vérifier si l'image contient les keywords recherchés
            if contient_tout(self.config["keywords_list"],metadata["tags"]):
                self.banner.set_revealed(False)
                debug_print(f"\t*** Les keywords {self.config["keywords_list"]} sont dans les tags {metadata["tags"]} - index = {index}")
                # Corriger l'orientation de l'image si necessaire
                corrected_path = ImageMetadata.correct_orientation(self.current_image,metadata["orientation"], self.temp_dir.name)            
                # Changer l'image affichée
                self.image.set_filename(corrected_path)               
                # Sauvegarder la configuration toutes les 10 images affichées
                # la dernière image sera sauvegardée à la fermeture propre de l'appli
                index = 0
                if (self.current_index % 10) == 0:
                    self.save_config()
                # Mettre à jour les libellés
                self.update_labels(metadata)
                # Sortir de la fonction
                return
            else:
                # passer à l'image suivante
                self.current_index = (self.current_index + self.move) % len(self.image_paths)
                index = index + 1
                debug_print(f"\t/!\\ Les keywords {self.config["keywords_list"]} ne sont pas dans les tags {metadata["tags"]} - index = {index}")
        # Continuer la boucle while
        self.toolbar.set_visible(False)
        self.show_simple_banner("Les mots-clef recherchés ne sont pas présents dans les images de la liste. \nRevoir les Options")
        
                  
 
 
    # Mettre à jour les libellés
    def update_labels(self,metadata):
        self.num_label.set_label(f"{self.current_index}/{len(self.image_paths)}")
    
        fnbase = os.path.basename(self.current_image)
        self.metadata_labels["Filename"].set_label(f"\U0001F4C4 {fnbase}")
        
        if metadata["date"]:
            self.metadata_labels["DateTimeOriginal"].set_label(f"\U0001F4C5 {metadata['date']}")
        else:
            self.metadata_labels["DateTimeOriginal"].set_label("\U0001F4C5")
        if metadata["comment"]:
            self.metadata_labels["UserComment"].set_label(f"\U0001F4AC {metadata['comment']}")
        else:
            self.metadata_labels["UserComment"].set_label("\U0001F4AC")
            
        if metadata["tags"]:
            tags_str = ", ".join(metadata["tags"])
            self.metadata_labels["Keywords"].set_label(f"\U0001F3F7 {tags_str}")
        else:
            self.metadata_labels["Keywords"].set_label("\U0001F3F7")
               
             
    def next_image(self, _=None):
        """Affiche l'image suivante."""
        if not self.image_paths:
            return
        self.current_index = (self.current_index + 1) % len(self.image_paths)
        self.move = 1
        self.show_image()


    def prev_image(self, _=None):
        """Affiche l'image précédente."""
        if not self.image_paths:
            return
        self.current_index = (self.current_index - 1) % len(self.image_paths)
        self.move = -1
        self.show_image()


    def start_slideshow(self):
        """Lance le diaporama automatique."""
        if self.is_playing:
            return
        self.is_playing = True
        self.play_button.set_label("⏸ Pause")
        if self.autorun:
            self.move_to_external_display()
            self.autorun = False 
        self.timer = GLib.timeout_add_seconds(self.config["display_duration"], self.next_image_and_continue)


    def stop_slideshow(self):
        """Arrête le diaporama automatique."""
        if not self.is_playing:
            return
        self.is_playing = False
        self.play_button.set_label("▶ Départ")
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None 


    def toggle_play_pause(self, _):
        """Bascule entre lecture et pause."""
        if self.is_playing:
            self.stop_slideshow()
            self.show_simple_toast(f"{self.script_name}\n⚠️ Arrêt du diaporama")
        else:
            self.start_slideshow()
            self.show_simple_toast(f"{self.script_name}\n✅ Démarrage du diaporama")

    def next_image_and_continue(self):
        """Affiche l'image suivante et continue le diaporama."""
        self.next_image()
        return True

    def toggle_fullscreen(self):
        """Bascule entre le mode plein écran et le mode normal."""
        if self.is_fullscreen():
            self.unfullscreen()
            self.toolbar.set_visible(True)
            self.headerbar.set_visible(True)
        else:
            self.fullscreen()
            self.toolbar.set_visible(False)
            self.headerbar.set_visible(False)            
            self.move_to_external_display()
    
    
    def toggle_visible(self):
        """Bascule entre le mode visible et le mode normal."""
        if self.is_visible():
            self.go_invisible()
        else:
            self.go_visible() 
    
    def go_invisible(self):
        """Rend invisible"""
        if self.is_visible():
            self.set_visible(False)   
        if self.is_playing:
            self.stop_slideshow()
            self.was_playing = True
      
    def go_visible(self):
        """Rend visible"""
        if not self.is_visible():
            self.set_visible(True)
            self.present()
        if not self.is_playing and self.was_playing:
            self.start_slideshow()
            self.was_playing = False

      
    def toggle_ecomode(self):
        """ Bascule en mode economiseur """
        if self.is_ecomode:
            # Ecomode actif => Arrêt ecomode
            self.stop_ecomode()
        else:
            # Ecomode inactif => Démarrage ecomode
            self.start_ecomode()
            
    def stop_ecomode(self):
        """ Arrêt du mode economiseur """
        self.show_simple_toast(f"{self.script_name}\n⚠️ Arrêt du mode éco")
        if self.is_ecomode:
            # Ecomode en cours => Arrêt du timer et retour en mode visible
            if self.is_ecomode_timer is not None:
                GLib.source_remove(self.is_ecomode_timer)
            self.is_ecomode_timer = None
            if not self.is_visible():
                self.go_visible()
            self.is_ecomode = False
                    
    def start_ecomode(self):
        """ Bascule en mode economiseur """
        SysMessage(['notify-send', f"{self.script_name}", "\n✅ Démarrage du mode éco"])
        if not self.is_ecomode:
            # Ecomode inactif => Lancement de la boucle principale de suivit d'activité
            if self.is_visible():
                self.go_invisible()
            self.is_ecomode_timer = GLib.timeout_add_seconds(self.is_ecomode_tak, self.ecomode_loop)
            self.is_ecomode = True
            
    def ecomode_loop(self):
        """Boucle principale de surveillance de l'activité"""
        current_idle_time = get_idle_seconds()
        debug_print(f"last_idle : {self.last_idle_time} - current_idle : {current_idle_time}")
        if current_idle_time is not None:
            # Détecte si l'utilisateur est revenu (idle time a diminué)
            if self.last_idle_time is not None and current_idle_time <= self.last_idle_time:
                debug_print(f"Temps inactif en diminution: {current_idle_time}s, activité en cours")
                if self.is_visible():
                    if self.ecolock and self.last_idle_time != 9999:
                        debug_print(f"--ecolock {self.ecolock} - Verrouillage de la session")
                        subprocess.run(["loginctl", "lock-session"])
                    self.go_invisible()
                    
            else:
                # Surveillance du temps inactif pour lancement de l'Eco si dépassé
                debug_print(f"Temps inactif en progression: {current_idle_time}s")
                if current_idle_time > self.config["ecomode_delay"] and not self.is_visible():
                    debug_print(f"Temps de lancement du diaporama atteint: {current_idle_time}s > {self.config["ecomode_delay"]}s, reprise")
                    self.go_visible()

            self.last_idle_time = current_idle_time
            return True
            
        else:
            debug_print("⚠️  Impossible de récupérer le temps d'inactivité", file=sys.stderr)
            if not self.is_visible():
                self.go_visible()
            return False 
        
        
    def go_iconify(self):
        """Passe en mode réduit/invisible mais iconifié, retour uniquement par clic sur l'icone dans le dock. Le diaporama est arrêté"""
        # Récupérer la surface de la fenêtre
        surface = self.get_surface()
        if surface:
            surface.minimize()
            self.is_minimized = True
            if self.is_playing:
                self.stop_slideshow()
            SysMessage(['notify-send', f"{self.script_name}", "\n✅ Iconification - Diaporama en pause"])
            
        
    def move_to_external_display(self):
        """Déplace la fenêtre sur l'écran externe s'il existe"""
        try:
            display = Gdk.Display.get_default()
            if not display:
                debug_print("Pas de display trouvé")
                return            
            monitors_list = display.get_monitors()
            if not monitors_list:
                debug_print("Aucun moniteur trouvé")
                return            
            monitors = []
            for i in range(monitors_list.get_n_items()):
                monitor = monitors_list.get_item(i)
                if monitor:
                    monitors.append(monitor)            
            debug_print(f"Nombre de moniteurs détectés: {len(monitors)}")            
            if len(monitors) <= 1:
                debug_print("Un seul moniteur, pas de déplacement")
                return            
            external_monitor = None
            for monitor in monitors:
                connector = monitor.get_connector()
                model = monitor.get_model()
                debug_print(f"Moniteur: {model} ({connector})")                
                if connector and any(prefix in connector.upper() for prefix in ['HDMI', 'DP', 'DISPLAYPORT']):
                    external_monitor = monitor
                    debug_print(f"Écran externe trouvé: {model} sur {connector}")
                    break            
            if not external_monitor and len(monitors) > 1:
                external_monitor = monitors[1]
                model = external_monitor.get_model()
                connector = external_monitor.get_connector()
                debug_print(f"Utilisation du second écran: {model} ({connector})")           
            if external_monitor:
                geometry = external_monitor.get_geometry()
                debug_print(f"Géométrie écran externe: x={geometry.x}, y={geometry.y}, w={geometry.width}, h={geometry.height}")
                self.fullscreen_on_monitor(external_monitor)
                debug_print("Fenêtre déplacée sur l'écran externe")
            else:
                debug_print("Pas d'écran externe trouvé")
                
        except Exception as e:
            debug_print(f"Erreur déplacement vers écran externe: {e}")
            if DEBUG_MODE:
                import traceback
                traceback.print_exc()
                

    def on_key_press(self, controller, keyval, keycode, state):
        """Gère les touches gauche, droite, espace, F10, F11, F12 et Esc."""
        debug_print(f"Appui sur la touche valeur {keyval} code {keycode}")
        if keyval == Gdk.KEY_Right:
            self.next_image()
        elif keyval == Gdk.KEY_Left:
            self.prev_image()
        elif keyval == Gdk.KEY_space:
            self.toggle_play_pause(None)
        elif keyval == Gdk.KEY_Escape:
            self.on_close_request(self.main_box)
        elif keyval == Gdk.KEY_F1:
            self.app._show_hello()
        elif keyval == Gdk.KEY_F10:
            self.go_iconify()
        elif keyval == Gdk.KEY_F11:
            self.toggle_fullscreen()            
        elif keyval == Gdk.KEY_F12:
            self.toggle_ecomode()
        self.toolbar.set_visible(True)        
        return True
        
    def show_simple_toast(self, text="✅ Opération réussie !",timeout=5):
        """Toast basique avec durée par défaut (5s)"""
        toast = Adw.Toast.new(text)
        toast.set_timeout(timeout)
        self.toast_overlay.add_toast(toast)
        
    def show_simple_banner(self, text="✅ Opération réussie !"):
        self.banner.set_title(text)
        self.banner.set_revealed(True)

    def on_banner_button_clicked(self, banner):
        banner.set_revealed(False)
        self.on_options_clicked(banner)
        self.toolbar.set_visible(True)

    
    
class DiaporamaApp(Adw.Application):
    def __init__(self, options ):
        super().__init__(application_id="org.gy.Pyctorama")
        self.options = options
        self._indicator_proc = None
        self.win = None 

    def do_activate(self):
        self.win = DiaporamaWindow(application=self)
        self.win.present()
        self._launch_indicator()
        

    # ── Lancement de l'indicator ───────────────────────────────────────────────

    def _launch_indicator(self):
        """Lance gy_pyctoramaIndicator.py en sous-processus."""
        if self._indicator_proc and self._indicator_proc.poll() is None:
            debug_print("[window] L'indicator tourne déjà.")
            return

        if not os.path.exists(INDICATOR_SCRIPT):
            debug_print(f"[window] ⚠ Script introuvable : {INDICATOR_SCRIPT}")
            return

        self._indicator_proc = subprocess.Popen(
            [sys.executable, INDICATOR_SCRIPT],
            # Hérite de l'environnement courant (DISPLAY, WAYLAND_DISPLAY, etc.)
         )
        debug_print(f"[window] Indicator lancé (PID {self._indicator_proc.pid})")

        # Surveille la fin du processus toutes les secondes
        GLib.timeout_add_seconds(1, self._watch_indicator)

    def _watch_indicator(self):
        """Callback GLib : détecte si l'indicator s'est arrêté de façon inattendue."""
        if self._indicator_proc is None:
            return False  # stop la surveillance

        ret = self._indicator_proc.poll()
        if ret is not None:
            debug_print(f"[window] Indicator terminé (code {ret}).")
            self._indicator_proc = None
            return False  # stop

        return True  # continuer à surveiller

    def _stop_indicator(self):
        """Arrête proprement le sous-processus indicator."""
        if self._indicator_proc and self._indicator_proc.poll() is None:
            debug_print(f"[window] Arrêt de l'indicator (PID {self._indicator_proc.pid})…")
            self._indicator_proc.terminate()
            try:
                self._indicator_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._indicator_proc.kill()
            self._indicator_proc = None

    # ── DBus ──────────────────────────────────────────────────────────────────

    def do_dbus_register(self, connection, object_path):
        self.dbus_conn = connection
        node_info = Gio.DBusNodeInfo.new_for_xml(INTROSPECTION_XML)
        iface_info = node_info.interfaces[0]
        self.dbus_reg_id = connection.register_object(
            DBUS_PATH, iface_info,
            self._on_method_call, None, None,
        )
        return True

    def do_dbus_unregister(self, connection, object_path):
        if self.dbus_reg_id:
            connection.unregister_object(self.dbus_reg_id)

    def _on_method_call(self, connection, sender, object_path,
                        interface_name, method_name, parameters, invocation):
        if method_name == "SayHello":
            GLib.idle_add(self._show_hello)
            invocation.return_value(None)
        if method_name == "ToggleFullscreen":
            GLib.idle_add(self._toggle_fullscreen)
            invocation.return_value(None)            
        if method_name == "ToggleEcomode":
            GLib.idle_add(self._toggle_ecomode)
            invocation.return_value(None)            
        if method_name == "ShowOptions":
            GLib.idle_add(self._show_options)
            invocation.return_value(None)                      
        elif method_name == "Quit":
            invocation.return_value(None)
            GLib.idle_add(self._shutdown)

    def _show_hello(self):
        InfoMessage(self.win, "Vous utilisez "+ self.win.app_id, self.win.script_name + " est un diaporama avancé écrit en Python\n" + HELP_MESSAGE)
        return False
    def _toggle_fullscreen(self):
        self.win.toggle_fullscreen()
        return False
    def _toggle_ecomode(self):
        self.win.toggle_ecomode()
        return False
    def _show_options(self):
        self.win.on_options_clicked(self.win)
        return False

    def _shutdown(self):
        """Arrête l'indicator puis quitte l'application."""
        self._stop_indicator()
        self.quit()
        return False


# ── Lancement ──────────────────────────────────────────────────────────────────

def main():
    global DEBUG_MODE
    # Arguments --autorun et --fullscreen --ecomode et --debug et --numview
    parser = argparse.ArgumentParser(epilog=HELP_MESSAGE)
    parser.add_argument("--autorun", action="store_true", help="Démarrer automatiquement le diaporama")
    parser.add_argument("--fullscreen", action="store_true", help="Lancer en plein écran")
    parser.add_argument("--debug", action="store_true", help="Lancer en mode debugage")
    parser.add_argument("--ecomode", action="store_true", help="Lancer en mode économiseur")
    parser.add_argument("--ecolock", action="store_true", help="Verrouiler l'écran lors de la réactivation")
    parser.add_argument("--numview", action="store_true", help="Voir le numéro d'index des images")

    args, _ = parser.parse_known_args()

    if args.debug:
        DEBUG_MODE = True
        
    app = DiaporamaApp(options=args)

    app.run(None)
    

if __name__ == "__main__":
    main()

