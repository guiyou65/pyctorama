#!/bin/bash
#    
#     Script d'installation complète de l'application gy_pyctorama.py et lanceur du screensaver associé
#    
#    Structure des fichiers
#
#    /usr/local/lib/python${version_python}/dist-packages/gy_pyctorama
#    ├── gy_pyctorama.py			# alias main.py   Programme python principal
#    └── gy_pyctoramaIndicator.py 	# Programme de l'indicateur dans le Systray
#
#    ~/.local/share/applications/
#    ├── org.gy.Pyctorama     # Lanceur du programme python principal
#    └── gy_pyctorama-auto.desktop     # Lanceur du Passe-Temps en arrière plan
#
#    ~/.local/share/icons
#    ├── gy-Pyctorama.png
#
#    ~/.local/share/icons/hicolor/22x22/apps
#    ├── gy-PyctoramaIndicator.png
#
#    ~/.config/
#    ├── gy_pyctorama/
#    │   ├── gy_pyctorama.json            # Fichier de configuration
#    │   └── gy_Pyctorama.png   # Fichier d'icone de l'application
#    └── autostart/
#        └── gy_pyctorama-auto.desktop # Lanceur du service en arrière plan du screensaver
#        
#    ~/.local/share/
#    └──  gy_auto-pyctorama.log         # Fichier journal
#
#    /tmp
#    └──  gy_xxxxxx         # Répertoire de travail temporaire, effacé à la fin de l'exécution      
#       
# Installation pour l'utilisateur courant     
# Les fichiers de l'application à installer sont dans le répertoire du fichier install.sh (./)
echo "Installation de gy_pyctorama"
#
sous_version=$(python3 --version | awk '{print $2}')
version_python=$(echo "$sous_version" | awk -F '.' '{print $1"."$2}')
echo "Vous utilisez la sous version ${sous_version} de Python ${version_python}"

read -p "Voulez-vous installer pyctorama  ? (Oui/Non] : " reponse
# Convertir la réponse en minuscules pour faciliter la comparaison
reponse_minuscule=$(echo "$reponse" | tr '[:upper:]' '[:lower:]')
# Vérifier la réponse
if [[ "$reponse_minuscule" != "oui" && "$reponse_minuscule" != "o" ]]
then
    echo "Interruption de l'installation"
    exit 1
fi
echo "Lancement de l'installation de gy_pyctorama"

#  0. Installation des dépendances
sudo apt install gir1.2-ayatanaappindicator3-0.1

# 1. Créer le répertoire du package et de l'application
sudo mkdir -pv /usr/local/lib/python${version_python}/dist-packages/gy_pyctorama
mkdir -pv ~/.local/bin

# 2. Copier les fichiers dans le package python
sudo cp -v gy_pyctorama_main.py /usr/local/lib/python${version_python}/dist-packages/gy_pyctorama/main.py
sudo cp -v gy_pyctoramaIndicator.py /usr/local/lib/python${version_python}/dist-packages/gy_pyctorama/

# 3. Créer le __init__.py vide
sudo touch /usr/local/lib/python${version_python}/dist-packages/gy_pyctorama/__init__.py

# 4. Créer le lanceur en mode local
cat > ~/.local/bin/gy_pyctorama << 'EOF'
#!/usr/bin/env python3
from gy_pyctorama.main import main
main()
EOF

# 5. Le rendre exécutable
chmod +x ~/.local/bin/gy_pyctorama

# 6. Copie des lanceurs vers ./local/share/applications
mkdir -pv   ~/.local/share/applications
cp -v ./org.gy.Pyctorama.desktop   ~/.local/share/applications/
cp -v ./gy_pyctorama-auto.desktop   ~/.local/share/applications/

# 7. Copie des icones vers .local/share/icons
cp -v ./gy-Pyctorama.png  ~/.local/share/icons/
mkdir -pv    ~/.local/share/icons/hicolor/22x22/apps
cp -v ./gy-PyctoramaIndicator.png  ~/.local/share/icons/hicolor/22x22/apps/

# Copie des fichiers de configuration de base vers .config/gy_pyctorama
mkdir -pv   ~/.config/gy_pyctorama
cp -v ./gy_pyctorama.json ~/.config/gy_pyctorama/
cp -v ./gy-Pyctorama.png ~/.config/gy_pyctorama/

echo "Installation des fichiers terminée"
echo
read -p "Voulez-vous mettre en place le pyctorama automatique ? (Oui/Non] : " reponse

# Convertir la réponse en minuscules pour faciliter la comparaison
reponse_minuscule=$(echo "$reponse" | tr '[:upper:]' '[:lower:]')

# Vérifier la réponse
if [[ "$reponse_minuscule" == "oui" || "$reponse_minuscule" == "o" ]]; then
    echo "Vous avez répondu Oui."
    
    mkdir -pv ~/.config/autostart
    cp -v ./gy_pyctorama-auto.desktop ~/.config/autostart
    
    echo "Le fichier gy_auto-pyctorama.desktop a été placé dans ~/.config/autostart"
    echo "Le pyctorama se lancera automatiquement au prochain démarrage"
    echo "Pour désactiver le lancement automatique il suffit de retirer gy_auto-pyctorama.desktop de ~/.config/autostart"
fi
echo
echo "Fin de l'installation"


