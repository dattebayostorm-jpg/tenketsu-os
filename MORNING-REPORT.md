# Overnight build — 30 Nov → 1 Dec 2026

Everything is in the **private** repo https://github.com/dattebayostorm-jpg/tenketsu-os (nothing public yet).

## 1. Tenketsu OS (laptops/PCs) — WORKS, boots, tested
- A real bootable OS: `tenketsu-os-1.0.iso` (1.3 GB) on the **v1.0-preview** release.
  Second edition `…-with-tenketsu-one.iso` sets up Tenketsu One on first login.
- Base: Debian 12 (Linux kernel + drivers + Wi-Fi firmware). Everything you SEE is ours:
  - **Tenketsu Shell** (our desktop environment): top bar with clock/calendar/Wi-Fi/sound/battery,
    quick-settings panel (Wi-Fi list + connect, volume, brightness, lock/sleep/restart/shut down),
    home screen (greeting, search bar, system meters, Tenketsu One card), dock with running-app dots,
    full-screen launcher on the **Super** key (search apps, search the web, ask Tenketsu One), 5 colour themes.
  - Built-in apps: **Files**, **Settings** (appearance, dock, network, sound, Tenketsu One, about), **Store**
    (29 curated apps: LibreOffice, VLC, GIMP, GeoGebra, games…), **Tenketsu Search**.
  - Our window theme, shortcuts (Super+T terminal, Super+E files, Super+←/→ snap, Print = screenshot),
    Tenketsu branding in boot/OS name, Chromium set to use Tenketsu Search by default.
  - **Installer** ("Install Tenketsu OS", Calamares) to put it on the hard disk.
- Tested automatically on every change (virtual machine): boots, logs in by itself, desktop fills the screen,
  Super opens the launcher, typing finds apps, Terminal opens, dock shows running apps,
  web search inside the OS → Tenketsu Search gives 204 results for "linux", Settings (Super+I) and Files (Super+E) open.
  Screenshots: test-shots/os/ and on the release. Bugs found + fixed overnight: live user missing, login loop,
  desktop window framing/offset, read-only search index, hidden junk apps.
- Try it: write the ISO to a USB stick (Rufus / balenaEtcher) → boot from USB → try live → Install.
  ⚠️ Installing replaces what's on the disk you pick — try it live first, or in VirtualBox.

## 2. Tenketsu Search — WORKS, our own engine
- From scratch: polite crawler (robots.txt, 1 request/site/second), inverted index (SQLite),
  BM25F ranking (title/URL/body/anchor-text fields) + PageRank, snippets with highlights, suggestions.
- Local index on your laptop: ~30,000 pages from ~1,650 sites (7 am) and still crawling (runs ~20 h).
  Answers in ~20–200 ms. e.g. "space exploration" → Wikipedia, ISRO, NASA.
- Start it: double-click `tenketsu-search\Start Tenketsu Search.cmd` → http://127.0.0.1:18790
- Built into Tenketsu OS (ships with a starter index) and into **Tenketsu One** as a search source
  (used when DuckDuckGo/Bing/Brave fail). Core tests still 12/12.
- Honest limit: Google has billions of pages; ours has thousands. It grows the longer the crawler runs.
  To be public on the internet it needs a server (not set up).

## 3. Tenketsu Launcher (phones) — WORKS, tested on Android 14
- `TenketsuLauncher-1.0.apk` (28 KB!) on the **launcher-v1.0** release.
- Home screen with big clock, greeting, animated aurora wallpaper, search (apps + web), "✦ Ask" → Tenketsu One app,
  dock (auto-picks phone/messages/camera/browser), swipe up = all apps, swipe down = notifications,
  long-press = settings (accent colour, name, PC address so phone searches use YOUR Tenketsu Search), app menu (dock/info/uninstall).
- Honest note: on phones this is a launcher (home screen), not a whole new Android. A full phone OS needs
  per-phone builds (LineageOS-style) — a much bigger, phone-specific job.

## Not done / not verified
- Not tested on real hardware yet (only VMs/emulator). Wi-Fi/brightness need a real laptop to check.
- The Calamares installer wasn't run end-to-end in the test (it would wipe a disk; do it in VirtualBox first).
- Boot-menu splash still says "Debian" in one place.
- Nothing published publicly; website not updated with OS/launcher (do that after you try it).
