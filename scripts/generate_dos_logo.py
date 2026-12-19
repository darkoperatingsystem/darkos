#!/usr/bin/env python3
# ==============================================================================
# INCIDENTAL TOOLING RECORD (Standard 12: Process Archaeology)
# ==============================================================================
# Tool Name:           1990s DOS ANSI Color Graphics Logo Generator
# Date Synthesized:    2026-09-14
# Triggering Context:  User Request: Dystopian comic art & 1990s DOS color ASCII logo
# Synthesizing Agent:  Antigravity / Dark Factory Lead
# Purpose:             Generates CP437 ANSI.SYS 16-color ASCII banners, plain text,
#                      and terminal launchers for retro EGA/VGA splash displays.
# Usage:               python3 scripts/generate_dos_logo.py
# Archaeology Value:   Preserves ANSI escape color mapping, DOS block font kerning,
#                      and text mode matrix configuration for retro system UI.
# ==============================================================================
"""Generates 1990s DOS ANSI Color Graphics Logo and ASCII assets for Dark Software Factory."""

import os
from pathlib import Path

# ANSI 16-color escape codes
RST = "\033[0m"
BOLD = "\033[1m"

# DOS EGA/VGA Foreground Colors
BLA = "\033[0;30m"
BLU = "\033[0;34m"
GRE = "\033[0;32m"
CYA = "\033[0;36m"
RED = "\033[0;31m"
MAG = "\033[0;35m"
BRO = "\033[0;33m"
WHI = "\033[0;37m"

B_BLA = "\033[1;30m"  # Dark Gray
B_BLU = "\033[1;34m"  # Light Blue
B_GRE = "\033[1;32m"  # Light Green
B_CYA = "\033[1;36m"  # Light Cyan
B_RED = "\033[1;31m"  # Light Red
B_MAG = "\033[1;35m"  # Light Magenta
B_YEL = "\033[1;33m"  # Yellow
B_WHI = "\033[1;37m"  # Bright White

# Background Colors
BG_BLA = "\033[40m"
BG_BLU = "\033[44m"
BG_CYA = "\033[46m"

def build_dos_ansi() -> str:
    lines = [
        f"{B_CYA}╔══════════════════════════════════════════════════════════════════════════════╗{RST}",
        f"{B_CYA}║ {B_YEL}▲ {B_WHI}MS-DOS EXECUTIVE {B_CYA}• {B_GRE}EGA/VGA 16-COLOR ANSI.SYS {B_CYA}• {B_MAG}[ 80x25 TEXT MATRIX ] {B_CYA}║{RST}",
        f"{B_CYA}╠══════════════════════════════════════════════════════════════════════════════╣{RST}",
        f"{B_CYA}║                                                                              ║{RST}",
        f"{B_CYA}║  {B_CYA}██████╗  █████╗ ██████╗ ██╗  ██╗    {B_MAG}███████╗ █████╗  ██████╗████████╗   {B_CYA}║{RST}",
        f"{B_CYA}║  {B_CYA}██╔══██╗██╔══██╗██╔══██╗██║ ██╔╝    {B_MAG}██╔════╝██╔══██╗██╔════╝╚══██╔══╝   {B_CYA}║{RST}",
        f"{B_CYA}║  {B_CYA}██║  ██║███████║██████╔╝█████╔╝     {B_MAG}█████╗  ███████║██║        ██║      {B_CYA}║{RST}",
        f"{B_CYA}║  {B_CYA}██║  ██║██╔══██║██╔══██╗██╔═██╗     {B_MAG}██╔══╝  ██╔══██║██║        ██║      {B_CYA}║{RST}",
        f"{B_CYA}║  {B_CYA}██████╔╝██║  ██║██║  ██║██║  ██╗    {B_MAG}██║     ██║  ██║╚██████╗   ██║      {B_CYA}║{RST}",
        f"{B_CYA}║  {B_CYA}╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝    {B_MAG}╚═╝     ╚═╝  ╚═╝ ╚═════╝   ╚═╝      {B_CYA}║{RST}",
        f"{B_CYA}║                                                                              ║{RST}",
        f"{B_CYA}║  {B_YEL}░▒▓███████▓▒░  {B_WHI}AUTONOMOUS LIGHTS-OUT OPERATING SYSTEM  {B_YEL}░▒▓███████▓▒░  {B_CYA}║{RST}",
        f"{B_CYA}║                                                                              ║{RST}",
        f"{B_CYA}║  {B_GRE}┌─── TIER 10 INFRASTRUCTURE & SEMI-LATTICE POSET MATRIX (L, ⊑) ────────────┐ {B_CYA}║{RST}",
        f"{B_CYA}║  {B_GRE}│ {B_WHI}T10: ⊥ UTILITY/SKILLS {B_CYA}──► {B_WHI}T20: COMPILER/IR {B_CYA}──► {B_WHI}T30: GRAPH/KNOWLEDGE  {B_GRE}│ {B_CYA}║{RST}",
        f"{B_CYA}║  {B_GRE}│ {B_WHI}T40: SECURITY/FINOPS  {B_CYA}──► {B_WHI}T50: SWARM/EVAL  {B_CYA}──► {B_WHI}T70: UI SUPREMUM (⊤)  {B_GRE}│ {B_CYA}║{RST}",
        f"{B_CYA}║  {B_GRE}└──────────────────────────────────────────────────────────────────────────┘ {B_CYA}║{RST}",
        f"{B_CYA}║                                                                              ║{RST}",
        f"{B_CYA}║  {B_CYA}[{B_GRE}✔{B_CYA}] {B_WHI}COVERAGE: ≥90%   {B_CYA}[{B_GRE}✔{B_CYA}] {B_WHI}SECURITY: GRADE-A   {B_CYA}[{B_GRE}✔{B_CYA}] {B_WHI}MEMORY: <30s ASSIMILATION {B_CYA}║{RST}",
        f"{B_CYA}║  {B_CYA}[{B_GRE}✔{B_CYA}] {B_WHI}WARNINGS: ZERO   {B_CYA}[{B_GRE}✔{B_CYA}] {B_WHI}CYCLES: ELIMINATED  {B_CYA}[{B_GRE}✔{B_CYA}] {B_WHI}EXECUTION: DETERMINISTIC  {B_CYA}║{RST}",
        f"{B_CYA}║                                                                              ║{RST}",
        f"{B_CYA}╚══════════════════════════════════════════════════════════════════════════════╝{RST}",
    ]
    return "\n".join(lines)

def build_plain_ascii() -> str:
    lines = [
        "+------------------------------------------------------------------------------+",
        "| ^ MS-DOS EXECUTIVE * EGA/VGA 16-COLOR ANSI.SYS * [ 80x25 TEXT MATRIX ]       |",
        "+------------------------------------------------------------------------------+",
        "|                                                                              |",
        "|  ██████╗  █████╗ ██████╗ ██╗  ██╗    ███████╗ █████╗  ██████╗████████╗       |",
        "|  ██╔══██╗██╔══██╗██╔══██╗██║ ██╔╝    ██╔════╝██╔══██╗██╔════╝╚══██╔══╝       |",
        "|  ██║  ██║███████║██████╔╝█████╔╝     █████╗  ███████║██║        ██║          |",
        "|  ██║  ██║██╔══██║██╔══██╗██╔═██╗     ██╔══╝  ██╔══██║██║        ██║          |",
        "|  ██████╔╝██║  ██║██║  ██║██║  ██╗    ██║     ██║  ██║╚██████╗   ██║          |",
        "|  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝    ╚═╝     ╚═╝  ╚═╝ ╚═════╝   ╚═╝          |",
        "|                                                                              |",
        "|  ░▒▓███████▓▒░  AUTONOMOUS LIGHTS-OUT OPERATING SYSTEM  ░▒▓███████▓▒░        |",
        "|                                                                              |",
        "|  +--- TIER 10 INFRASTRUCTURE & SEMI-LATTICE POSET MATRIX (L, <=) -----------+|",
        "|  | T10: BOT UTILITY/SKILLS --> T20: COMPILER/IR --> T30: GRAPH/KNOWLEDGE     ||",
        "|  | T40: SECURITY/FINOPS    --> T50: SWARM/EVAL  --> T70: UI SUPREMUM (TOP)   ||",
        "|  +---------------------------------------------------------------------------+|",
        "|                                                                              |",
        "|  [x] COVERAGE: >=90%   [x] SECURITY: GRADE-A   [x] MEMORY: <30s ASSIMILATION |",
        "|  [x] WARNINGS: ZERO   [x] CYCLES: ELIMINATED  [x] EXECUTION: DETERMINISTIC   |",
        "|                                                                              |",
        "+------------------------------------------------------------------------------+",
    ]
    return "\n".join(lines)

def main():
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Write ANSI files
    ansi_content = build_dos_ansi()
    (assets_dir / "logo_dos.ans").write_text(ansi_content + "\n", encoding="utf-8")
    (assets_dir / "logo.ascii").write_text(ansi_content + "\n", encoding="utf-8")
    
    # 2. Write Plain text file
    plain_content = build_plain_ascii()
    (assets_dir / "logo_dos.txt").write_text(plain_content + "\n", encoding="utf-8")
    
    # 3. Create launcher script
    script_path = Path(__file__).resolve().parent / "show_dos_logo.sh"
    script_path.write_text(
        "#!/usr/bin/env bash\n"
        "DIR=\"$(cd \"$(dirname \"${BASH_SOURCE[0]}\")/..\" && pwd)\"\n"
        "cat \"${DIR}/assets/logo.ascii\"\n",
        encoding="utf-8"
    )
    script_path.chmod(0o755)

    print("✅ Successfully generated DOS ANSI & ASCII Logo Assets!")

if __name__ == "__main__":
    main()
