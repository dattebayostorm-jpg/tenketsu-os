#!/bin/sh
[ -f "$HOME/.config/tenketsu/mute-sounds" ] || paplay /usr/share/sounds/tenketsu/notify.wav 2>/dev/null &
