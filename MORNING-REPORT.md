# Morning report — 2 Dec 2026

## Tenketsu OS: features from Ubuntu + Kali + Arch + Oracle Linux
New ISO on the **v1.0-preview** release (1.5 GB, built and boot-tested in a virtual machine):
- **Boot screen** is ours now (no Debian name). **Linux 6.12** kernel (was 6.1), so newer laptops work.
- **Settings now has 15 pages:** Appearance, Dock, Network, Sound & brightness, **Displays** (resolution, mirror/extend, night light),
  **Bluetooth & printers** (+ screenshot, screen recorder), **Language & keyboard** (Telugu/Hindi/Tamil/Kannada/Malayalam/
  Bengali/Marathi typing, Alt+Shift to switch), **Date & time**, **Updates**, **Drivers** (NVIDIA, Ubuntu-style),
  **Remote & server** (SSH, Cockpit web dashboard, both off by default), **Privacy & security** (firewall, password, lock), Tenketsu One, About.
- **Store**: our curated apps + **Flathub** (thousands) + **Snap Store**.
- **Security Lab** app: Kali Linux tools (top-10, web, wireless, passwords, forensics, reverse engineering…) in a container,
  plus the **Arch box** with the **AUR** (yay). Shows the "only with permission" rules first.
- Security on by default: firewall (ufw), AppArmor, audit logs, daily automatic security updates, a working lock screen.
- Comparison table: `COMPARISON.md`.

## Tenketsu Search 2.0
- **Instant answers**: maths (`15% of 2400` → 360), units (`5 km to miles`), time anywhere (`time in tokyo`),
  and a Wikipedia answer box (`what is india`).
- **Did you mean + autocorrect**: `pyhton tutorial` → shows Python Tutorial results.
- **Images** and **News** tabs. The crawler now saves pictures (6,700+ so far) and re-checks news sites every hour.
- **Telugu / Hindi words fixed** (they used to split into single letters). `తెలుగు` → Telugu Wikipedia.
- **About 20x faster**: 12–43 ms per search (was ~900 ms).
- Index: about 58,000 pages from about 2,200 sites, still growing.

## Not tested yet (honest)
- Inside the VM test I only checked boot, desktop, launcher, apps, Settings opening, search and Files.
  Not clicked yet: Security Lab setup (it downloads Kali), Arch box, Flathub/Snap installs, Bluetooth, printers, drivers, the installer.
- Not tried on a real laptop yet.
