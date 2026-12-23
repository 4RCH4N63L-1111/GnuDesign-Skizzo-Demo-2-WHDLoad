#!/bin/sh
# Assemble the slave and fill dist/Skizzo2-Install.
# Uses tools/asm68k.py (own assembler for the slave's instruction subset) and
# whdload.i from the WHDLoad developer package (dl/whd/WHDLoad_dev).
set -e
cd "$(dirname "$0")"
INC=${WHDINC:-dl/whd/WHDLoad_dev/WHDLoad/Include/whdload.i}
python3 -I tools/asm68k.py src/Skizzo2.asm "$INC" dist/Skizzo2-Install/Skizzo2.slave
python3 -I tools/mkicon.py dist/Skizzo2-Install/Skizzo2.info WHDLoad SLAVE=Skizzo2.slave PRELOAD
python3 -I tools/mkicon.py dist/Skizzo2-Install/Install.info C:Installer APPNAME=Skizzo2 MINUSER=AVERAGE
cp dist/Skizzo2-Install/Skizzo2.slave test/hd/Skizzo2/ 2>/dev/null || true
python3 -I tools/mkicon.py --drawer dist/Skizzo2-Install.info
D=dist/Skizzo2-Install
python3 -I tools/mklha.py dist/Skizzo2-Install.lha dist dist/Skizzo2-Install.info $D/Install $D/Install.info $D/Skizzo2.info $D/Skizzo2.slave $D/ReadMe
ls -l dist/Skizzo2-Install
