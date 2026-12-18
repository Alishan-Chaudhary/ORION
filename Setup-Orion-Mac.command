#!/bin/sh
cd "$(dirname "$0")"
python3 setup.py
read -p "Press Enter to close" x
