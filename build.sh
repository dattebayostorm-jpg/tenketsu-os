#!/bin/bash
# Build the Tenketsu OS live/installer ISO with Debian live-build.
# Run as root on Debian 12 (or inside a debian:bookworm container):   sudo ./build.sh [standard|one]
#   standard: Tenketsu OS (Tenketsu Shell desktop + Tenketsu Search + apps + installer)
#   one:      same, plus Tenketsu One installs itself on the first login
set -euo pipefail
trap 'echo "build.sh failed at line $LINENO: $BASH_COMMAND"' ERR
EDITION="${1:-standard}"
VERSION="${TK_VERSION:-1.0}"
SRC="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/tmp/tk-build}"
rm -rf "$WORK" && mkdir -p "$WORK" && cd "$WORK"

lb config \
  --distribution bookworm --archive-areas "main contrib non-free non-free-firmware" \
  --debian-installer none --binary-images iso-hybrid --bootloaders "grub-efi syslinux" \
  --iso-application "Tenketsu OS" --iso-publisher "Tenketsu Systems" --iso-volume "TENKETSU_OS" \
  --image-name "tenketsu-os-${VERSION}-${EDITION}" --memtest none --apt-recommends false --chroot-squashfs-compression-type xz \
  --bootappend-live "boot=live components quiet splash plymouth.ignore-serial-consoles username=tenketsu user-default-groups=audio,cdrom,dip,floppy,video,plugdev,netdev,bluetooth,lpadmin,scanner,wireshark,sudo console=tty0 console=ttyS0,115200 hostname=tenketsu locales=en_IN.UTF-8 keyboard-layouts=us timezone=Asia/Kolkata" \
  --cache-packages true

mkdir -p config/package-lists config/hooks/normal config/includes.chroot config/archives
# newer kernel + firmware for brand-new laptops (like Ubuntu's HWE): Debian bookworm-backports, pinned to kernel/firmware only
echo "deb http://deb.debian.org/debian bookworm-backports main contrib non-free non-free-firmware" > config/archives/backports.list.chroot
cp config/archives/backports.list.chroot config/archives/backports.list.binary
# systemd-resolved points /etc/resolv.conf at a resolver that isn't running inside the build chroot,
# so give the build plain DNS first (0001) and hand DNS back to resolved at the very end (9999).
cat > config/hooks/normal/0001-build-dns.hook.chroot <<'EOF'
#!/bin/sh
rm -f /etc/resolv.conf
printf 'nameserver 1.1.1.1
nameserver 8.8.8.8
' > /etc/resolv.conf
EOF
chmod +x config/hooks/normal/0001-build-dns.hook.chroot
cat > config/hooks/normal/9999-resolved-dns.hook.chroot <<'EOF'
#!/bin/sh
rm -f /etc/resolv.conf
ln -s ../run/systemd/resolve/stub-resolv.conf /etc/resolv.conf
EOF
chmod +x config/hooks/normal/9999-resolved-dns.hook.chroot
cat > config/hooks/normal/0500-newer-kernel.hook.chroot <<'EOF'
#!/bin/sh
# swap Debian 12's kernel for the backports one (newer hardware support), letting apt pull its own dependencies
set -e
apt-get update
apt-get install -y -t bookworm-backports linux-image-amd64
NEW=$(ls /boot/vmlinuz-* | sort -V | tail -1 | sed 's|/boot/vmlinuz-||')
for k in $(ls /boot/vmlinuz-* | sed 's|/boot/vmlinuz-||'); do
  [ "$k" = "$NEW" ] || apt-get purge -y "linux-image-$k" || true
done
ls /boot
EOF
chmod +x config/hooks/normal/0500-newer-kernel.hook.chroot
cat > config/package-lists/tenketsu.list.chroot <<'EOF'
live-boot live-config live-config-systemd user-setup sudo dbus-x11 policykit-1 libpam-systemd systemd-timesyncd
xserver-xorg xserver-xorg-video-all xserver-xorg-input-all xinit x11-xserver-utils x11-utils
openbox lightdm lightdm-gtk-greeter picom dunst lxpolkit
chromium chromium-sandbox
python3 python3-requests python3-bs4 python3-venv python3-pip
curl wget ca-certificates wmctrl xdotool imagemagick xdg-utils xdg-user-dirs desktop-file-utils gvfs gvfs-backends
network-manager network-manager-gnome wpasupplicant
pipewire pipewire-pulse wireplumber pulseaudio-utils pavucontrol
brightnessctl upower acpid
xfce4-terminal thunar mousepad ristretto evince file-roller
fonts-noto-core fonts-noto-color-emoji fonts-inter fonts-noto-ui-core
papirus-icon-theme adwaita-icon-theme
calamares calamares-settings-debian
sudo locales tzdata bash-completion nano git unzip zip htop
firmware-linux-free firmware-misc-nonfree firmware-iwlwifi firmware-realtek firmware-atheros firmware-brcm80211 firmware-intel-sound
plymouth plymouth-themes
light-locker xss-lock
unattended-upgrades apt-config-auto-update
blueman bluez cups system-config-printer printer-driver-gutenprint hplip
flatpak
ufw gufw
redshift arandr
ibus ibus-m17n m17n-db fonts-noto-core fonts-telu fonts-deva im-config
xfce4-screenshooter simplescreenrecorder
snapd nvidia-detect pciutils usbutils
distrobox podman uidmap slirp4netns fuse-overlayfs
cockpit openssh-server apparmor apparmor-profiles apparmor-utils auditd lvm2 cryptsetup
nmap wireshark-qt
power-profiles-daemon
timeshift gnome-disk-utility vlc
orca magnus onboard accountsservice
xdg-desktop-portal-gtk
gnome-system-monitor gnome-calculator gnome-clocks cheese gnome-sound-recorder drawing gnome-characters
copyq bleachbit clamtk remmina remmina-plugin-rdp remmina-plugin-vnc
systemd-resolved wireguard-tools network-manager-openvpn-gnome torbrowser-launcher neofetch
libreoffice-writer libreoffice-calc libreoffice-impress libreoffice-gtk3 hunspell-en-us hyphen-en-us
plocate gamemode rfkill
EOF

INC=config/includes.chroot
mkdir -p $INC/opt/tenketsu $INC/usr/local/bin $INC/usr/share/xsessions $INC/etc/xdg/openbox $INC/usr/share/themes/Tenketsu \
         $INC/etc/lightdm/lightdm.conf.d $INC/etc/skel/.config/tenketsu $INC/usr/share/applications $INC/etc
cp -r "$SRC/shell" $INC/opt/tenketsu/shell
cp -r "$SRC/search" $INC/opt/tenketsu/search
echo "${VERSION}.$(date +%Y%m%d)" > $INC/opt/tenketsu/VERSION
[ -f "$SRC/search/index.db" ] && cp "$SRC/search/index.db" $INC/opt/tenketsu/search/index.db || true
chmod +x $INC/opt/tenketsu/shell/bin/* $INC/opt/tenketsu/shell/shelld.py
install -m755 "$SRC/os/session/tenketsu-session" $INC/usr/local/bin/tenketsu-session
install -m755 "$SRC/os/session/tk-super" $INC/usr/local/bin/tk-super
ln -sf /opt/tenketsu/shell/bin/tk-app $INC/usr/local/bin/tk-app
ln -sf /opt/tenketsu/shell/bin/tk-cmd $INC/usr/local/bin/tk-cmd
cp "$SRC/os/session/tenketsu.desktop" $INC/usr/share/xsessions/tenketsu.desktop
cp "$SRC/os/openbox/tenketsu-rc.xml" $INC/etc/xdg/openbox/tenketsu-rc.xml
cp -r "$SRC/os/theme/openbox-3" $INC/usr/share/themes/Tenketsu/
cp "$SRC"/shell/apps/*.desktop $INC/usr/share/applications/
mkdir -p $INC/usr/share/icons/hicolor/scalable/apps && cp "$SRC"/shell/ui/icons/*.svg $INC/usr/share/icons/hicolor/scalable/apps/
mkdir -p $INC/usr/share/backgrounds/tenketsu $INC/usr/share/plymouth/themes
cp "$SRC"/os/theme/wallpapers/*.jpg $INC/usr/share/backgrounds/tenketsu/
cp -r "$SRC/os/theme/plymouth/tenketsu" $INC/usr/share/plymouth/themes/
mkdir -p $INC/usr/share/tenketsu $INC/etc/skel/.config/neofetch $INC/usr/share/tenketsu/calamares
mkdir -p $INC/usr/share/sounds/tenketsu $INC/usr/share/grub/themes $INC/etc/xdg/dunst
cp "$SRC"/os/theme/sounds/*.wav $INC/usr/share/sounds/tenketsu/
cp -r "$SRC/os/theme/grub" $INC/usr/share/grub/themes/tenketsu
cp "$SRC/os/theme/dunstrc" $INC/etc/xdg/dunst/dunstrc
install -m755 "$SRC/os/theme/notify-sound.sh" $INC/usr/share/tenketsu/notify-sound.sh
cp "$SRC/os/theme/branding/logo.txt" $INC/usr/share/tenketsu/logo.txt
cp "$SRC/os/theme/branding/neofetch.conf" $INC/etc/skel/.config/neofetch/config.conf
cp "$SRC"/os/theme/branding/calamares-*.png "$SRC/os/theme/branding/show.qml" $INC/usr/share/tenketsu/calamares/
# every app (not just ours) gets the dark Tenketsu look
mkdir -p $INC/etc/gtk-3.0 $INC/etc/skel/.config/gtk-3.0
cat > $INC/etc/gtk-3.0/settings.ini <<'EOG'
[Settings]
gtk-application-prefer-dark-theme=1
gtk-theme-name=Adwaita-dark
gtk-icon-theme-name=Papirus-Dark
gtk-font-name=Inter 10
gtk-cursor-theme-name=Adwaita
EOG
cp $INC/etc/gtk-3.0/settings.ini $INC/etc/skel/.config/gtk-3.0/settings.ini
printf 'gtk-theme-name="Adwaita-dark"
gtk-icon-theme-name="Papirus-Dark"
gtk-font-name="Inter 10"
' > $INC/etc/skel/.gtkrc-2.0
# privacy: encrypted DNS (DNS-over-TLS to Quad9, which doesn't log IPs), random Wi-Fi MAC, no telemetry
mkdir -p $INC/etc/systemd/resolved.conf.d $INC/etc/NetworkManager/conf.d
cat > $INC/etc/systemd/resolved.conf.d/tenketsu-privacy.conf <<'EOG'
[Resolve]
DNS=9.9.9.9#dns.quad9.net 149.112.112.112#dns.quad9.net 2620:fe::fe#dns.quad9.net
FallbackDNS=1.1.1.1#cloudflare-dns.com
DNSOverTLS=opportunistic
DNSSEC=allow-downgrade
EOG
# at every boot, point /etc/resolv.conf at systemd-resolved (live-build may restore its own copy at the end)
mkdir -p $INC/etc/tmpfiles.d
echo 'L+ /etc/resolv.conf - - - - ../run/systemd/resolve/stub-resolv.conf' > $INC/etc/tmpfiles.d/tenketsu-resolv.conf
cat > $INC/etc/NetworkManager/conf.d/00-tenketsu-privacy.conf <<'EOG'
[device]
wifi.scan-rand-mac-address=yes
[connection]
wifi.cloned-mac-address=stable
ethernet.cloned-mac-address=stable
connection.stable-id=${CONNECTION}/${BOOT}
[main]
dns=systemd-resolved
EOG

cat > $INC/etc/lightdm/lightdm.conf.d/50-tenketsu.conf <<'EOF'
[Seat:*]
user-session=tenketsu
autologin-session=tenketsu
autologin-user=tenketsu
autologin-user-timeout=0
greeter-session=lightdm-gtk-greeter
EOF
mkdir -p $INC/etc/lightdm && cat > $INC/etc/lightdm/lightdm-gtk-greeter.conf <<'EOF'
[greeter]
background=/usr/share/backgrounds/tenketsu/aurora-teal.jpg
default-user-image=/usr/share/icons/hicolor/scalable/apps/tenketsu-one.svg
theme-name=Adwaita-dark
icon-theme-name=Papirus-Dark
font-name=Inter 11
clock-format=%a %d %b, %H:%M
EOF
cat > $INC/etc/os-release.tenketsu <<EOF
PRETTY_NAME="Tenketsu OS ${VERSION} Genesis"
NAME="Tenketsu OS"
VERSION_ID="${VERSION}"
VERSION="${VERSION} (Genesis)"
VERSION_CODENAME=bookworm
TENKETSU_CODENAME=genesis
ID=tenketsu
ID_LIKE=debian
HOME_URL="https://dattebayostorm-jpg.github.io/"
EOF
echo '{"setup_done": false}' > $INC/etc/skel/.config/tenketsu/shell.json
if [ "$EDITION" = "one" ]; then
  mkdir -p $INC/etc/xdg/autostart && cat > $INC/etc/xdg/autostart/tenketsu-one-firstrun.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Set up Tenketsu One
Exec=sh -c '[ -e "$HOME/.config/tenketsu/one-setup-done" ] || { touch "$HOME/.config/tenketsu/one-setup-done"; xfce4-terminal --title "Setting up Tenketsu One" -e "bash -c \"curl -fsSL https://github.com/dattebayostorm-jpg/tenketsu-one/releases/latest/download/install.sh | bash; read -p Done.\""; }'
EOF
fi

cat > config/hooks/normal/9000-tenketsu.hook.chroot <<'EOF'
#!/bin/sh
set -e
# branding: os-release, issue, lsb
cp /etc/os-release.tenketsu /usr/lib/os-release && rm -f /etc/os-release && ln -s ../usr/lib/os-release /etc/os-release
echo "Tenketsu OS \n \l" > /etc/issue
sed -i 's/^GRUB_DISTRIBUTOR=.*/GRUB_DISTRIBUTOR="Tenketsu OS"/' /etc/default/grub 2>/dev/null || true
mkdir -p /etc/default/grub.d
cat > /etc/default/grub.d/tenketsu.cfg <<'EOM'
GRUB_DISTRIBUTOR="Tenketsu OS"
GRUB_THEME="/usr/share/grub/themes/tenketsu/theme.txt"
GRUB_GFXMODE=1920x1080,1366x768,auto
GRUB_TIMEOUT=3
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"
EOM
# only Tenketsu's name where people look (credits live in Settings → About → Legal)
printf 'Tenketsu OS
' > /etc/issue.net
printf '
Welcome to Tenketsu OS. Press Super for apps; type "help" in Help for guides.

' > /etc/motd
cat > /etc/lsb-release <<'EOM'
DISTRIB_ID=Tenketsu
DISTRIB_RELEASE=1.0
DISTRIB_CODENAME=genesis
DISTRIB_DESCRIPTION="Tenketsu OS 1.0 Genesis"
EOM
[ -d /etc/calamares/branding/debian ] && sed -i 's/Debian GNU\/Linux/Tenketsu OS/g; s/Debian/Tenketsu OS/g' /etc/calamares/branding/debian/branding.desc || true
for f in /usr/share/applications/install-debian.desktop /etc/xdg/autostart/*.desktop; do [ -f "$f" ] && sed -i 's/Debian/Tenketsu OS/g' "$f" || true; done
# default terminal + default session
update-alternatives --set x-terminal-emulator /usr/bin/xfce4-terminal.wrapper 2>/dev/null || true
update-alternatives --install /usr/share/xsessions/default.desktop default.desktop /usr/share/xsessions/tenketsu.desktop 90 || true
# folders open in Thunar, web links in Chromium
mkdir -p /etc/xdg && cat > /etc/xdg/mimeapps.list <<'EOM'
[Default Applications]
inode/directory=thunar.desktop
x-scheme-handler/http=chromium.desktop
x-scheme-handler/https=chromium.desktop
text/html=chromium.desktop
EOM
# chromium: Tenketsu Search as default search + homepage
mkdir -p /etc/chromium/policies/managed && cat > /etc/chromium/policies/managed/tenketsu.json <<'EOM'
{"DefaultSearchProviderEnabled": true, "DefaultSearchProviderName": "Tenketsu Search",
 "DefaultSearchProviderSearchURL": "http://127.0.0.1:18790/?q={searchTerms}",
 "DefaultSearchProviderSuggestURL": "", "HomepageLocation": "http://127.0.0.1:18790/", "RestoreOnStartup": 4,
 "RestoreOnStartupURLs": ["http://127.0.0.1:18790/"], "MetricsReportingEnabled": false, "PromotionalTabsEnabled": false, "BookmarkBarEnabled": false,
 "DnsOverHttpsMode": "automatic", "DnsOverHttpsTemplates": "https://dns.quad9.net/dns-query", "BackgroundModeEnabled": false,
 "UrlKeyedAnonymizedDataCollectionEnabled": false, "SpellCheckServiceEnabled": false, "SearchSuggestEnabled": false}
EOM
# calamares branding text
if [ -d /etc/calamares/branding/debian ]; then
  sed -i 's/Debian GNU\/Linux/Tenketsu OS/g; s/productName:.*/productName:         "Tenketsu OS"/; s/shortProductName:.*/shortProductName:    "Tenketsu"/' /etc/calamares/branding/debian/branding.desc || true
fi
sed -i 's/Install Debian/Install Tenketsu OS/; s/^Icon=.*/Icon=tenketsu-one/' /usr/share/applications/install-debian.desktop 2>/dev/null || true
# security updates install by themselves every day
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOM'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
EOM
# firewall on by default: nothing from outside can connect in
ufw default deny incoming >/dev/null 2>&1 || true
ufw default allow outgoing >/dev/null 2>&1 || true
sed -i 's/^ENABLED=.*/ENABLED=yes/' /etc/ufw/ufw.conf 2>/dev/null || true
# Microsoft core fonts (Arial, Times New Roman…) so Word/PowerPoint files look right
echo "ttf-mscorefonts-installer msttcorefonts/accepted-mscorefonts-eula select true" | debconf-set-selections
apt-get install -y ttf-mscorefonts-installer || true
# Tenketsu Office: LibreOffice underneath, our names in the launcher, no splash screen
for d in libreoffice-writer libreoffice-calc libreoffice-impress libreoffice-startcenter libreoffice-math libreoffice-draw libreoffice-base; do
  f=/usr/share/applications/$d.desktop; [ -f "$f" ] && echo "NoDisplay=true" >> "$f" || true
done
for f in /etc/libreoffice/sofficerc /usr/lib/libreoffice/program/sofficerc; do [ -f "$f" ] && sed -i 's/^Logo=.*/Logo=0/' "$f" || true; done
# no telemetry, ever
apt-get purge -y popularity-contest reportbug 2>/dev/null || true
# installer branding: our logo, banner and slides
if [ -d /etc/calamares/branding/debian ]; then
  B=/etc/calamares/branding/debian
  for f in logo.png languages.png; do [ -f "$B/$f" ] && cp /usr/share/tenketsu/calamares/calamares-logo.png "$B/$f"; done
  for f in welcome.png; do [ -f "$B/$f" ] && cp /usr/share/tenketsu/calamares/calamares-welcome.png "$B/$f"; done
  cp /usr/share/tenketsu/calamares/show.qml "$B/show.qml"
  sed -i 's/^\(\s*\)productUrl:.*/\1productUrl:          https:\/\/dattebayostorm-jpg.github.io\//; s/^\(\s*\)supportUrl:.*/\1supportUrl:          https:\/\/github.com\/dattebayostorm-jpg\/tenketsu-one\/issues/' "$B/branding.desc" || true
fi
# installer: full-disk encryption available on the automatic partitioning page
for f in /etc/calamares/modules/partition.conf /usr/share/calamares/modules/partition.conf; do
  [ -f "$f" ] && { grep -q '^enableLuksAutomatedPartitioning' "$f" && sed -i 's/^enableLuksAutomatedPartitioning.*/enableLuksAutomatedPartitioning: true/' "$f" || echo 'enableLuksAutomatedPartitioning: true' >> "$f"; } || true
done
systemctl enable systemd-resolved 2>/dev/null || true
# server tools are installed but OFF until the user turns them on in Settings
systemctl disable ssh.service cockpit.socket 2>/dev/null || true
# Wireshark without root (the user is added to the group by Calamares/live-config via EXTRA groups below)
echo "wireshark-common wireshark-common/install-setuid boolean true" | debconf-set-selections || true
# thousands more apps: Flathub
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo || true
# hide tools that aren't apps for normal people from the launcher
for d in light-locker-settings ibus-setup org.freedesktop.IBus.Setup im-config redshift redshift-gtk blueman-adapters gufw          picom display-im6.q16 vim htop thunar-bulk-rename thunar-settings xfce4-terminal-settings org.xfce.mousepad-settings          nm-connection-editor pavucontrol lxpolkit debian-uxterm debian-xterm xterm uxterm org.xfce.mousepad-settings; do
  f=/usr/share/applications/$d.desktop
  [ -f "$f" ] && echo "NoDisplay=true" >> "$f" || true
done
# plymouth: simple dark spinner
plymouth-set-default-theme -R tenketsu 2>/dev/null || plymouth-set-default-theme tenketsu 2>/dev/null || true
# live user gets the installer on the desktop dock
python3 - <<'EOP'
import json
p = "/etc/skel/.config/tenketsu/shell.json"
c = json.load(open(p))
c["dock"] = ["tenketsu-one", "tk-search", "tk-files", "tk-docs", "xfce4-terminal", "chromium", "tk-settings", "tk-store", "tk-help", "install-debian"]
json.dump(c, open(p, "w"))
EOP
EOF
chmod +x config/hooks/normal/9000-tenketsu.hook.chroot

# boot menu title
mkdir -p config/bootloaders
for b in grub-pc grub-efi isolinux syslinux syslinux_common; do
  [ -d /usr/share/live/build/bootloaders/$b ] && cp -r /usr/share/live/build/bootloaders/$b config/bootloaders/ || true
done
{ grep -rl "Debian" config/bootloaders 2>/dev/null || true; } | xargs -r sed -i 's/Debian GNU\/Linux/Tenketsu OS/g; s/Live system/Tenketsu OS/g' || true
# our own boot splash (replaces the Debian one) in every bootloader that has one
for f in $(find config/bootloaders -name 'splash.svg*' 2>/dev/null); do cp "$SRC/os/theme/splash.svg" "$f"; done
find config/bootloaders -name 'splash.png' 2>/dev/null | while read -r f; do
  rsvg-convert -w 640 -h 480 "$SRC/os/theme/splash.svg" -o "$f" 2>/dev/null || convert "$SRC/os/theme/splash.svg" "$f" 2>/dev/null || true
done
grep -rl "Debian" config/bootloaders 2>/dev/null | xargs -r sed -i 's/Debian GNU\/Linux/Tenketsu OS/g; s/Debian/Tenketsu OS/g' || true
# isolinux: auto-boot after 5 seconds
for f in config/bootloaders/isolinux/isolinux.cfg config/bootloaders/syslinux/syslinux.cfg; do
  if [ -f "$f" ]; then sed -i 's/^timeout .*/timeout 50/' "$f"; grep -q '^timeout' "$f" || echo "timeout 50" >> "$f"; fi
done
for f in config/bootloaders/grub-pc/config.cfg config/bootloaders/grub-efi/config.cfg; do
  if [ -f "$f" ]; then echo "set timeout=5" >> "$f"; fi
done

lb build 2>&1 | tee build.log | grep -E "^P:|^E:|error" || true
ISO=$(ls "$WORK"/*.iso 2>/dev/null | head -1)
[ -n "$ISO" ] || { tail -80 build.log; echo "ISO build failed"; exit 1; }
mkdir -p "$SRC/out" && mv "$ISO" "$SRC/out/" && ls -lh "$SRC/out/"
