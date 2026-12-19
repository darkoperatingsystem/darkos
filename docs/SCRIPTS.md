# Automation & Compliance Scripts Reference 🛠️

This document catalogs the operational shell scripts and Python utilities located in `scripts/`.

---

## 1. Operational Scripts & Wrappers

| Script | Purpose |
| :--- | :--- |
| **[`scripts/darkos`](../scripts/darkos)** | Main executable entrypoint for the `darkos` CLI orchestrator. |
| **[`scripts/bootstrap_repo.sh`](../scripts/bootstrap_repo.sh)** | Universal repository initializer creating baseline `.planning/`, tests, and pre-commit hooks. |
| **[`scripts/verify_factory_compliance.sh`](../scripts/verify_factory_compliance.sh)** | Factory compliance audit checking all 11 invariant dimensions (Grade A gate). |
| **[`scripts/hookback.sh`](../scripts/hookback.sh)** | Closed-loop ecosystem synchronization and pre-commit hook runner (Standard 26). |
| **`scripts/update_factory_principles.sh`** | Synchronizes tenets, standards, templates, and skills across repositories and Central Skills. |
| **[`scripts/factory_status.sh`](../scripts/factory_status.sh)** | Operational telemetry cockpit rendering live state, active tasks, and test health. |
| **[`scripts/build_cvm_image.sh`](../scripts/build_cvm_image.sh)** | Builds hermetic CVM Docker container images. |
| **[`scripts/build_cvm_iso.sh`](../scripts/build_cvm_iso.sh)** | Builds bootable hybrid live ISO appliances. |
| **[`scripts/build_kvm_image.sh`](../scripts/build_kvm_image.sh)** | Builds bootable `.qcow2`/`.raw` KVM virtual disk appliances. |
| **[`scripts/show_dos_logo.sh`](../scripts/show_dos_logo.sh)** | Displays the retro 1990s 16-color ANSI DOS logo. |

---

## 2. Universal Astral `uv` Toolchain Support

All scripts in `scripts/` dynamically leverage Astral `uv` (`uv run pytest`, `uv venv`, `uv pip`) per Standard 49, gracefully falling back to standard `python3` and `virtualenv` without blocking execution.
