# Standard 49: Universal Fast Python Toolchain & uv Primacy

**Status:** RATIFIED  
**Category:** Hermetic Infrastructure & Environment Provisioning (Tier 10)  
**Applies to:** Python virtual environments, package management, scaffolding engines, container sandboxes, CI/CD pipelines, and agent executors.

---

## 1. Context & Purpose

Traditional Python package management and virtual environment creation (`pip`, `virtualenv`, `venv`) introduce substantial latency, nondeterministic resolution times, and network thrashing during automated factory operations. In a lights-out autonomous software factory where swarms spawn ephemeral environments, run verification suites, and bootstrap subordinate repositories continuously, slow package installation is a compounding drag on forward progress.

Astral `uv` is an ultra-fast Python package installer and resolver written in Rust. It provides:
1. **$10\times\text{--}100\times$ Speedup:** Instant virtual environment instantiation ($< 10\,\text{ms}$) and near-instant cached package installation.
2. **Deterministic Hermeticism:** Universal lockfiles and bit-for-bit reproducible wheel installation.
3. **Global Cache Sharing:** Hardlink-based package caching across repositories, eliminating redundant disk consumption.

Standard 49 mandates that **all infrastructure, tooling, scripts, and container sandboxes across the Dark Software Factory MUST prioritize and use Astral `uv` wherever possible, while retaining robust, automatic fallback to `virtualenv` or `python3 -m venv` when `uv` is unavailable.**

---

## 2. Invariants & Requirements

1. **Primacy of Astral `uv` Invariant:**
   - Every DarkOS subsystem requiring Python virtual environment creation or package installation must probe for `uv` first (`shutil.which("uv")` or `command -v uv`).
   - When present, the subsystem must invoke `uv`:
     - Environment creation: `uv venv <path>`
     - Package installation: `uv pip install <packages>`
     - Command execution: `uv run <command>`
2. **Graceful Degradation & Fallback Invariant:**
   - If `uv` is absent from the host or container environment, the system must never fail or block execution.
   - The system must automatically degrade to:
     - `virtualenv <path>` (if `virtualenv` is installed).
     - `python3 -m venv <path>` (standard library fallback).
     - `python3 -m pip install <packages>` (standard pip fallback).
3. **Binary Compatibility Invariant:**
   - Virtual environments created by `uv` or `venv` must strictly follow the canonical `.venv` structure (`.venv/bin/python`, `.venv/bin/activate`).
   - Downstream tools and IDEs must remain completely agnostic to whether `.venv` was created by `uv` or `virtualenv`.
4. **Hermetic Container Image Sandbox Integration:**
   - The canonical DarkOS container sandbox definition (`docker/Dockerfile.cvm`) must include `uv` pre-installed.
5. **No Forced Hard Dependency:**
   - Per Tenet 17 (Sovereign Node Independence) and Tenet 37 (GSD Independence), external sovereign nodes without `uv` must build and test successfully using standard Python tools.

---

## 3. Toolchain Resolution Architecture

```mermaid
flowchart TD
    Init["Environment Provisioning / Execution Request"] --> Probe{"Is Astral 'uv' Available?"}
    Probe -->|Yes: uv in PATH| UV_Path["Use 'uv' Engine"]
    UV_Path --> UV_Venv["uv venv .venv"]
    UV_Path --> UV_Pip["uv pip install -r requirements.txt"]
    UV_Path --> UV_Run["uv run pytest test/ -v"]

    Probe -->|No: uv Missing| Fallback_Probe{"Is virtualenv Available?"}
    Fallback_Probe -->|Yes| Venv_Tool["virtualenv .venv"]
    Fallback_Probe -->|No| Std_Venv["python3 -m venv .venv"]
    Venv_Tool --> Std_Pip["python3 -m pip install -r requirements.txt"]
    Std_Venv --> Std_Pip
    Std_Pip --> Std_Pytest["pytest test/ -v"]

    UV_Venv --> Ready[".venv Ready for Sovereign Execution"]
    Std_Venv --> Ready
    Venv_Tool --> Ready
```

---

## 4. Verification & Validation

- **Toolchain Probe:** `darkos` inspection of Python runners via `PythonToolchain.has_uv()`.
- **Automated Tests:** `test/test_toolchain.py` verifying toolchain selection, `uv` command generation, and fallback behavior.
- **Factory Compliance:** `./scripts/verify_factory_compliance.sh .` audits Tenet 48 and Standard 49 monotonicity.
