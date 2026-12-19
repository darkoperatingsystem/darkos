# 💾 Retro 1990s DOS Color Graphics Logo & Brand Assets

<p align="center">
  <img src="../assets/logo.svg" alt="Dark Software Factory OS - Master Vector Logo" width="100%">
</p>

<p align="center">
  <img src="../assets/dark_factory_comic.jpg" alt="Dark Software Factory Autonomous Operation - Comic Graphic Novel Illustration" width="100%" style="border-radius:12px; border:1px solid #1e293b;">
</p>

<p align="center">
  <strong>The Autonomous, Lights-Out Operating System for High-Assurance Software Engineering</strong><br>
  <em>Authentic 1990s MS-DOS 80x25 Text Matrix • EGA/VGA 16-Color ANSI.SYS • CP437 Block Art • Vector Brand Identity</em>
</p>

---

## 1. Aesthetic Heritage & Dystopian Visual Design

The **Dark Software Factory** visual identity marries dystopian graphic novel cyberpunk art with authentic 1990s MS-DOS BBS culture and industrial automation control systems:

* **EGA/VGA 16-Color Palette:** Utilizes standard ANSI.SYS escape codes conforming to the 1990s IBM PC hardware color palette (Bright Cyan `#55FFFF`, Bright Magenta `#FF55FF`, Yellow `#FFFF55`, Bright White `#FFFFFF`, and Dark Gray `#555555`).
* **CP437 Block Font Matrix:** Structured around standard 80x25 text terminal dimensions using authentic code page 437 box-drawing glyphs (`╔`, `═`, `║`, `╠`, `╚`), fill shades (`░`, `▒`, `▓`), and solid blocks (`█`).
* **Dystopian Comic Graphic Novel:** Features the full-bleed visual treatise illustrating autonomous lights-out engineering pods, robotic cold-storage vaults, and self-compiling swarm topologies.

---

## 2. Live MS-DOS 80x25 Text Matrix Display

Below is the verified plain text rendering of the DarkOS 80x25 boot splash screen:

```text
+------------------------------------------------------------------------------+
| ^ MS-DOS EXECUTIVE * EGA/VGA 16-COLOR ANSI.SYS * [ 80x25 TEXT MATRIX ]       |
+------------------------------------------------------------------------------+
|                                                                              |
|  ██████╗  █████╗ ██████╗ ██╗  ██╗    ███████╗ █████╗  ██████╗████████╗       |
|  ██╔══██╗██╔══██╗██╔══██╗██║ ██╔╝    ██╔════╝██╔══██╗██╔════╝╚══██╔══╝       |
|  ██║  ██║███████║██████╔╝█████╔╝     █████╗  ███████║██║        ██║          |
|  ██║  ██║██╔══██║██╔══██╗██╔═██╗     ██╔══╝  ██╔══██║██║        ██║          |
|  ██████╔╝██║  ██║██║  ██║██║  ██╗    ██║     ██║  ██║╚██████╗   ██║          |
|  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝    ╚═╝     ╚═╝  ╚═╝ ╚═════╝   ╚═╝          |
|                                                                              |
|  ░▒▓███████▓▒░  AUTONOMOUS LIGHTS-OUT OPERATING SYSTEM  ░▒▓███████▓▒░        |
|                                                                              |
|  +--- TIER 10 INFRASTRUCTURE & SEMI-LATTICE POSET MATRIX (L, <=) -----------+|
|  | T10: BOT UTILITY/SKILLS --> T20: COMPILER/IR --> T30: GRAPH/KNOWLEDGE     ||
|  | T40: SECURITY/FINOPS    --> T50: SWARM/EVAL  --> T70: UI SUPREMUM (TOP)   ||
|  +---------------------------------------------------------------------------+|
|                                                                              |
|  [x] COVERAGE: >=90%   [x] SECURITY: GRADE-A   [x] MEMORY: <30s ASSIMILATION |
|  [x] WARNINGS: ZERO   [x] CYCLES: ELIMINATED  [x] EXECUTION: DETERMINISTIC   |
|                                                                              |
+------------------------------------------------------------------------------+
```

---

## 3. Terminal Rendering & Quick Launch Commands

Render the live 16-color ANSI splash screen directly in your terminal:

```bash
# Option 1: Native DarkOS CLI subcommand (ANSI 16-color)
darkos logo

# Option 2: Plain text ASCII mode (strips ANSI escapes)
darkos logo --plain

# Option 3: Dedicated executable bash launcher
./scripts/show_dos_logo.sh

# Option 4: Direct shell cat of ANSI splash asset
cat assets/logo.ascii

# Option 5: Direct shell cat of plain text matrix asset
cat assets/logo_dos.txt
```

---

## 4. Asset Generation Pipeline (Standard 12: Incidental Tooling)

The logo assets are programmatically compiled and maintained via [`scripts/generate_dos_logo.py`](../scripts/generate_dos_logo.py), preserving ANSI escape mappings and text mode kerning:

```bash
# Rebuild all DOS ANSI, ASCII, and launcher scripts
python3 scripts/generate_dos_logo.py
```

### 1990s EGA/VGA Color Palette Mapping

| Index | Color Name | ANSI Escape | Hex Color | Role in DarkOS Logo |
| :---: | :--- | :--- | :---: | :--- |
| **0** | Black | `\033[0;30m` | `#000000` | Terminal background canvas |
| **1** | Blue | `\033[0;34m` | `#0000AA` | Poset edge connectors |
| **2** | Green | `\033[0;32m` | `#00AA00` | Passing verification indicators `[✔]` |
| **3** | Cyan | `\033[0;36m` | `#00AAAA` | Secondary frame borders & banners |
| **4** | Red | `\033[0;31m` | `#AA0000` | Security alert highlights |
| **5** | Magenta | `\033[0;35m` | `#AA00AA` | Subordinate tier headers |
| **6** | Brown / Amber | `\033[0;33m` | `#AA5500` | Hardware appliance markers |
| **7** | Light Gray | `\033[0;37m` | `#AAAAAA` | Informational text & brackets |
| **8** | Dark Gray | `\033[1;30m` | `#555555` | Secondary box shading |
| **9** | Light Blue | `\033[1;34m` | `#5555FF` | Active execution horizons |
| **10** | Light Green | `\033[1;32m` | `#55FF55` | High-assurance test metrics |
| **11** | Light Cyan | `\033[1;36m` | `#55FFFF` | Primary "DARK" wordmark & outer double border |
| **12** | Light Red | `\033[1;31m` | `#FF5555` | Critical halt boundaries |
| **13** | Light Magenta | `\033[1;35m` | `#FF55FF` | Primary "FACTORY" wordmark |
| **14** | Yellow | `\033[1;33m` | `#FFFF55` | MS-DOS Executive icon `▲` |
| **15** | Bright White | `\033[1;37m` | `#FFFFFF` | Header titles & status values |

---

## 5. Iconography & Web Brand Assets

<p align="center">
  <img src="../assets/icon.svg" alt="Dark Factory Core Icon" width="160" height="160">
  <img src="../assets/favicon.svg" alt="Dark Factory Favicon" width="64" height="64">
</p>

The visual identity includes full SVG vector artwork, desktop application icons, and pixel-aligned browser favicons:

* **Core Shield Icon ([`assets/icon.svg`](../assets/icon.svg)):** 512x512 scalable vector graphic depicting the dark factory robotic core inside a neon cybernetic hexagon shield.
* **Master Vector Logo ([`assets/logo.svg`](../assets/logo.svg)):** Full-resolution SVG banner formatted for executive reports, documentation headers, and release covers.
* **Comic Novel Artwork ([`assets/dark_factory_comic.jpg`](../assets/dark_factory_comic.jpg)): Master 1040KB high-definition digital artwork illustrating autonomous engineering pods and dark factory architecture.

---

## 6. Master Asset Inventory & Relative Path Directory

All asset paths below are strictly relative per Standard 20, guaranteeing functional links in GitHub web viewers, local clones, and container appliances:

| Asset Name | Relative Path | Format | Dimensions / Size | Purpose |
| :--- | :--- | :--- | :---: | :--- |
| **Master Banner SVG** | [`assets/logo.svg`](../assets/logo.svg) | SVG Vector | Scalable (8.2 KB) | Executive README header & brochure cover banner |
| **Dystopian Comic Art** | [`assets/dark_factory_comic.jpg`](../assets/dark_factory_comic.jpg) | JPEG Image | 1920x1080 (1.04 MB) | Conceptual artwork depicting autonomous factory operations |
| **Core Shield Icon** | [`assets/icon.svg`](../assets/icon.svg) | SVG Vector | 512x512 (3.8 KB) | Application icon, launcher badge, and avatar |
| **Icon (512x512)** | [`assets/icon-512.png`](../assets/icon-512.png) | PNG Raster | 512x512 (71.6 KB) | High-DPI desktop and OS splash icon |
| **Icon (192x192)** | [`assets/icon-192.png`](../assets/icon-192.png) | PNG Raster | 192x192 (21.8 KB) | Mobile web app manifest icon |
| **Favicon SVG** | [`assets/favicon.svg`](../assets/favicon.svg) | SVG Vector | Scalable (771 B) | Modern web browser address bar favicon |
| **Favicon ICO** | [`assets/favicon.ico`](../assets/favicon.ico) | Multi-ICO | 16/32/48px (3.6 KB) | Windows shell and legacy browser icon |
| **Favicon (32x32)** | [`assets/favicon-32x32.png`](../assets/favicon-32x32.png) | PNG Raster | 32x32 (1.6 KB) | Standard web tab favicon |
| **Favicon (16x16)** | [`assets/favicon-16x16.png`](../assets/favicon-16x16.png) | PNG Raster | 16x16 (1.2 KB) | Low-resolution bookmark favicon |
| **DOS ANSI Graphics** | [`assets/logo_dos.ans`](../assets/logo_dos.ans) | CP437 ANSI | 80x25 Matrix (4.0 KB) | Authentic 1990s BBS / EGA 16-color ANSI.SYS screen |
| **Terminal ANSI Banner**| [`assets/logo.ascii`](../assets/logo.ascii) | ANSI Escapes | 80x25 Matrix (4.0 KB) | Terminal-ready color splash screen for `darkos logo` |
| **Plain Text ASCII** | [`assets/logo_dos.txt`](../assets/logo_dos.txt) | UTF-8 Plain | 80x25 Matrix (2.5 KB) | Pure ASCII art for headless, non-color environments |
| **Terminal Launcher** | [`scripts/show_dos_logo.sh`](../scripts/show_dos_logo.sh) | Bash Script | Executable (106 B) | Fast terminal command to display ANSI splash |
| **Asset Generator** | [`scripts/generate_dos_logo.py`](../scripts/generate_dos_logo.py) | Python 3 | Script (9.8 KB) | Programmatic synthesizer for all text and ANSI assets |
