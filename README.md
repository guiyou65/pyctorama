# pyctorama
a simple diaporama and picture screen saver. Written with Python, GTK4, Adwayta.

Main features :
- Choose the pictures directory. All pictures of the root directory and all pictures in sub-directories will be added to the diaporama
- Give a keywords list to select only pictures that have these keywords in the keywords metadata of the picture
- Select diaporama or screensaver mode : define the presentation delay,and the delay before running
- and more ...

Installation avec Ubuntu :
1) Télécharger les fichiers dans un répertoire
2) Ouvrir un terminal dans ce répertoire
3) Rendre exécutable le script d'installation : chmod +x gy_pyctorama_installation.sh
4) Exécuter : ./gy_pyctorama_installation.sh

<code>Usage:
    ./gy_pyctorama.py                # Lancement normal
    ./gy_pyctorama.py --autorun      # Lancement auto en plein écran + lecture
    ./gy_pyctorama.py --debug        # Active les messages de debug
    ./gy_pyctorama.py --fullscreen   # Démarre plein écran sur l'écran annexe (s'il existe)
    ./gy_pyctorama.py --ecomode      # Démarre en mode économiseur
    ./gy_pyctorama.py --ecolock      # Verrouille l'écran à la reprise de l'activité de l'économiseur
    ./gy_pyctorama.py --numview      # Affiche le numéro d'index des images
</code)
    Toutes les options sont cumulables :
    ./gy_pyctorama.py --autorun --fullscreen --ecomode --ecolock --numview
    
    Arrêt par le bouton fermer (X) de la fenêtre principale ou l'option Quitter de l'indicateur.
    (Arrêt forcé par pkill -f "gy_pyctorama") 
