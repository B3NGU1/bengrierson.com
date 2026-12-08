#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
if ! /usr/bin/python3 -c 'from PIL import Image, ImageOps' >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 with Pillow is required.' 'In Terminal, run: /usr/bin/python3 -m pip install --user Pillow' 'If Python is missing, install Apple Command Line Tools: xcode-select --install' 'Then double-click Manage Photos.command again.'
  read -r -p 'Press Return to close. '
  exit 1
fi
/usr/bin/python3 tools/photo_manager.py
if [ "$?" -ne 0 ]; then
  read -r -p 'See the error above. Press Return to close. '
fi
