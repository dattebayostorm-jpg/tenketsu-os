# Tenketsu OS vs Ubuntu vs Kali vs Arch vs Oracle Linux

Honest, feature by feature (2 Dec 2026). ✅ = has it · ➖ = partly / via add-on · ❌ = no.
"Tested" = checked automatically in a virtual machine on every build. "Untested" = built in, not yet tried on real hardware.

| Feature | Tenketsu OS | Ubuntu | Kali | Arch | Oracle Linux |
|---|---|---|---|---|---|
| Easy graphical installer | ✅ Calamares | ✅ | ✅ | ❌ (manual / archinstall) | ✅ |
| Try live from USB before installing | ✅ tested | ✅ | ✅ | ➖ | ❌ |
| Full-disk encryption at install | ✅ (Calamares LUKS, untested) | ✅ | ✅ | ✅ manual | ✅ |
| Own desktop environment | ✅ Tenketsu Shell (tested) | ✅ GNOME | ➖ Xfce | ❌ (you pick) | ➖ GNOME |
| App launcher + web search + AI in one bar | ✅ tested | ➖ | ❌ | ❌ | ❌ |
| **AI assistant built into the OS** | ✅ Tenketsu One | ❌ | ❌ | ❌ | ❌ |
| **Own search engine built in** | ✅ Tenketsu Search (tested) | ❌ | ❌ | ❌ | ❌ |
| Native app store | ✅ Store (curated + Flathub + Snap) | ✅ Snap | ❌ | ❌ | ❌ |
| Flathub (thousands of apps) | ✅ | ➖ add-on | ➖ add-on | ➖ add-on | ➖ add-on |
| Snap Store | ✅ (untested) | ✅ | ❌ | ➖ AUR | ❌ |
| **AUR (Arch User Repository)** | ✅ Arch box + yay (untested) | ❌ | ❌ | ✅ | ❌ |
| **Kali security tools (600+)** | ✅ Security Lab, in a container (untested) | ➖ few | ✅ | ➖ BlackArch | ❌ |
| Automatic security updates | ✅ daily | ✅ | ❌ | ❌ | ✅ |
| Updates page in Settings | ✅ | ✅ | ❌ | ❌ | ➖ |
| Additional drivers (NVIDIA) page | ✅ (untested) | ✅ | ❌ | ❌ | ❌ |
| Wi-Fi firmware for common laptops | ✅ | ✅ | ✅ | ➖ | ➖ |
| Bluetooth, printers | ✅ (untested) | ✅ | ✅ | ➖ | ✅ |
| Displays / multi-monitor page | ✅ (untested) | ✅ | ➖ | ❌ | ✅ |
| Night light | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Telugu / Hindi / Indian-language typing out of the box** | ✅ (Alt+Shift) | ➖ setup needed | ❌ | ❌ | ❌ |
| Firewall on by default | ✅ ufw | ❌ off | ❌ | ❌ | ✅ firewalld |
| Mandatory access control | ✅ AppArmor | ✅ AppArmor | ✅ | ➖ | ✅ SELinux |
| Audit logging | ✅ auditd | ➖ | ➖ | ➖ | ✅ |
| Web admin dashboard | ✅ Cockpit (off until you switch it on) | ➖ | ❌ | ❌ | ✅ Cockpit |
| SSH server toggle | ✅ in Settings | ➖ | ✅ | ➖ | ✅ |
| LVM disks | ✅ | ✅ | ✅ | ✅ | ✅ |
| Containers (podman / distrobox) | ✅ | ➖ | ➖ | ✅ | ✅ podman |
| Lock screen | ✅ light-locker | ✅ | ✅ | ➖ | ✅ |
| Screenshot + screen recorder | ✅ | ✅ | ✅ | ➖ | ➖ |
| Matching phone launcher | ✅ Tenketsu Launcher | ❌ | ❌ | ❌ | ❌ |
| Live kernel patching (no reboot) | ❌ | ➖ Livepatch | ❌ | ❌ | ✅ Ksplice |
| Newest kernel for brand-new laptops | ❌ (Debian 12 kernel 6.1) | ✅ HWE | ✅ | ✅ | ➖ UEK |
| Rolling release | ➖ via Arch box + Flathub | ❌ | ✅ | ✅ | ❌ |
| Paid enterprise support | ❌ | ✅ | ❌ | ❌ | ✅ |
| Huge docs / community (Arch Wiki, Ask Ubuntu) | ❌ (new) | ✅ | ✅ | ✅ | ✅ |
| Tested on millions of real machines | ❌ (VM only so far) | ✅ | ✅ | ✅ | ✅ |

**Where Tenketsu OS is ahead on features:** it's the only one with an AI assistant built in, its own search engine, Indian-language typing ready, and a matching phone launcher. It's also the only one that combines Ubuntu-style ease, Kali's tools, Arch's AUR and Oracle-style server tools in one system.

**Where it's behind (the next jobs):**
1. Newer kernel for brand-new laptops (bookworm-backports).
2. Live kernel patching.
3. Real-hardware testing, i.e. real people using it.
4. Docs and a community.
