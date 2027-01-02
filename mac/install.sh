#!/bin/bash
# Home Desk 설치(macOS). 터미널에서: bash install.sh
# 프로그램은 ~/HomeDesk에, 실행하는 앱은 ~/Applications에 둔다. 관리자 암호는 쓰지 않는다.
set -euo pipefail
src="$(cd "$(dirname "$0")/.." && pwd)"
dst="${HOMEDESK_HOME:-$HOME/HomeDesk}"
app="$HOME/Applications/Home Desk.app"
say() { printf '  %s\n' "$1"; }
stop() { printf '\n  [멈춤] %s\n' "$1"; exit 1; }

echo; echo "  Home Desk 설치"; echo
[ "$(uname)" = Darwin ] || stop "이 파일은 macOS용입니다. Windows에서는 1_설치.bat을 쓰세요."

# 1. Python 3.9 이상 찾기. /usr/bin/python3은 개발 도구가 없으면 설치 창만 띄우므로 먼저 확인한다
py=""
for p in "${HOMEDESK_PYTHON:-}" /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  [ -n "$p" ] && [ -x "$p" ] || continue
  [ "$p" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1 && continue
  if "$p" -c 'import sys, venv; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then py="$p"; break; fi
done
if [ -z "$py" ]; then
  [ -n "${HOMEDESK_QUIET:-}" ] || open "https://www.python.org/downloads/macos/"
  stop "Python이 없습니다. 열린 페이지에서 받아 설치한 뒤 다시 실행해 주세요."
fi
say "Python: $("$py" -c 'import platform; print(platform.python_version())')"

# 2. 프로그램 파일 넣기. 메모와 설정이 든 data 폴더는 건드리지 않는다
if [ -e "$dst" ] && [ ! -f "$dst/server.py" ] && [ -n "$(ls -A "$dst" 2>/dev/null)" ]; then
  stop "$dst 폴더에 다른 파일이 있습니다. 폴더 이름을 바꾼 뒤 다시 실행해 주세요."
fi
HOMEDESK_PORT="${HOMEDESK_PORT:-5077}" bash "$src/mac/stop.sh" >/dev/null || true
mkdir -p "$dst"
if [ "$src" != "$(cd "$dst" && pwd)" ]; then
  for d in hd web tools mac; do
    rm -rf "${dst:?}/$d"
    cp -R "$src/$d" "$dst/$d"
  done
  cp "$src/server.py" "$src/requirements.txt" "$src/README.md" "$src/LICENSE" "$dst/"
fi
say "프로그램: $dst"

# 3. 부품 설치
"$dst/.venv/bin/python" -c '' 2>/dev/null || { rm -rf "$dst/.venv"; "$py" -m venv "$dst/.venv" || stop "Python 환경을 만들지 못했습니다."; }
"$dst/.venv/bin/python" -m pip install --quiet --disable-pip-version-check -r "$dst/requirements.txt" || stop "부품을 받지 못했습니다. 인터넷 연결을 확인해 주세요."
say "부품: 설치됨"

# 4. 누르면 열리는 앱 만들기
mkdir -p "$HOME/Applications"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp "$dst/mac/HomeDesk.icns" "$app/Contents/Resources/HomeDesk.icns"
version="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$dst/hd/__init__.py")"
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Home Desk</string>
  <key>CFBundleIdentifier</key><string>io.github.unwritten-kr.homedesk.app</string>
  <key>CFBundleExecutable</key><string>HomeDesk</string>
  <key>CFBundleIconFile</key><string>HomeDesk</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>
  <key>LSUIElement</key><true/>
</dict></plist>
PLIST
{ echo '#!/bin/bash'; printf 'exec %q -X utf8 %q\n' "$dst/.venv/bin/python" "$dst/mac/start.py"; } > "$app/Contents/MacOS/HomeDesk"
chmod +x "$app/Contents/MacOS/HomeDesk"
say "앱: $app"

[ -n "${HOMEDESK_QUIET:-}" ] || open "$app"
echo; say "끝났습니다. 다음부터는 Finder의 이동 → 홈 → Applications 폴더에서 Home Desk를 누르세요."; echo
