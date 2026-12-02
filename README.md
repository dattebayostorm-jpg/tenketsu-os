# Tenketsu OS 1.0 Genesis (preview)

A desktop operating system by **Tenketsu Systems**, with its own desktop, its own search engine, office apps, and an AI that uses the computer for you. Private by default.

**⬇ Download:** [tenketsu-os-1.0.iso](https://github.com/dattebayostorm-jpg/tenketsu-os/releases/download/v1.0-preview/tenketsu-os-1.0.iso) (1.8 GB) ·
[with Tenketsu One](https://github.com/dattebayostorm-jpg/tenketsu-os/releases/download/v1.0-preview/tenketsu-os-1.0-with-tenketsu-one.iso) ·
[Android launcher (APK)](https://github.com/dattebayostorm-jpg/tenketsu-os/releases/download/launcher-v1.0/TenketsuLauncher-1.0.apk)

> **Preview:** it's built and tested automatically in a virtual machine on every change, but it hasn't been tested on many real laptops yet.
> Try it **live from a USB stick** first. Installing replaces what's on the disk you choose.

## What's inside
- **Tenketsu Shell**: home screen, launcher (press Super), dock *or* Windows-style taskbar, quick settings, notifications, 4 workspaces, weather.
- **Tenketsu Search**: our own crawler, index and ranking, with instant answers, spelling fixes, Images and News tabs.
- **Tenketsu Office**: Docs, Sheets and Slides (open/save .docx, .xlsx, .pptx).
- **Store**: curated apps + Flathub + Snap, plus Windows apps via Bottles and the AUR via the Arch box.
- **Security Lab**: Kali tools in a safe container, for your own devices, CTFs and authorized testing only.
- **Privacy**: no telemetry, encrypted DNS, random Wi-Fi address, firewall on, full-disk encryption at install where **only you hold the key**.
- Telugu, Hindi and 6 more Indian languages for typing out of the box. Accessibility, backups, drivers, 20 Settings pages.
- **Tenketsu One**: the AI assistant, built in.

## How to try it
1. Write the ISO to a USB stick with [Rufus](https://rufus.ie) or [balenaEtcher](https://etcher.balena.io).
2. Restart and boot from the USB (F12 / F9 / Esc at startup).
3. Try it live. To install, open **Install Tenketsu OS** from the dock.

Or try it in VirtualBox / QEMU with 4 GB RAM.

## Built on
Tenketsu OS uses the Linux kernel and the Debian base system. Credits and licences are in Settings → About → Legal & credits.
Our own kernel, written from scratch, is growing at [tenketsu-kernel](https://github.com/dattebayostorm-jpg/tenketsu-kernel).

## Repo
`shell/` desktop + apps · `search/` search engine · `os/` session, themes, branding · `android/` launcher · `build.sh` ISO build ·
`.github/workflows/` build + boot-test in QEMU. Found a bug? [Open an issue](https://github.com/dattebayostorm-jpg/tenketsu-os/issues).
