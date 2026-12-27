#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
envdir="$HOME/Library/Application Support/EAR Studio/env-0.2"
if [ ! -x "$envdir/bin/python" ]; then
    for python in python3.12 python3.11; do
        if command -v "$python" >/dev/null; then
            "$python" -m venv "$envdir"
            break
        fi
    done
fi
if [ ! -x "$envdir/bin/python" ]; then
    echo "Install Python 3.12 from python.org and reopen this launcher."
    exit 1
fi
py="$envdir/bin/python"
if [ ! -f "$envdir/base.ready" ]; then
    "$py" -m pip install 'numpy==1.26.4' 'scipy==1.15.3' 'soundfile>=0.13,<1'
    touch "$envdir/base.ready"
fi
song=$(osascript -e 'POSIX path of (choose file with prompt "Choose your mix (WAV, FLAC or AIFF)")')
mode=$(osascript -e 'button returned of (display dialog "Compare with another recording? StemFX downloads model files once and runs locally." buttons {"Analyze mix","Inspect stems","Compare"} default button "Analyze mix")')
if [ "$mode" != "Analyze mix" ]; then
    if [ ! -f "$envdir/model.ready" ]; then
        "$py" -m pip install 'torch==2.8.0' 'torchaudio==2.8.0' 'stemfx==0.2.0' 'multiafx==0.1.1'
        touch "$envdir/model.ready"
    fi
    if [ "$mode" = Compare ]; then
        ref=$(osascript -e 'POSIX path of (choose file with prompt "Choose the reference mix")')
        "$py" ear.py "$song" "$ref"
    else
        "$py" ear.py "$song" --stems
    fi
else
    "$py" ear.py "$song"
fi
