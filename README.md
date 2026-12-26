<p align="center">
  <img src="assets/vice-screens/banner.png" alt="Vice Custom: GTA VI Story Save Editor for Windows, macOS, Linux, PS5 & Xbox" width="100%">
</p>

<h1 align="center">Vice Custom</h1>

<p align="center">
  <a href="https://github.com/NexusRisen/Vice-Custom/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/NexusRisen/Vice-Custom?style=flat-square&labelColor=0f1422&color=ff2a85"></a>
  <a href="https://vicecustom.net"><img alt="Website" src="https://img.shields.io/badge/Website-vicecustom.net-26e6d8?style=flat-square&labelColor=0f1422"></a>
  <a href="https://vicecustom.net/releases.php"><img alt="VirusTotal Verified" src="https://img.shields.io/badge/VirusTotal-Verified%20Clean-34d399?style=flat-square&labelColor=0f1422"></a>
  <a href="https://discord.gg/vicecustom"><img alt="Discord Support" src="https://img.shields.io/badge/Discord-discord.gg%2Fvicecustom-5865F2?style=flat-square&logo=discord&logoColor=white&labelColor=0f1422"></a>
  <a href="https://github.com/NexusRisen/Vice-Custom"><img alt="GitHub stars" src="https://img.shields.io/github/stars/NexusRisen/Vice-Custom?style=flat-square&labelColor=0f1422&color=ffb443"></a>
  <a href="LICENSE"><img alt="Licence: GPL-3.0" src="https://img.shields.io/badge/licence-GPL--3.0-ff5e5b?style=flat-square&labelColor=0f1422"></a>
  <br>
  <a href="#xbox-cloud-and-other-platforms"><img alt="Platforms: Windows, macOS, Linux, PS5, Xbox, VODKA, VIctory, Whiplash" src="https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20PS5%20%7C%20Xbox%20%7C%20VODKA%20%7C%20VIctory%20%7C%20Whiplash-161d30?style=flat-square&labelColor=0f1422"></a>
</p>

<p align="center">
  <a href="https://github.com/NexusRisen/Vice-Custom/releases/latest"><b>Download (Windows / macOS / Linux)</b></a> &nbsp;·&nbsp;
  <a href="https://vicecustom.net/why-vice-custom"><b>Why Vice Custom?</b></a> &nbsp;·&nbsp;
  <a href="https://vicecustom.net"><b>Website</b></a> &nbsp;·&nbsp;
  <a href="https://vicecustom.net/jb"><b>Vice Custom JB</b></a> &nbsp;·&nbsp;
  <a href="https://vicecustom.net/host"><b>Host a PS5 Worker</b></a> &nbsp;·&nbsp;
  <a href="https://vicecustom.net/showcase"><b>Community Showcase</b></a> &nbsp;·&nbsp;
  <a href="https://discord.gg/vicecustom"><b>Discord Support</b></a> &nbsp;·&nbsp;
  <a href="CREDITS.md"><b>Credits</b></a> &nbsp;·&nbsp;
  <a href="NOTICE"><b>Notice &amp; Licence</b></a>
</p>

> [!IMPORTANT]
> **Vice Custom** is an independent modified version of Save Garage maintained by **NexusRisen** at [NexusRisen/Vice-Custom](https://github.com/NexusRisen/Vice-Custom). It is **not** the official Save Garage release and is not made, checked, or supported by NotHGM.
>
> Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage) · [Support Save Garage](https://savegarage.dev/support)

**Vice Custom** is a free, open-source **GTA VI story-mode save editor** for **Windows, macOS (Apple Silicon & Intel), and Linux (openSUSE, Fedora, Ubuntu, Steam Deck)**. It edits encrypted saves from **PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash** locally on your computer so every header, checksum, and encryption wrapper stays intact.

Every edit touches only the exact values you change and leaves the rest of your save alone. Untouched original saves are automatically backed up before any edit (with 1-click **Restore Original**), and every release is signed with Ed25519 and scanned on **VirusTotal** so you can verify downloads with confidence. See **[Why Vice Custom?](https://vicecustom.net/why-vice-custom)** for a full side-by-side comparison.

## Contents

- [Quick Start](#quick-start) · [What Vice Custom Adds](#what-vice-custom-adds) · [App Screenshots](#app-screenshots)
- [In-Game PS5 Results](#in-game-ps5-results) · [What You Can Edit](#what-you-can-edit) · [Vehicles](#vehicles)
- [Xbox Cloud and Other Platforms](#xbox-cloud-and-other-platforms) · [How PS5 Transfers Work](#how-ps5-transfers-work) · [Vice Custom JB (Jailbroken PS5)](#vice-custom-jb-jailbroken-ps5) · [Host a PS5 Worker (ViceSave)](#host-a-ps5-worker-vicesave)
- [Privacy and 3-Tier Save Backends](#privacy-and-3-tier-save-backends) · [Auto-Updates, VirusTotal & Signature Verification](#auto-updates-virustotal--signature-verification)
- [Good to Know](#good-to-know) · [Troubleshooting](#troubleshooting) · [Linux and Source Builds](#linux-and-source-builds)
- [Support and Discord](#support-and-discord) · [Credits and Licence](#credits-and-licence)

---

## Quick Start

### Windows 10 & 11
1. Grab **`ViceCustom-<version>-Setup.exe`** from [Releases](https://github.com/NexusRisen/Vice-Custom/releases/latest) (or the latest download on [vicecustom.net](https://vicecustom.net)).
   - Prefer portable? Grab **`ViceCustom-<version>-windows-x64.zip`**, unzip it anywhere, and double-click **`ViceCustom.exe`**.
2. Run the installer. It installs for your user account (`%LOCALAPPDATA%\Programs\Vice Custom`) with no admin rights required, adds Start Menu & Desktop shortcuts, and automatically copies over any old Save Garage pairings or backups so you don't have to start over.
3. If Windows SmartScreen pops up on a new build, click **More info** -> **Run anyway**.
4. When Windows Firewall asks (or via the 1-click Firewall button inside the app), allow Python on **Private networks** so your PS5 can talk to your PC.

### macOS (Apple Silicon M1-M4 & Intel)
1. Grab **`ViceCustom-<version>-macos.zip`** (Universal Apple Silicon + Intel, with signed in-app auto-updates) or **`ViceCustom-<version>-macos-arm64.dmg`** (native Apple Silicon `Vice Custom.app`) from [Releases](https://github.com/NexusRisen/Vice-Custom/releases/latest).
2. Unzip and right-click **`Start Vice Custom.command`** -> **Open** -> **Open** once to clear Gatekeeper (or drag `Vice Custom.app` into Applications from the DMG).
3. First launch of `Start Vice Custom.command` creates a private Python virtual environment in `~/Library/Application Support/ViceCustom/venv` (needs Python 3.9+ from python.org or Homebrew).
4. Click **Allow** when macOS asks for **Local Network** access so your Mac can discover and connect to your PS5. Existing Save Garage pairings/backups are copied automatically.

### Linux x64 (openSUSE Leap & Tumbleweed, Fedora, Ubuntu, Debian, Arch & Steam Deck)
1. Grab **`ViceCustom-<version>-linux-x64.tar.gz`** from [Releases](https://github.com/NexusRisen/Vice-Custom/releases/latest) (built with universal `glibc 2.31+` compatibility and tested directly on **openSUSE Leap 15.6**, **openSUSE Tumbleweed**, and **Ubuntu**; includes signed in-app auto-updates; requires `curl`).
2. Extract and run:
   ```sh
   tar -xzf ViceCustom-<version>-linux-x64.tar.gz
   cd ViceCustom
   ./ViceCustom --open
   ```
   Optional: run `./install-desktop.sh` to add a Vice Custom icon to your KDE Plasma, GNOME, XFCE, or SteamOS Desktop application menu.
3. For PS5 Wi-Fi Data Transfer (ports 1004-1006), run the included helper script (auto-detects **`firewalld`** on openSUSE/Fedora and **`ufw`** on Ubuntu/Debian/Mint):
   ```sh
   ./setup-ps5-ports.sh
   ```
   Or manually:
   ```sh
   sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004
   # openSUSE (Leap & Tumbleweed) / Fedora (firewalld):
   sudo firewall-cmd --add-port=1004-1005/tcp --add-port=1006/udp
   # Ubuntu / Debian / Linux Mint (ufw):
   sudo ufw allow 1004:1005/tcp && sudo ufw allow 1006/udp
   ```
   *(Run `./setup-ps5-ports.sh --reset` to set `ip_unprivileged_port_start=1024` back whenever you're done.)*

---

## What Vice Custom Adds

Vice Custom builds on NotHGM's Save Garage save engine and focuses on independent backend reliability, power-user tooling, and save safety:

- **Pro Hex Studio (Built-In 60 FPS Virtualized Hex Editor):** Full-width, ImHex-inspired hex & ASCII editor built right into Vice Custom (no external app needed). Features a 60 FPS virtualized viewport (`16 KB` / `32 KB` / `64 KB` windows), JSAV region navigator & section filter, pinned bookmarks (`★ Pin`), click-to-copy Data Inspector (`LE`/`BE`, `uint8`–`uint64`, `float32`/`64`, `Hex32/JOAAT`, `RGBA8` swatch), multi-byte drag selection with live CRC32, collapsible high-DPI Shannon Entropy & Byte Map waveform, automatic pre-edit `.bak` backups, and `JSAV` + JSON integrity validation.
- **Independent ViceSave PS5 Worker Server & 3-Tier Failover:** Vice Custom runs its own open-community PS5 worker relay server (`vice-worker-v1` async PHP relay + `vicesave-ps5.elf` nodes at [vicecustom.net/host](https://vicecustom.net/host)) that hosts & processes PS5 transfer keys, decrypt, encrypt, and re-sign jobs the exact same way GarlicSaves does — with server-side secret isolation and automatic 3-tier failover (**Vice Custom Server → GarlicSaves → Velocity Save Crypto**).
- **Automatic Pre-Edit Original Backups & 1-Click Restore Original:** Before any edit touches a save, Vice Custom automatically archives an untouched copy of your original unedited save (both locally and mirrored to `Downloads/Vice Custom Saves`) so you can always restore or push back your clean original in one click from **Recent Saves**.
- **1,300+ NPC Swaps, 35 PS5-Tested Body Sliders, Physique Freeze, NPC Chains & Eye Colour:** Swap Lucia & Jason into 1,300+ NPC looks with custom skin tone, hair swap, and face complexion; dial in **35 PS5-tested Body Sliders** with a live 3D mannequin preview; lock character condition with **Physique Freeze** (*No hunger, tiredness, or fitness loss*, PS5-tested); or try curated NPC chains & clothes and Eye Colour kits.
- **3D Garage & Car Studio, Shared / Jason / Lucia Car Ownership, Bulletproof Vehicles & 25 Radio Stations:** Preview parked cars in 3D, assign **Shared / Jason / Lucia** ownership across every garage flow, stack 5-part **Bulletproof Vehicle** armour, tune paint, wheels, stance, body kits, lights, interior, and custom Leonida plates, run one-click fleet actions (**Repair every car**, **Full fuel**, **Clean cars**, **Bigger trunk**), and set any of **25 car radio stations**.
- **Copy to Other Saves (Including Gun Switches) & Reopen Stuck Moses Jobs:** Transfer edits and weapon loadouts cleanly between save slots, and reopen stuck Moses vehicle delivery jobs cleanly.
- **Automated VirusTotal Verification & Ed25519 Signed Releases:** Every release ships with `SHA256SUMS.txt`, an Ed25519 signature (`SHA256SUMS.txt.sig`), and automated VirusTotal scan reports displayed live on [vicecustom.net/releases.php](https://vicecustom.net/releases.php).
- **Pocket Consumables with Official GTA VI In-Game Names (`0..max`):** Set exact counts or max out **Zombix** (`0-5`), **Adrenaline** (`0-3`), **Cigarettes** (`0-40`), **Macizo Cigar** (`0-3`), **Driip Vape** (`0-3`), **Coke Baggie** (`0-5`), **Joint** (`0-3`), and **Vitality / Pure Manifestick** (`0-5`) for Lucia and Jason side-by-side, plus 5 extra catalog consumables when Experimental mode is enabled.
- **30 Leonida Map Regions & 44 Shop Discoveries:** Clear fog and mark individual Leonida map regions as explored (from `Abismo Key` and `Vice Beach` to `Port Gellhorn` and `Watson Bay`), use **Unlock all map except Southwind** for *The Goodtime State* trophy, and toggle all 44 shop and venue markers.
- **Car Trunk Editor (Capacity, Stash Bags & Items):** Resize any vehicle's trunk (`0`, `2`, `4`, `6`, or `10 ★ Max` slots), pack Narcotics and Jewelry stash bags with commodities (Marked Bills T1-T5, Cocaine, Crystal, Weed, Lean, Jewelry up to `x99` per stack) using live dollar targets or 1-click presets, load weapons or consumables, or jump straight into a car's trunk from `Your garages` or the Studio.
- **Redesigned Money UI & BuckMe Pending Sender (`Anonymous` or `Yasmani`):** Organized Money tab with a live Net Worth summary bar, separate **BuckMe Bank Accounts** and **Pocket Cash & Safehouse Stash** sections, capacity meters, and a **Deposit From** picker on BuckMe Pending Deposits (writes Yasmani's real game payout hashes `0x72835a4a` / `0x3a44e6c8` and relabels queued anonymous payouts in place while leaving game-written deposits untouched).
- **Community Showcase & Creator Codes:** Upload custom Lucia & Jason outfits (`VO-XXXX-XXXX`) and modded cars with all upgrades, rims, paint, body kits, and plates (`VV-XXXX-XXXX`) straight from Vice Custom. You get a permanent Creator Code (`VC-XXXX-XXXX`) with no login needed so friends can browse everything you've shared inside the app or on [vicecustom.net/showcase](https://vicecustom.net/showcase) and import it into their save in one click.
- **Offline LAN QR Codes, On-Disk 3D Model Cache & Visual Rim Picker:** Open the editor from your phone/tablet on home Wi-Fi via offline SVG QR codes, cache 3D models locally on disk for instant reloads, and browse 497 Mod Shop rims with live WebP thumbnails.
- **Cross-Platform Builds (Windows, macOS & Linux):** Native Windows `.EXE` + Setup installer (bundled Python + WebView2, animated startup splash, `F11` fullscreen), universal macOS Apple Silicon/Intel auto-updating ZIP + native `.dmg`, and a self-contained Linux x64 / Steam Deck bundle with a desktop menu installer.
- **1-Click PS5 / PS5 JB / Xbox Console Switcher:** A **PS5 | PS5 JB | Xbox** toggle sits in the top bar on every screen, letting you jump between PS5 Data Transfer, **Vice Custom JB** (direct-LAN jailbroken PS5 on Windows, macOS, and Linux), and Xbox Series Cloud saves (Windows) whenever you need to.
- **Streamer Mode (Desktop App):** One toggle in the top bar blurs undressed 3D character previews and swimwear/underwear thumbnails, hides PS5/Xbox LAN IP addresses, console names, PSN Account IDs, Xbox Gamertags/XUIDs, GarlicSaves usernames, local file paths, and redacts IPs inside `Show details` logs.
- **28 WAiNK Magazine Beards, Hairstyles & Makeup Unlocks:** Unlock all 28 magazine-scan barber & salon styles in one click.
- **Quick Boosts & Extra Vehicles:** 5 one-click PS5-safe presets (`Starter God Save`, `Max All Money`, `Max Lucia & Jason`, `Full Ammo & Items`, `Full Map & Radio`), plus extra additions like the **2-Stroke Sanchez**, **Firebug Dominator**, **Hauners Ridgway**, **Pulsebike (Rocket Bike)**, **Calder Dibnah (Yacht)** & 25 drivable watercraft phone calls, and all 6 **Criminal Profile** states with breaking-point controls.

---

## App Screenshots

<p align="center">
  <img src="assets/vice-screens/garage-studio.png" alt="Vice Custom 3D Garage and Car Editor Studio showing Zorrusso supercar, custom Leonida plate, Fuel, Condition, and Car Radio" width="96%">
  <br><b>3D Garage &amp; Car Editor Studio:</b> Spin your actual garage cars in 3D, edit paint, wheels, stance, body kits, custom Leonida plates, Fuel, Condition, and per-car Radio.
</p>

<table>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/hex-editor.png" alt="Vice Custom Pro Hex Studio with 60 FPS virtualized hex grid, JSAV regions, Data Inspector, and Shannon Entropy graph" width="100%"><br><b>Pro Hex Studio (Built-In):</b> 60 FPS virtualized Hex &amp; ASCII editor with JSAV regions, pinned bookmarks, click-to-copy Data Inspector, live CRC32, and Shannon Entropy graph.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/npc-swap.png" alt="Vice Custom 1,300+ NPC Swap for Lucia and Jason with Skin Tone, Hair Swap, and Face Complexion controls" width="100%"><br><b>1,300+ NPC Swaps:</b> Swap Lucia &amp; Jason into 1,300+ NPC looks with custom skin tone, hair swaps, and face complexion controls.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/body-sliders.png" alt="Vice Custom 35 PS5-Tested Body Sliders with live 3D body preview" width="100%"><br><b>35 PS5-Tested Body Sliders:</b> Live interactive 3D body preview plus Physique Freeze (no hunger, tiredness, or fitness loss).</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/teleport-map.png" alt="Vice Custom Interactive Leonida Teleport Map with 1,764 POIs and 114 named landmarks" width="100%"><br><b>Interactive Teleport Map:</b> 2D &amp; 3D Leonida map with 1,764 POIs, 114 landmarks, Skyfall (+1,000 m), and HALO jump.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/studio-editor.png" alt="Vice Custom main save editor showing PS5 and Xbox switcher, Save file toolbar, and Quick Boosts" width="100%"><br><b>Main Save Studio:</b> Top-bar PS5/Xbox switcher, Recent Saves, Streamer Mode, persistent Save/Download buttons, and 1-click Quick Boosts.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/garage-fleet.png" alt="Vice Custom Car Quick Actions Repair every car Full fuel Clean cars Bigger trunk and 25 Car Radio Stations" width="100%"><br><b>Car Quick Actions &amp; 25 Radio Stations:</b> One-click Repair, Full fuel, Clean cars, Bigger 10-slot trunk, and 25 radio stations across your whole garage.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/trunk-editor.png" alt="Vice Custom Car Trunk Editor with 0 to 10 slot capacity and Narcotics and Jewelry stash bags" width="100%"><br><b>Car Trunk Editor:</b> Expand trunks up to 10 slots and pack Narcotics &amp; Jewelry stash bags with commodities up to <code>x99</code> per stack.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/guns-consumables.png" alt="Vice Custom Pocket Consumables with Zombix, Adrenaline, Cigarettes, Macizo Cigar, Driip Vape, Coke Baggie, and 0..max steppers" width="100%"><br><b>Pocket Consumables (0..max):</b> Set exact counts or max Zombix, Adrenaline, Cigarettes, Macizo Cigar, Driip Vape, Coke Baggie, and Joints for Lucia &amp; Jason.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/world-map-regions.png" alt="Vice Custom World Map 30 Leonida Map Regions unlocks with search and explored toggles" width="100%"><br><b>30 Leonida Map Regions:</b> Filter and toggle fog + explored status for every Leonida region individually, or clear all except Southwind.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/world-overview.png" alt="Vice Custom World panel with in-game clock, Health and Armour, Leonida Map, Radio, and Character Skills" width="100%"><br><b>World, Clock &amp; Character Skills:</b> Set in-game time, full Health/Armour, map progress, radio unlocks, and Lucia &amp; Jason's skill rings in one view.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/editor-money.png" alt="Vice Custom redesigned Money and BuckMe Bank Accounts editor with Net Worth KPIs" width="100%"><br><b>Money &amp; BuckMe Accounts:</b> Live Net Worth breakdown, safe tier-aware bank limits, and Yasmani/Anonymous BuckMe pending deposits.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/console-connect.png" alt="Vice Custom Choose your console screen for PS5 and Xbox Series X|S with Streamer Mode toggle" width="100%"><br><b>PS5 &amp; Xbox Connect:</b> Pick your console on launch or switch anytime from the top bar, with live GarlicSaves worker queue tracking.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/magazine-styles.png" alt="Vice Custom WAiNK Magazine Special Beards and Hairstyles unlock panel" width="100%"><br><b>WAiNK Magazine Styles:</b> Unlock all 28 magazine-scan beards, hairstyles, and makeup for Jason and Lucia in one click.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/recent-saves.png" alt="Vice Custom Recent Saves and Downloads modal showing dated backups" width="100%"><br><b>Recent Saves &amp; Downloads:</b> Every saved copy and PS5/Xbox send is archived with date, edits, and 1-click <b>Edit again</b>.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/streamer-mode.png" alt="Vice Custom Streamer Mode privacy settings modal" width="100%"><br><b>Streamer Mode (Desktop App):</b> Blurs undressed 3D models and hides PSN/Xbox IPs, account IDs, and local paths while live.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/windows-installer.png" alt="Vice Custom Windows Setup wizard" width="100%"><br><b>Windows Setup Installer:</b> Standard install with Desktop/Start Menu shortcuts and automatic Save Garage migration.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/vice-screens/splash-loader.png" alt="Vice Custom animated desktop startup splash window" width="100%"><br><b>Desktop Startup Loader:</b> Opens straight into the app window with no command prompt or browser popup.</td>
    <td width="50%" valign="top"><img src="assets/vice-screens/support-tips.png" alt="Support Vice Custom tips dialog" width="100%"><br><b>Free &amp; Open Source:</b> Every feature is unlocked for everyone under GNU GPL v3.</td>
  </tr>
</table>

---

## In-Game PS5 Results

Captured on a real PS5 after pushing a single save to **100.0% completion**, maxing money, filling the garage and compendium, and loading saved outfits for both characters:

<p align="center">
  <img src="docs/media/100pct-completion.jpg" alt="GTA VI Progress and Stats screen showing 100.0% completion" width="88%">
  <br><b>100% completion</b> on the in-game Stats screen: story, optional tasks, gang operations, and every heist category.
</p>

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/media/lucia-outfits-clean.gif" alt="Lucia cycling through saved outfits in game" width="100%"><br><b>Lucia's saved outfits</b> loaded straight into her slots.</td>
    <td width="50%" valign="top"><img src="docs/media/jason-outfits-clean.gif" alt="Jason cycling through saved outfits in game" width="100%"><br><b>Jason's saved outfits</b> loaded straight into his slots.</td>
  </tr>
</table>

<table>
  <tr>
    <td width="33%" valign="top"><img src="docs/media/money-2million.jpg" alt="In-game HUD showing $2,000,000 bank balance" width="100%"><br><b>Money maxed:</b> $2,000,000 spendable in BuckMe.</td>
    <td width="33%" valign="top"><img src="docs/media/vehicles-compendium.jpg" alt="Vehicle compendium pages filled in" width="100%"><br><b>Vehicle compendium</b> filled in.</td>
    <td width="33%" valign="top"><img src="docs/media/rhino-tank-ocean-drive.jpg" alt="Rhino Tank parked on Ocean Drive" width="100%"><br><b>Rhino Tank</b> parked on Ocean Drive.</td>
  </tr>
  <tr>
    <td width="33%" valign="top"><img src="docs/media/collectibles-cards-24.jpg" alt="Collectible cards 24 of 24" width="100%"><br><b>Collectible cards:</b> full 24/24 set.</td>
    <td width="33%" valign="top"><img src="docs/media/activities-72-medals.jpg" alt="Shooting ranges 72 of 72 medals" width="100%"><br><b>Shooting ranges:</b> all 72/72 medals.</td>
    <td width="33%" valign="top"><img src="docs/media/challenges-complete.jpg" alt="Combat challenges complete" width="100%"><br><b>Combat challenges:</b> all complete.</td>
  </tr>
</table>

---

## What You Can Edit

Every section in Vice Custom is clearly tagged as **Tested on PS5**, **Experimental**, or **Can break your save**, so you always know how safe an edit is before clicking Save.

| Area | What it edits | Testing status |
|---|---|---|
| **Money & BuckMe** | Lucia & Jason pocket cash (up to $20,000), BuckMe Checking (matches your tier boxes, up to $2,000,000 spendable on Premium), Family Savings (up to $2,000,000), plus **Make it spendable** and experimental **BuckMe pending deposits** that clear into checking over time. | Cash, Checking, Savings & BuckMe pending tested on PS5 (and Xbox by NeoK182). Extra $85k stacks are experimental. |
| **Guns & Ammo** | Refill every carried ammo type to its safe in-game cap, add missing guns (built with normal bought kits and default parts), and optionally unlock gun finishes, camos, extra parts, and weapon compendium entries. Added weapon variants are set to unlock state 15 so they equip at the weapon locker. | Ammo, adding guns, and variant equipping tested on PS5. Bulk finishes/parts are experimental. |
| **Consumables** | Set exact `0..max` counts or 1-click Max for **Zombix** (`0-5`), **Adrenaline** (`0-3`), **Cigarettes** (`0-40`), **Macizo Cigar** (`0-3`), **Driip Vape** (`0-3`), **Coke Baggie** (`0-5`), **Joint** (`0-3`), and **Vitality/Pure Manifesticks** (`0-5`) for Lucia & Jason, plus 5 experimental catalog items (Trauma Kit, First Aid Kit, Energy Bar, Veterinary Pills, Pet Snacks x10). | Zombix, Adrenaline, Cigarettes, Macizo Cigar, Driip Vape, Coke Baggie, and Joint tested on PS5/Xbox. Extra catalog items are experimental. |
| **Wardrobe, Outfits & Barber** | Unlock all clothing/accessories (skipping mission-breaking story outfits and hideout watches by default), drop ready-made **Saved outfits** into slots, build custom outfits piece-by-piece in the **3D Outfit Editor**, share/import outfits with Creator Codes (`VO-XXXX-XXXX`), fix stuck story hair/piercings, and unlock all **28 WAiNK Magazine beards, hairstyles & makeup**. | Clothing, saved outfits, outfit editor, and story-hair/piercing fixes tested on PS5. WAiNK Magazine unlocks & invisible torso cutaway looks are experimental. |
| **Garage, 3D Studio & Trunk** | Add cars/bikes from 330+ models without trackers, add **23 Police & Emergency vehicles** (with flashing light bar preview), **55 Standout vehicles** (including **2-Stroke Sanchez**), edition/special vehicles (**Rhino Tank**, **Brigade**, **'20 Marshall**, **'92 Patriot**, **Hauners Ridgway**, **Pulsebike**), call **Calder Dibnah** + 25 watercraft via phone, run fleet actions (**Repair every car**, **Full fuel**, **Clean cars**, **Bigger trunk**, **25 Car Radio Stations**), edit trunks (`0-10` slots & stash bags), set custom **license plates**, **Remove tracker**, and customize paint, wheels, stance/spacing, condition, radio, parts & liveries in the **3D Garage & Car Studio** (with shareable `VV-XXXX-XXXX` codes). | Adding cars, custom plates, tracker removal, fleet repair/fuel/clean/bigger trunk, Car Trunk Editor, Police vehicles, and Standouts tested on PS5. Cross-car swaps, watercraft calls & beta radio stations are tagged accordingly. |
| **Completion & Cheats** | 100% checklist planner & live percentage calculator: all 130 stunts, animal/weapon/vehicle compendiums, challenges, races, all 42 shooting range gold medals, video games, basketball hoops, robberies, collectibles, all **62 story cheats**, plus missed-event fixes (**1010 x Grotti Collab**, **No Paws Clause**, **Raul's Plan** softlock, and stuck gang hideout watches). | 100% pass, gym memberships, range gold medals, basketball hoops, gang op clears, and 1010 x Grotti Collab tested on PS5 (and Xbox). |
| **World & Stats** | Time of day, full health/armour/vest toggle (plus **Remove body armour** to rebuy vest colours), **30 individual Leonida Map Region** fog & explored toggles, full 889-region map reveal (or leave `Southwind` covered for *The Goodtime State*), **44 shop discoveries**, skills, strength/cardio/focus levels, capacity bars, relationships, all **6 Criminal Profile** states + breaking-point override, 90 named stats, and **Max all stats**. | Time, health/armour, map & 30 region unlocks, capacity bars, vest removal, and Jason's profile tested on PS5. Skills/levels & Lucia's profile override are experimental. |
| **Teleport** | Interactive **2D Game Map**, **3D Game Map**, and **Detailed 3D** map of Leonida using the game's walkable navigation mesh. Click a spot, pick a landmark, or type coordinates. | Experimental (street-level markers tested on PS5; upper-floor markers can sometimes land under overpasses). |
| **All Stats & Save Data** | Searchable editor for all 23,760 stats and raw save sections (64/82 sections and 610/843 keys named). | Advanced / can break your save if misused. Always keep a backup. |
| **Languages** | 14 interface languages (English, Deutsch, Nederlands, Français, Español, Português, Italiano, Polski, Русский, العربية, 日本語, 한국어, 中文), selectable from the top bar. | Built-in. |

---

## Vehicles

The **Garage** tab parks vehicles directly into free spots of garages your save owns (up to the game's 40-vehicle cap, no money spent, and no tracker attached so mod shops accept them).

- **Standard & Experimental Cars/Bikes:** 163 models with Experimental off, 328 with Experimental on, plus **Discover all** for the compendium.
- **Police & Emergency (23 looks):** Includes PS5-tested **Police '19 Buffalo**, **Police Tempesta**, **Enforcer Coquette**, **Valiant Tempesta**, and **Police '19 Buffalo slicktop (config 7)**, plus **Alpha Bison**, Stanier G2 patrol cars, slicktops, **Ambulance**, and **Pumper** fire truck.
- **Standout Vehicles (54 looks, experimental):** Special tuned/livery builds from the game (Yago's Elegy, Purple Drank Emerus, Dre'Quan's Widebody Dubsta, Gold Rush Tempesta, etc.) researched and PS5-tested by DKSus17.
- **Edition & Special Vehicles:** GTA+ **'90 Elegy**, Ultimate Edition **'67 Dominator Buggy**, Vintage Pack **'55 Stanier**, plus **Rhino Tank**, **Brigade**, **'20 Marshall**, **'92 Patriot**, **Hauners Ridgway**, **Pulsebike (Rocket Bike)**, and experimental phone delivery for **Calder Dibnah (Yacht)** and 25 drivable watercraft.
- **Custom Plates & Trackers:** Change any parked car's plate (Vice Custom automatically removes fixed `plate_text` override words so your custom plate sticks after reload) and strip trackers with **Remove tracker**.

---

## Xbox Cloud and Other Platforms

Vice Custom also opens and edits story saves from **Xbox Series X|S**, **VIctory**, and **Whiplash**.

### Xbox Series Cloud Saves (Windows, Experimental)
Switch to **Xbox** anytime using the **PS5 | Xbox** button in the top bar. Tested on real Xbox Series X and S consoles by community players (LotteWS, NeoK182, jays8043, Bruh Momentum, mezy, and others):

1. Sign in to the **Xbox app** on your Windows PC with the account you play GTA VI on. On your Xbox, save, close GTA VI completely, and wait a minute for cloud sync.
2. Tick the experimental box, click **Check Xbox account** -> **Use this account**, then **Download saves**.
3. Open the editor, make your changes, and click **Save & Send to Xbox**. Vice Custom saves a fresh backup first, uploads only modified slots, verifies readback, and archives a dated copy into **Recent Saves** and `Downloads/Vice Custom Saves`.
4. **Restore backup** reverts the cloud slots if anything looks off.

*Note: Uses the Windows Xbox app's own sign-in directly against Microsoft's endpoints (`profile.xboxlive.com`, `titlehub.xboxlive.com`, `titlestorage.xboxlive.com`). No password or token is ever stored by Vice Custom. Known Xbox limits: 9,999 sticky bombs and storing police vehicles do not work on Xbox yet.*

### VIctory, Whiplash & Jailbroken PS5
- **Open a save on this computer:** Accepts decrypted PS5 saves (`SARCxxxx` / `memory.dat`), encrypted PS5 images (for jailbroken PS5 FTP transfers via GarlicSaves), Xbox folders/files, VIctory F1 export ZIPs, and Whiplash `7952987A` backups.
- **Format keys:** Vice Custom does not bundle game encryption keys; clicking **Download the key file** fetches and fingerprint-checks `gta6_save_tool.py` from [alfizari/GTA-6-Save-decrypt](https://github.com/alfizari/GTA-6-Save-decrypt) (only values are read; nothing is executed).

---

## How PS5 Transfers Work

**What you need:** A PS5 with GTA VI (`PPSA01547`, `PPSA38500`, or `PPSA29660`) on the **same home Wi-Fi/LAN** as your PC, an internet connection, and a free [GarlicSaves](https://garlicsaves.com) account.

1. **Connect:** Click **Find my PS5** (or type its LAN IP).
2. **Sign in to GarlicSaves (once per PC):** Click **Sign in to GarlicSaves**, approve the device code in your browser, and Vice Custom continues automatically.
3. **Pair (once per PS5):** Click **Start pairing**, then on your PS5 open **Settings -> System -> System Software -> Data Transfer** and pick the Vice Custom pairing entry. The PS5 saying it cannot transfer data is normal; pairing is done.
4. **Download:** Save inside GTA VI, return to the PS5 home screen, and click **Download save**. When prompted, hold the PS5 power button for ~1 second and release after the beep.
5. **Edit & Save:** Make your edits. Click **Save file to Recent** or **Save & Download file** anytime if you want to keep a copy and finish later.
6. **Send back:** Delete the GTA VI save on the PS5 first (**Settings -> Saved Data and Game/App Settings -> Saved Data (PS5) -> Console Storage -> Delete**), because PS5 Data Transfer won't overwrite an existing save. Click **Save & Send to PS5**, then open **Data Transfer** on the PS5 and start the transfer.
   - **Important:** Do **not** press your PS5's power button during Send Back. When the PS5 says to press the power button on the "other PS5", Vice Custom handles that automatically. Pressing your PS5's power button puts it in Rest Mode and cancels the transfer.

---

## Vice Custom JB (Jailbroken PS5)

Have a jailbroken PS5? Switch to **PS5 JB** right in the Vice Custom top bar — or see the full guide at **[vicecustom.net/jb](https://vicecustom.net/jb)** and the companion repo at **[NexusRisen/vice-custom-jb-ps5](https://github.com/NexusRisen/vice-custom-jb-ps5)**.

- **100% Local LAN (`:9024`):** Pull, edit, and push GTA VI story saves directly over Wi-Fi / LAN — **no PS5 Data Transfer, no cloud queues, no GarlicSaves account, and no manual FTP**. Works on **Windows, macOS, and Linux**.
- **Auto-starts the ELF for you:** Start **Payload Manager** (`:8084`) or **`elfldr`** (`:9021`) on your PS5 and click **Connect & Scan Saves** — Vice Custom JB automatically uploads and launches the bundled `vicecustom-jb-ps5.elf` (universal binary supporting **FW `<= 13.60` and `14.00–14.42`**, including ElNino without `kstuff`/ShadowMount).
- **Strict safety invariants:** Scanning and pulling only mount temporary copies under `/data/vicecustom-jb/tmp` and save an immutable timestamped backup ZIP on your PC first. Pushing requires explicit confirmation, backs up the target slot to `/data/vicecustom-jb/backups/` on the PS5, rebuilds & remount-verifies the PFS container and 96-byte `keystone`, and swaps atomically via `rename()`.
- **Credits:** Built on [chewlord76/save-garage-jb-ps5](https://github.com/chewlord76/save-garage-jb-ps5) and `garlic-savemgr` CMP modules by **earthonion** (GPL-3.0; full payload source included in `ps5-payload/`).

---

## Host a PS5 Worker (ViceSave)

Already jailbroken and want to help retail PS5 players pair, decrypt, and re-sign GTA VI saves faster? Visit **[vicecustom.net/host](https://vicecustom.net/host)** to run **`vicesave-ps5.elf`** in the background with **zero config and no worker key or account required**:

1. Download `vicesave-ps5.elf` from **[vicecustom.net/host](https://vicecustom.net/host)** (or [NexusRisen/garlic-worker](https://github.com/NexusRisen/garlic-worker/releases/latest)).
2. Send it to your jailbroken PS5 via **`elfldr` (`:9021`)**, drop it into **`/data/homebrew/`** to launch from PS5 Homebrew Launcher, or add it to your Y2JB `autoloader.txt`.
3. **Zero-config & safe:** First launch creates `/data/vicesave/config.ini` locked strictly to `vicecustom.net` (`vice-worker-v1`), processes jobs in isolated temporary directories under `/data/vicesave/work`, and never touches your personal console saves. Turn your PS5 off anytime — Vice Custom automatically fails over when a worker disconnects.
4. **Best of both worlds:** Host `vicesave-ps5.elf` for the community when you're idle, and use **Vice Custom JB** (`:9024`) for instant direct-LAN editing on your own console!

---

## Privacy and 3-Tier Save Backends

- **Local by default:** Everything runs on your own PC (`127.0.0.1`). Your saves, automatic pre-edit original backups, drafts, and Recent Saves stay in `%LOCALAPPDATA%\ViceCustom` and `Downloads/Vice Custom Saves`.
- **3-Tier PS5 Save Crypto Failover:**
  1. **Vice Custom Server (`vicecustom.net` / `vicesave-ps5.elf`):** Independent community PS5 worker relay server with server-side secret isolation and async polling — no GarlicSaves sign-in required when community PS5 nodes are online.
  2. **GarlicSaves (`garlicsaves.com`):** Automatic failback (or user's own Free OAuth / Priority account).
  3. **Velocity Save Crypto (`api.vty.dev`):** Third-tier automatic failback with no sign-in required.
- **Other optional network calls:**
  - **GitHub (`api.github.com` / `github.com`):** Checks `NexusRisen/Vice-Custom` for signed updates (no user data sent).
  - **3D Models (`savegarage.dev/assets3d/`):** Fetched on demand only when opening a 3D car/outfit/map view (with optional local on-disk caching); nothing about you or your saves is sent.
  - **Xbox Cloud (only if you use Xbox mode):** Talks directly to Microsoft through the Windows Xbox app.
- **No trackers, no ads, no keyloggers, and no telemetry.** All source code is open right here under GPL v3.

---

## Auto-Updates, VirusTotal & Signature Verification

Vice Custom checks [NexusRisen/Vice-Custom Releases](https://github.com/NexusRisen/Vice-Custom/releases) on startup and every 6 hours. Every release ships with `SHA256SUMS.txt`, an Ed25519 signature (`SHA256SUMS.txt.sig`) verified against Vice Custom's pinned public key before anything is unpacked or installed, and live **VirusTotal** scan reports for all 5 binaries published at [vicecustom.net/releases.php](https://vicecustom.net/releases.php). You can turn off auto-updates anytime at the bottom of the app.

Want to verify a download manually with OpenSSL 3? Save Vice Custom's public key as `vicecustom-release.pem` (fingerprint `SHA256:a3dc7c70738b2ef3eded2168282bd86ce186631cbc11b910b73700deba50e2b6`):

```text
-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAaCFdQQ0Iyy4tOVJ1v8xsCFo2X3lLarkLPKiTApKT240=
-----END PUBLIC KEY-----
```

Then run in the folder containing your downloads:

```sh
openssl pkeyutl -verify -pubin -inkey vicecustom-release.pem -rawin -in SHA256SUMS.txt -sigfile SHA256SUMS.txt.sig
sha256sum -c --ignore-missing SHA256SUMS.txt
```

### Windows Code Signing Policy

Windows releases are built transparently via GitHub Actions ([`build-cross-platform.yml`](.github/workflows/build-cross-platform.yml)) and are prepared for free open-source Windows Authenticode signing through [SignPath.io](https://signpath.io/) with a certificate from the [SignPath Foundation](https://signpath.org/) *(enrollment in progress)*. See our [Code Signing Policy](docs/code-signing-policy.md) for full details on what is signed, build verification, and privacy.

---

## Good to Know

- **Story mode only:** Online play is untouched. Keep PS Plus auto-sync turned off for GTA VI while testing edited saves so the cloud doesn't overwrite your backup.
- **Manual saves are safer than the Autosave:** GTA VI overwrites the Autosave frequently, and Autosave has a strict ~2 MiB size cap. Saving to a manual slot in-game before downloading gives you much more headroom and won't get clobbered on load.
- **Zero-dollar balances can't be edited:** The game doesn't create a money row until a character has at least $1. Pick up a little cash, save, and download again.
- **Start small:** Test a few edits first before checking every experimental box at once. If a save ever refuses to load, delete it on the PS5, click **Put the originals back** (or open a backup from **Recent Saves**), and send again.
- **CE-100028-1 cloud errors on old saves:** Use **Check my saves for cloud problems** on the Send Back screen to repack older saves to match their declared `param.sfo` size.

---

## Troubleshooting

Vice Custom has offline troubleshooting built right into the **Help** button at the top of the app. Quick fixes for the most common issues:

| Problem | What to do |
|---|---|
| **PS5 can't find PC / `CE-112025-1`** | Make sure both PC and PS5 are on the same home Wi-Fi/LAN (no VPN, no guest Wi-Fi), set your Windows network profile to **Private**, and click the 1-click **Allow in Windows Firewall** button (allows TCP `1004-1005` and UDP `1006`). |
| **`CE-120064-3` / Nothing to transfer on Send Back** | A GTA VI save is still sitting on your PS5. Delete it under PS5 Saved Data first, then open Data Transfer again. |
| **Send Back stops or PS5 enters Rest Mode** | Don't press your PS5's power button during Send Back! Only Download needs the power button. |
| **Send Back fails with `NW-102248-7` / `NW-102264-5`** | Disable any VPN/proxy, ensure IPv6 is enabled on your network adapter, or turn on **Send over IPv4** on the Send Back screen. |
| **GarlicSaves queue busy / key timeout** | Check the live `ppr_derive` queue pill in the top bar. When GarlicSaves workers are backed up, wait a couple of minutes and try again; nothing is wrong with your PS5. |
| **Edits didn't show up in game** | You likely edited the Autosave and loaded a manual save (or PS Plus auto-sync restored an older save). Turn off PS Plus auto-sync and load the exact manual slot you edited from **Load Game**. |
| **Need more help?** | Jump into **[discord.gg/vicecustom](https://discord.gg/vicecustom)** with the text from **Show details** (never post your actual save file publicly). |

---

## Linux and Source Builds

Want to run Vice Custom from source (Windows, macOS, or Linux)? You need Python 3.10+ and `curl`:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip install -r requirements.txt
.venv/bin/python engine/main.py --open             # Windows: .venv\Scripts\python engine\main.py --open
```

Useful flags: `--port N` (default `7283`), `--host ADDRESS`, `--allow NETWORKS`, `--no-browser`.

On Linux (openSUSE, Fedora, Ubuntu, Debian, Arch, SteamOS), PS5 Data Transfer uses ports `1004-1006`, which normally require allowing unprivileged ports and opening the firewall:

```sh
sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004
# openSUSE / Fedora (firewalld):
sudo firewall-cmd --add-port=1004-1005/tcp --add-port=1006/udp
# Ubuntu / Debian / Mint (ufw):
sudo ufw allow 1004:1005/tcp && sudo ufw allow 1006/udp
```

To build signed packages from source:
- **Windows:** `python scripts/package_vicecustom_windows.py` (`Setup.exe` + `windows-x64.zip`)
- **macOS:** `python3 scripts/package_vicecustom_macos.py` (Universal ZIP) and `./scripts/build_macos.sh` (native `.dmg`)
- **Linux:** `./scripts/build_linux.sh` (`linux-x64.tar.gz`)
- **Signing:** [`scripts/sign_release.py`](scripts/sign_release.py)

---

## Support and Discord

Vice Custom support is handled **on Discord only** (no email support):

- **Discord Community & Help:** **[discord.gg/vicecustom](https://discord.gg/vicecustom)**
- **Website & Downloads:** **[vicecustom.net](https://vicecustom.net)**
- **Bug Reports & Feature Ideas:** [GitHub Issues](https://github.com/NexusRisen/Vice-Custom/issues) *(never attach a save file; it contains your PSN Account ID)*

> [!CAUTION]
> **Watch out for fake fixes:** Nobody from Vice Custom will ever tell you to paste a PowerShell/terminal command or run a random script from GitHub comments. Report anything like that immediately in Discord.

### Optional Tips

Vice Custom is completely free and always will be. Every feature is unlocked for everyone. If it saved you time and you want to leave a tip for **NexusRisen** to help cover hosting and updates:

- **PayPal / Venmo:** [Donate via PayPal](https://www.paypal.com/donate/?business=billing%40genacnh.com&item_name=Vice+Custom+Tip&currency_code=USD) (`billing@genacnh.com`)
- **Card / Apple Pay / Google Pay (Ko-fi / Stripe):** [ko-fi.com/genacnh](https://ko-fi.com/genacnh)

<p align="center">
  <img src="assets/vice-screens/support-tips.png" alt="Support Vice Custom tips dialog" width="60%">
</p>

*(Tips through Vice Custom go directly to NexusRisen and are separate from Save Garage / NotHGM. To support the original Save Garage project, visit [savegarage.dev/support](https://savegarage.dev/support).)*

---

## Credits and Licence

### Upstream & Open-Source Projects

Vice Custom is built on **Save Garage** by NotHGM and the open-source projects it relies on:

| Project | Author | Licence | What it provides |
|---|---|---|---|
| **[Save Garage](https://github.com/NotHGM/save-garage)** | [NotHGM](https://github.com/NotHGM) | GPL-3.0 + NOTICE | Core GTA VI save editor engine, UI foundation, 3D viewers, and research. |
| **[gta6-save-editor](https://github.com/CoreyLyu76/gta6-save-editor)** | [CoreyLyu76](https://github.com/CoreyLyu76) | GPL-3.0 | Original local service, money editor, and GarlicSaves client. |
| **[GarlicTransfer](https://github.com/earthonion/GarlicTransfer)** | [earthonion](https://github.com/earthonion) | GPL-3.0 | PS5 Data Transfer implementation and GarlicSaves device sign-in. |
| **[GTA-VI-61-CheatCodes-Unlocker](https://github.com/Eizovoid/GTA-VI-61-CheatCodes-Unlocker)** | [EizoVoid](https://github.com/Eizovoid) | GPL-3.0 | Story cheat unlock mappings. |
| **[gta6-ps5-to-victory](https://github.com/Noamb15/gta6-ps5-to-victory)** | [Noamb15](https://github.com/Noamb15) | MIT | Save container handling for Xbox, VIctory, and Whiplash saves. |
| **[GTA 6 hash database](https://github.com/NotHGM/gta6-hash-database)** | Community / NotHGM | Open Data | Decoded GTA VI stat, item, vehicle, mission, and save keys. |
| **[save-garage-jb-ps5](https://github.com/chewlord76/save-garage-jb-ps5)** | [chewlord76](https://github.com/chewlord76) & [earthonion](https://github.com/earthonion) | GPL-3.0 | **Vice Custom JB** direct-LAN jailbroken PS5 bridge (`engine/jbps5.py`) and companion payload (`ps5-payload/`, `assets/ps5/vicecustom-jb-ps5.elf`, using `garlic-savemgr` CMP modules). |

### Community Contributors

Huge thanks to everyone whose research, pull requests, donor saves, and console testing made this possible: **NotHGM**, **Boyley1996**, **bacedgod**, **DKSus17**, **Flailes**, **HelloMoon-1**, **ImNotTom**, **LotteWS**, **marczukmichal**, **NexusRisen**, **ShujiJaeger**, **someasshole**, **Tushar49**, **Zhiuannnn**, **slaysohard**, **Cy9oz**, **Necrul**, **NeoK182**, **jays8043**, **sauronshotdogs**, and everyone in Discord. Full attributions are in [CREDITS.md](CREDITS.md).

### Licence

Vice Custom is free software under the [GNU GPL v3](LICENSE), and preserves the additional section 7 terms in [NOTICE](NOTICE) for NotHGM's upstream code:

- Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage) · [Support Save Garage](https://savegarage.dev/support)
- Vice Custom is an independent modified version maintained by NexusRisen under its own name, logo, and support channels, and is not the official Save Garage release.

Vice Custom is a fan-made tool and is not affiliated with, approved, or endorsed by Rockstar Games, Take-Two Interactive, Sony Interactive Entertainment, or Microsoft. Grand Theft Auto, PlayStation, and Xbox are trademarks of their respective owners. Use it on your own single-player saves and always keep backups.
