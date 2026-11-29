#!/bin/sh
# Compile against this image's compositor, never replace its runtime for headers.
set -eu
out="$1"
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$out"
python3 "$here/runtime.py" capture "$out/baseline.json"
dnf5 -y install --setopt=install_weak_deps=False \
    cmake gcc-c++ make python3 binutils extra-cmake-modules \
    kwin-devel qt6-qtbase-devel qt6-qtbase-private-devel qt6-qtdeclarative-devel \
    wayland-devel libepoxy-devel libdrm-devel vulkan-loader-devel \
    kf6-kglobalaccel-devel kf6-ki18n-devel kf6-kservice-devel libxkbcommon-devel pkgconf-pkg-config
python3 "$here/runtime.py" check "$out/baseline.json"
work="$(mktemp -d /tmp/monet-color-preview.XXXXXX)"
cmake -S "$here" -B "$work" -DCMAKE_BUILD_TYPE=Release -DCMAKE_SKIP_RPATH=ON
cmake --build "$work" --parallel "$(nproc)"
cp -r "$work/kwin" "$work/loader" "$out/"
mkdir -p "$out/source"
for name in CMakeLists.txt effect.cpp loader.cpp metadata.json runtime.py build.sh README.md LICENSE; do
    cp "$here/$name" "$out/source/"
done
cp "$here/runtime.py" "$out/"
python3 "$here/runtime.py" seal "$out"
