#!/bin/sh
set -eu
out="$1"
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$out"
python3 "$here/bundle.py" capture "$out/runtime.json"
dnf5 -y install --setopt=install_weak_deps=False cmake gcc-c++ make extra-cmake-modules \
    qt6-qtbase-devel qt6-qtdeclarative-devel libplasma-devel kf6-kconfig-devel \
    kf6-kcoreaddons-devel kf6-ki18n-devel kf6-kwindowsystem-devel kf6-kguiaddons-devel kf6-kpackage-devel
python3 "$here/bundle.py" verify "$out/runtime.json"
work="$(mktemp -d /tmp/monet-panel-editor.XXXXXX)"
cmake -S "$here" -B "$work/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_SKIP_RPATH=ON "-DBUILD_TESTING=${MONET_PANEL_EDITOR_TESTING:-OFF}"
cmake --build "$work/build" --parallel "${MONET_BUILD_JOBS:-2}"
cp "$work/build/qml/org/monet/panel/"* "$out/"
if [ -f "$work/build/inline-settings-test" ]; then
    mkdir -p "$out/tests"
    cp "$work/build/inline-settings-test" "$out/tests/"
fi
mkdir "$work/monet-panel-editor"
for name in CMakeLists.txt plugin.cpp widgetsettings.cpp widgetsettings.h layoutstate.cpp layoutstate.h qmldir build.sh bundle.py README.md LICENSE; do
    cp "$here/$name" "$work/monet-panel-editor/"
done
cp -r "$here/tests" "$work/monet-panel-editor/"
cp "$out/runtime.json" "$work/monet-panel-editor/"
tar -cJf "$out/source.tar.xz" -C "$work" monet-panel-editor
cp "$here/bundle.py" "$here/README.md" "$out/"
python3 "$here/bundle.py" seal "$out"
