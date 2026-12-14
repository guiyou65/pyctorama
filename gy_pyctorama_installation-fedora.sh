#!/usr/bin/env bash
#
# Installation de gy_pyctorama pour Fedora (dnf)
# Les fichiers de l'application doivent se trouver à côté de ce script dans un même répertoire.
#
set -Eeuo pipefail

APP_NAME="gy_pyctorama"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SYSTEM_PYTHON_VERSION="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PYTHON_SITE_PACKAGES="/usr/local/lib/python${SYSTEM_PYTHON_VERSION}/site-packages"
PACKAGE_DIR="${PYTHON_SITE_PACKAGES}/${APP_NAME}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf '\nERREUR : %s\n' "$*" >&2; exit 1; }

# Vérifier l'environnement et les fichiers requis.
command -v "$PYTHON_BIN" >/dev/null 2>&1 || die "Python 3 est introuvable."
command -v dnf >/dev/null 2>&1 || die "Ce script est prévu pour Fedora et nécessite dnf."

required_files=(
    "gy_pyctorama_main.py"
    "gy_pyctoramaIndicator.py"
    "org.gy.Pyctorama.desktop"
    "gy_pyctorama-auto.desktop"
    "gy-Pyctorama.png"
    "gy-PyctoramaIndicator.png"
    "gy_pyctorama.json"
)
for file in "${required_files[@]}"; do
    [[ -f "${SCRIPT_DIR}/${file}" ]] || die "Fichier requis introuvable : ${SCRIPT_DIR}/${file}"
done

printf 'Installation de gy_pyctorama\n'
printf 'Python détecté : %s (%s)\n' "$("$PYTHON_BIN" --version 2>&1)" "$SYSTEM_PYTHON_VERSION"
printf 'Répertoire Python : %s\n' "$PYTHON_SITE_PACKAGES"

read -r -p "Voulez-vous installer pyctorama ? (Oui/Non) : " answer
answer="${answer,,}"
[[ "$answer" == "oui" || "$answer" == "o" ]] || {
    echo "Installation interrompue."
    exit 0
}

log "Installation de la dépendance Ayatana AppIndicator et activation de l'indicateur"
sudo dnf install -y \
    libayatana-appindicator-gtk3 \
    gnome-shell-extension-appindicator

gnome-extensions enable appindicatorsupport@rgcjonas.gmail.com

log "Installation des modules Python"
sudo install -d -m 755 "$PACKAGE_DIR"
sudo install -m 644 "${SCRIPT_DIR}/gy_pyctorama_main.py" "${PACKAGE_DIR}/main.py"
sudo install -m 644 "${SCRIPT_DIR}/gy_pyctoramaIndicator.py" "${PACKAGE_DIR}/gy_pyctoramaIndicator.py"
sudo install -m 644 /dev/null "${PACKAGE_DIR}/__init__.py"

log "Création du lanceur utilisateur"
install -d -m 755 "${HOME}/.local/bin"
cat > "${HOME}/.local/bin/gy_pyctorama" <<'EOF'
#!/usr/bin/env python3
from gy_pyctorama.main import main

if __name__ == "__main__":
    main()
EOF
chmod 755 "${HOME}/.local/bin/gy_pyctorama"

log "Installation des lanceurs et des icônes"
install -d -m 755 "${HOME}/.local/share/applications"
install -m 644 "${SCRIPT_DIR}/org.gy.Pyctorama.desktop" \
    "${HOME}/.local/share/applications/"
install -m 644 "${SCRIPT_DIR}/gy_pyctorama-auto.desktop" \
    "${HOME}/.local/share/applications/"

install -d -m 755 "${HOME}/.local/share/icons"
install -m 644 "${SCRIPT_DIR}/gy-Pyctorama.png" \
    "${HOME}/.local/share/icons/"
install -d -m 755 "${HOME}/.local/share/icons/hicolor/22x22/apps"
install -m 644 "${SCRIPT_DIR}/gy-PyctoramaIndicator.png" \
    "${HOME}/.local/share/icons/hicolor/22x22/apps/"

log "Installation de la configuration utilisateur"
install -d -m 755 "${HOME}/.config/gy_pyctorama"
install -m 644 "${SCRIPT_DIR}/gy_pyctorama.json" \
    "${HOME}/.config/gy_pyctorama/"
install -m 644 "${SCRIPT_DIR}/gy-Pyctorama.png" \
    "${HOME}/.config/gy_pyctorama/"

echo
echo "Installation des fichiers terminée."

read -r -p "Voulez-vous activer le démarrage automatique de pyctorama ? (Oui/Non) : " answer
answer="${answer,,}"
if [[ "$answer" == "oui" || "$answer" == "o" ]]; then
    install -d -m 755 "${HOME}/.config/autostart"
    install -m 644 "${SCRIPT_DIR}/gy_pyctorama-auto.desktop" \
        "${HOME}/.config/autostart/"
    echo "Le démarrage automatique est activé pour la prochaine session."
    echo "Pour le désactiver, supprimez ~/.config/autostart/gy_pyctorama-auto.desktop"
else
    echo "Le démarrage automatique n'a pas été activé."
fi

# Rafraîchir les bases de données si les outils sont présents.
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${HOME}/.local/share/applications" || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" >/dev/null 2>&1 || true
fi

if [[ ":${PATH}:" != *":${HOME}/.local/bin:"* ]]; then
    echo
    echo "Attention : ${HOME}/.local/bin n'est pas dans votre PATH."
    echo "Ajoutez cette ligne à ~/.bashrc si nécessaire :"
    echo 'export PATH="$HOME/.local/bin:$PATH"'
fi

echo
echo "Fin de l'installation de gy_pyctorama."
