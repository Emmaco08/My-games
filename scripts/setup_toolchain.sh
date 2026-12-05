#!/usr/bin/env bash
set -euo pipefail

GODOT_VER="4.7.2"
GODOT_TAG="4.7.2-stable"
GODOT_DIR="$HOME/.local/opt/godot-${GODOT_VER}"
GODOT_BIN_NAME="Godot_v${GODOT_TAG}_linux.x86_64"
GODOT_TPL_DIR="$HOME/.local/share/godot/export_templates/${GODOT_VER}.stable"

BLENDER_VER="5.2.5"
BLENDER_MM="5.2"
BLENDER_DIR="$HOME/.local/opt/blender-${BLENDER_VER}"

MPFB_TAG="v2.0.18"
KTX_VER="4.4.2"
KTX_DIR="$HOME/.local/opt/ktx-${KTX_VER}"
GLTFPACK_TAG="v1.3"

mkdir -p "$HOME/.local/bin" "$HOME/.local/opt"

# 1. System packages (Ubuntu 24.04)
REQUIRED_PKGS=(
  mesa-vulkan-drivers libgl1-mesa-dri libegl1 libgles2 vulkan-tools mesa-utils xvfb
  libxi6 libxrandr2 libxinerama1 libxcursor1 libxxf86vm1 libxkbcommon0 libxkbcommon-x11-0
  libsm6 libice6 libwayland-client0 libdecor-0-0 fontconfig libfontconfig1
  libasound2t64 libpulse0 ffmpeg imagemagick gdal-bin libspatialindex-dev
  unzip p7zip-full jq bzip2 xz-utils
)

MISSING_PKGS=0
for pkg in "${REQUIRED_PKGS[@]}"; do
  if ! dpkg -s "$pkg" >/dev/null 2>&1; then
    MISSING_PKGS=1
    break
  fi
done

if [ "$MISSING_PKGS" -eq 1 ]; then
  echo "[setup] Installing system packages..."
  sudo DEBIAN_FRONTEND=noninteractive apt-get update
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${REQUIRED_PKGS[@]}"
else
  echo "[setup] System packages already installed."
fi

# 2. Shell environment (~/.bashrc)
VK_ICD_PATH="/usr/share/vulkan/icd.d/lvp_icd.json"
if [ ! -f "$VK_ICD_PATH" ]; then
  VK_ICD_PATH="$(ls /usr/share/vulkan/icd.d/lvp_icd*.json 2>/dev/null | head -n 1 || true)"
fi

sed -i '/case \$- in/,/esac/d' "$HOME/.bashrc" 2>/dev/null || true
for line in \
  'export ANDROID_HOME="/opt/android-sdk"' \
  'export ANDROID_SDK_ROOT="/opt/android-sdk"' \
  "export VK_ICD_FILENAMES=\"$VK_ICD_PATH\"" \
  "export LD_LIBRARY_PATH=\"$HOME/.local/opt/ktx-${KTX_VER}/lib:\${LD_LIBRARY_PATH:-}\"" \
  'export PATH="$HOME/.local/bin:/opt/android-sdk/platform-tools:/opt/android-sdk/cmdline-tools/latest/bin:/opt/android-sdk/build-tools/35.0.0:$PATH"'; do
  grep -qxF "$line" "$HOME/.bashrc" || echo "$line" >> "$HOME/.bashrc"
done

export ANDROID_HOME="/opt/android-sdk"
export ANDROID_SDK_ROOT="/opt/android-sdk"
export VK_ICD_FILENAMES="$VK_ICD_PATH"
export LD_LIBRARY_PATH="$HOME/.local/opt/ktx-${KTX_VER}/lib:${LD_LIBRARY_PATH:-}"
export PATH="$HOME/.local/bin:/opt/android-sdk/platform-tools:/opt/android-sdk/cmdline-tools/latest/bin:/opt/android-sdk/build-tools/35.0.0:$PATH"

# 3. Godot 4.7.2 + Android export templates + signing config
if [ ! -x "$GODOT_DIR/$GODOT_BIN_NAME" ]; then
  echo "[setup] Installing Godot ${GODOT_TAG}..."
  tmp_godot="$(mktemp -d)"
  curl -fsSL -o "$tmp_godot/godot.zip" \
    "https://github.com/godotengine/godot-builds/releases/download/${GODOT_TAG}/Godot_v${GODOT_TAG}_linux.x86_64.zip"
  mkdir -p "$GODOT_DIR"
  unzip -q -o "$tmp_godot/godot.zip" -d "$GODOT_DIR"
  chmod +x "$GODOT_DIR/$GODOT_BIN_NAME"
  rm -rf "$tmp_godot"
else
  echo "[setup] Godot ${GODOT_TAG} already installed."
fi
ln -sfn "$GODOT_DIR/$GODOT_BIN_NAME" "$HOME/.local/bin/godot"

if [ ! -f "$GODOT_TPL_DIR/android_debug.apk" ] || [ ! -f "$GODOT_TPL_DIR/android_release.apk" ]; then
  echo "[setup] Installing Godot ${GODOT_TAG} export templates..."
  tmp_tpl="$(mktemp -d)"
  curl -fsSL -o "$tmp_tpl/templates.tpz" \
    "https://github.com/godotengine/godot-builds/releases/download/${GODOT_TAG}/Godot_v${GODOT_TAG}_export_templates.tpz"
  unzip -q -o "$tmp_tpl/templates.tpz" -d "$tmp_tpl/extracted"
  mkdir -p "$GODOT_TPL_DIR"
  mv -f "$tmp_tpl/extracted/templates/"* "$GODOT_TPL_DIR/"
  rm -rf "$tmp_tpl"
else
  echo "[setup] Godot ${GODOT_TAG} export templates already installed."
fi

if [ ! -f "$HOME/.android/debug.keystore" ]; then
  echo "[setup] Generating Android debug keystore..."
  mkdir -p "$HOME/.android"
  keytool -keyalg RSA -genkeypair -alias androiddebugkey -keypass android \
    -keystore "$HOME/.android/debug.keystore" -storepass android \
    -dname "CN=Android Debug,O=Android,C=US" -validity 9999 -deststoretype pkcs12
fi

GODOT_CFG="$HOME/.config/godot/editor_settings-${BLENDER_MM/5.2/4.7}.tres"
if [ ! -f "$GODOT_CFG" ]; then
  xvfb-run -a "$HOME/.local/bin/godot" --headless --editor --quit --path /tmp >/dev/null 2>&1 || true
fi
JAVA_HOME_PATH="$(dirname "$(dirname "$(readlink -f "$(command -v javac)")")")"
python3 - "$GODOT_CFG" "$JAVA_HOME_PATH" "$HOME/.android/debug.keystore" <<'PY'
import re
import sys
from pathlib import Path

cfg_path = Path(sys.argv[1])
java_home = sys.argv[2]
keystore = sys.argv[3]

if cfg_path.exists():
    text = cfg_path.read_text()
else:
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    text = '[gd_resource type="EditorSettings" format=3]\n\n[resource]\n'

updates = {
    "export/android/android_sdk_path": '"/opt/android-sdk"',
    "export/android/java_sdk_path": f'"{java_home}"',
    "export/android/debug_keystore": f'"{keystore}"',
    "export/android/debug_keystore_user": '"androiddebugkey"',
    "export/android/debug_keystore_pass": '"android"',
}

changed = False
for k, v in updates.items():
    pat = re.compile(rf"^{re.escape(k)}\s*=.*$", re.M)
    m = pat.search(text)
    line = f"{k} = {v}"
    if m:
        if m.group(0) != line:
            text = pat.sub(line, text)
            changed = True
    else:
        if not text.endswith("\n"):
            text += "\n"
        text += line + "\n"
        changed = True

if changed:
    cfg_path.write_text(text)
PY

# 4. Blender 5.2.5 LTS + MPFB2 + Blosm
if [ ! -x "$BLENDER_DIR/blender" ]; then
  echo "[setup] Installing Blender ${BLENDER_VER} LTS..."
  tmp_blender="$(mktemp -d)"
  curl -fsSL -o "$tmp_blender/blender.tar.xz" \
    "https://download.blender.org/release/Blender${BLENDER_MM}/blender-${BLENDER_VER}-linux-x64.tar.xz"
  mkdir -p "$BLENDER_DIR"
  tar -xf "$tmp_blender/blender.tar.xz" -C "$BLENDER_DIR" --strip-components=1
  rm -rf "$tmp_blender"
else
  echo "[setup] Blender ${BLENDER_VER} LTS already installed."
fi
ln -sfn "$BLENDER_DIR/blender" "$HOME/.local/bin/blender"

EXT_DIR="$HOME/.config/blender/${BLENDER_MM}/extensions/user_default"
if [ ! -d "$EXT_DIR/mpfb" ]; then
  echo "[setup] Installing MPFB2 ${MPFB_TAG}..."
  tmp_mpfb="$(mktemp -d)"
  git clone --depth 1 --branch "${MPFB_TAG}" https://github.com/makehumancommunity/mpfb2.git "$tmp_mpfb/repo"
  "$HOME/.local/bin/blender" --command extension build \
    --source-dir "$tmp_mpfb/repo/src/mpfb" --output-filepath "$tmp_mpfb/mpfb.zip"
  "$HOME/.local/bin/blender" --command extension install-file -r user_default -e "$tmp_mpfb/mpfb.zip"
  rm -rf "$tmp_mpfb"
else
  echo "[setup] MPFB2 already installed."
fi

if [ ! -d "$EXT_DIR/blosm" ]; then
  echo "[setup] Installing Blosm (release)..."
  tmp_blosm="$(mktemp -d)"
  git clone --depth 1 --branch release https://github.com/vvoovv/blosm.git "$tmp_blosm/repo"
  "$HOME/.local/bin/blender" --command extension build \
    --source-dir "$tmp_blosm/repo" --output-filepath "$tmp_blosm/blosm.zip"
  "$HOME/.local/bin/blender" --command extension install-file -r user_default -e "$tmp_blosm/blosm.zip"
  rm -rf "$tmp_blosm"
else
  echo "[setup] Blosm already installed."
fi

# 5. KTX-Software (toktx) + gltfpack
if [ ! -x "$KTX_DIR/bin/toktx" ]; then
  echo "[setup] Installing KTX-Software ${KTX_VER}..."
  tmp_ktx="$(mktemp -d)"
  curl -fsSL -o "$tmp_ktx/ktx.tar.bz2" \
    "https://github.com/KhronosGroup/KTX-Software/releases/download/v${KTX_VER}/KTX-Software-${KTX_VER}-Linux-x86_64.tar.bz2"
  mkdir -p "$KTX_DIR"
  tar -xjf "$tmp_ktx/ktx.tar.bz2" -C "$KTX_DIR" --strip-components=1
  rm -rf "$tmp_ktx"
else
  echo "[setup] KTX-Software ${KTX_VER} already installed."
fi
for b in ktx toktx ktxsc ktxinfo; do
  if [ -f "$KTX_DIR/bin/$b" ]; then
    ln -sfn "$KTX_DIR/bin/$b" "$HOME/.local/bin/$b"
  fi
done

if [ ! -x "$HOME/.local/bin/gltfpack" ]; then
  echo "[setup] Installing gltfpack ${GLTFPACK_TAG}..."
  tmp_gp="$(mktemp -d)"
  curl -fsSL -o "$tmp_gp/gltfpack.zip" \
    "https://github.com/zeux/meshoptimizer/releases/download/${GLTFPACK_TAG}/gltfpack-ubuntu.zip"
  unzip -q -o "$tmp_gp/gltfpack.zip" -d "$HOME/.local/bin/"
  chmod +x "$HOME/.local/bin/gltfpack"
  rm -rf "$tmp_gp"
else
  echo "[setup] gltfpack already installed."
fi

# 6. Python GIS & 3D packages
if ! python3 -c "import osmnx, geopandas, shapely, pyproj, trimesh, PIL" >/dev/null 2>&1; then
  echo "[setup] Installing Python GIS/3D packages..."
  pip install --no-input osmnx shapely pyproj trimesh pillow numpy scipy requests networkx
else
  echo "[setup] Python GIS/3D packages already installed."
fi

echo "[setup] Toolchain ready."
