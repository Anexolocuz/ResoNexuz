#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$DIR/.venv"
BIN_DIR="${HOME}/.local/bin"

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "ResoNexuz necesita Python 3.11 o posterior (tomllib); se encontró: $(python3 --version 2>&1)" >&2
  exit 1
fi

echo "Instalando ResoNexuz en $DIR..."
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --upgrade pip >/dev/null
"$VENV/bin/pip" install -e "$DIR[audio]"

mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/resonexuz" <<EOF
#!/usr/bin/env bash
# gtk4-layer-shell debe cargarse antes que libwayland-client. La carpeta cambia según la distribución.
if [[ " \$* " == *" --wallpaper "* ]]; then
  for lib in {/usr/lib,/usr/lib64,/usr/lib/\$(uname -m)-linux-gnu,/usr/local/lib,/usr/local/lib64}/libgtk4-layer-shell.so{,.0}; do
    if [[ -f "\$lib" ]]; then
      export LD_PRELOAD="\$lib\${LD_PRELOAD:+:\$LD_PRELOAD}"
      break
    fi
  done
fi
exec "$VENV/bin/python" -m resonexuz "\$@"
EOF
chmod +x "$BIN_DIR/resonexuz"

echo ""
echo "Listo. Ejecuta:"
echo "  resonexuz --windowed --with-ui   # visualizador + configurador web"
echo "  resonexuz --ui                   # solo configurador web"
echo "  resonexuz --wallpaper            # fondo animado (Wayland)"
