# Tenketsu OS

A Linux-based operating system by Tenketsu Systems, with its own desktop (Tenketsu Shell), its own search engine
(Tenketsu Search) and Tenketsu One built in as the system AI.

- `shell/` — Tenketsu Shell: the desktop environment (top bar, dock, launcher, quick settings, widgets) and built-in apps
  (Files, Settings, Store). Backend `shelld.py` (Python stdlib) + web UI.
- `search/` — Tenketsu Search: our own crawler, inverted index, BM25F + PageRank ranking, and search page.
- `os/` — session, Openbox window-manager config and theme.
- `build.sh` — builds the bootable ISO (Debian 12 base, live + Calamares installer). Editions: `standard`, `one`.
- `.github/workflows/build.yml` — builds both ISOs on GitHub, boots them in QEMU and saves screenshots.

Boot the ISO from a USB stick (write it with Rufus/balenaEtcher), try it live, then "Install Tenketsu OS".
