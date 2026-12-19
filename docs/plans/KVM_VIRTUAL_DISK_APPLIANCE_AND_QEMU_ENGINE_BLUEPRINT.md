# KVM Hardware Virtual Machine Appliance & QEMU Engine Blueprint

**Document Identifier:** `BLUEPRINT-KVM-APPLIANCE-2026-01`  
**Status:** RATIFIED & READY FOR EXECUTION  
**Target Milestone:** Milestone 35 (v1.35.0)  
**Governance:** Standard 01 (SDD), Standard 31 (Modularity), Standard 37 (Determinism & Reproducibility), Standard 41 (Toulmin Argumentation), Standard 46 (KVM Hardware Virtualization & Disk Image Generation)

---

## 1. Executive Summary & Hardware Virtualization Intent

While container virtualization (`CVMExecutor` in Docker/Podman) provides lightweight process sandboxing, it shares the host Linux kernel, preventing deep kernel-level testing, hardware virtualization verification, custom filesystem mounting, and hermetic cross-OS hypervisor appliance deployment. 

Milestone 35 elevates DarkOS into a complete, standalone **KVM/QEMU Hardware Virtual Machine Appliance**. DarkOS will build, format, compress, package, and execute bootable virtual machine disk images (`qcow2`, `raw`) with Cloud-Init / NoCloud headless provisioning and hardware-virtualized execution.

### Tooling Rationale & User-Space Hermeticism
1. **User-Space ext4 Population (`mke2fs -d`):** Rather than requiring host `root` privileges or dangerous loopback devices (`losetup`, `mount`), DarkOS uses `mke2fs -d <rootfs_dir> -t ext4 <image_file>` from `e2fsprogs` to generate and populate ext4 partitions directly in unprivileged user-space.
2. **Qcow2 Sparse Compression (`qemu-img convert`):** Uncompressed ext4 raw disks are compressed into sparse, copy-on-write `qcow2` images with zlib/zstd clustering.
3. **Hardware Acceleration with TCG Software Fallback:** Probes `/dev/kvm` read/write permissions. If available, launches QEMU with `-enable-kvm`. If absent (e.g., standard GitHub Actions runners, nested container environments), gracefully degrades to multi-threaded software emulation: `qemu-system-x86_64 -accel tcg,thread=multi -cpu max`.

---

## 2. KVM Appliance Generation & Execution Pipeline

```mermaid
flowchart LR
    subgraph BuildPhase ["1. Appliance Disk Synthesis Pipeline"]
        A["DarkOS Base Image<br/>(docker/Dockerfile.cvm)"] --> B["Rootfs Extraction<br/>(docker export / squashfs)"]
        B --> C["User-Space ext4 Population<br/>(mke2fs -d rootfs/)"]
        C --> D["GRUB2 Bootloader<br/>(EFI + BIOS Hybrid MBR)"]
        D --> E["qemu-img convert<br/>(Sparse .qcow2 Compression)"]
        E --> F["Cloud-Init NoCloud<br/>(user-data + meta-data)"]
    end

    subgraph RuntimePhase ["2. Hardware Virtualized Execution (KVMExecutor)"]
        F --> G{"Probe /dev/kvm<br/>Accessibility"}
        G -->|Hardware KVM Available| H["KVM Accelerated Run<br/>(qemu -enable-kvm -m 2G)"]
        G -->|No KVM / CI Runner| I["TCG Emulation Fallback<br/>(qemu -accel tcg,thread=multi)"]
        H --> J["darkos-birth.service<br/>(Autonomous Self-Bootstrap)"]
        I --> J
    end
```

---

## 3. Disk Partition Architecture & GPT Layout

The generated disk image utilizes a dual-boot Hybrid GPT layout supporting both modern UEFI firmware and legacy BIOS bootloaders:

```
+---------------------------------------------------------------------------------+
| Protective MBR (LBA 0) - Legacy Boot Code & 0xEE Protective Partition          |
+---------------------------------------------------------------------------------+
| Primary GPT Header & Partition Array (LBA 1-33)                                 |
+---------------------------------------------------------------------------------+
| Partition 1: EFI System Partition (ESP)                                         |
| • Type: C12A7328-F81F-11D2-BA4B-00A0C93EC93B (FAT32, /boot/efi, 128 MB)       |
| • Contents: /EFI/BOOT/BOOTX64.EFI (GRUB2 EFI Binary)                            |
+---------------------------------------------------------------------------------+
| Partition 2: BIOS Boot Partition                                                |
| • Type: 21686148-6449-6E6F-744E-656564454649 (1 MB, unformatted)               |
| • Contents: GRUB2 core.img for legacy BIOS MBR compatibility                   |
+---------------------------------------------------------------------------------+
| Partition 3: DarkOS Root Filesystem (RootFS)                                    |
| • Type: 0FC63DAF-8483-4772-8E79-3D69D8477DE4 (ext4, /, 10-20 GB)              |
| • Generated via user-space: mke2fs -d <rootfs_dir> -t ext4                      |
| • Label: "darkos-rootfs", UUID: deterministic or random                         |
+---------------------------------------------------------------------------------+
| Partition 4: Cloud-Init NoCloud Configuration (CIDATA)                          |
| • Type: EBD0A0A2-B9E5-4433-87C0-68B6B72699C7 (FAT16/ISO9660, 64 MB)            |
| • Label: "CIDATA" (Files: /user-data, /meta-data, /vendor-data)                 |
+---------------------------------------------------------------------------------+
| Secondary / Backup GPT Header & Partition Array (Last 33 LBAs)                  |
+---------------------------------------------------------------------------------+
```

---

## 4. Cloud-Init NoCloud Headless Provisioning Contract

Upon hypervisor power-on, Cloud-Init automatically mounts the `CIDATA` volume and provisions the headless instance:

### 4.1 `meta-data` Schema
```yaml
instance-id: darkos-appliance-01
local-hostname: darkos-node
```

### 4.2 `user-data` Schema
```yaml
#cloud-config
users:
  - name: darkos
    gecos: DarkOS Operator
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    lock_passwd: true

write_files:
  - path: /etc/darkos/appliance.json
    owner: darkos:darkos
    permissions: '0644'
    content: |
      {
        "tier": 50,
        "runtime": "kvm",
        "version": "1.35.0",
        "auto_boot": true
      }

runcmd:
  - [ systemctl, enable, --now, darkos-birth.service ]
```

---

## 5. Execution Runtime & QEMU Engine (`KVMExecutor`)

The `KVMExecutor` extends `BaseExecutor` in `src/darkos/control/executor.py`:

```python
class KVMExecutor(BaseExecutor):
    """Executes commands inside a hardware-accelerated QEMU/KVM virtual machine."""

    def __init__(self, image_path: Path, memory_mb: int = 2048, cpus: int = 2):
        self.image_path = image_path
        self.memory_mb = memory_mb
        self.cpus = cpus
        self.has_kvm = self._check_kvm_available()

    def _check_kvm_available(self) -> bool:
        kvm_dev = Path("/dev/kvm")
        return kvm_dev.exists() and os.access(kvm_dev, os.R_OK | os.W_OK)

    def format_qemu_args(self, cmd: str) -> list[str]:
        args = ["qemu-system-x86_64", "-m", str(self.memory_mb), "-smp", str(self.cpus)]
        if self.has_kvm:
            args.extend(["-enable-kvm", "-cpu", "host"])
        else:
            args.extend(["-accel", "tcg,thread=multi", "-cpu", "max"])
        args.extend([
            "-drive", f"file={self.image_path},if=virtio,format=qcow2",
            "-netdev", "user,id=net0,hostfwd=tcp::2222-:22",
            "-device", "virtio-net-pci,netdev=net0",
            "-nographic", "-serial", "stdio"
        ])
        return args
```

---

## 6. Formal Toulmin Argumentation Analysis

- **Claim:** Adding native KVM virtual disk generation (`qcow2`) and `KVMExecutor` transforms DarkOS from a host-dependent scripting suite into an operating platform with hardware-level isolation.
- **Grounds (Evidence):**
  1. Docker containers cannot boot custom Linux kernels or verify systemd units (`darkos-birth.service`).
  2. Nested container CI environments fail when Docker socket mounting is blocked by security policies.
  3. QEMU user-mode and system-mode emulation runs without requiring root privileges.
- **Warrant:** Providing a pure user-space disk generation pipeline (`mke2fs -d` + `qemu-img`) guarantees that any developer or CI runner can synthesize bootable virtual disks without host root access.
- **Backing:** Standard 37 (Determinism & Reproducibility) and Standard 46 (Hardware Virtualization) mandate hermetic appliances that boot consistently across bare-metal, hypervisors, and cloud environments.
- **Rebuttal & Counter-Constraint:**
  - *Counter:* QEMU without KVM acceleration is slow.
  - *Synthesis:* `KVMExecutor` dynamically detects `/dev/kvm`. On developer machines and bare-metal, full hardware speed is achieved; on CI runners lacking nested KVM, multi-threaded TCG (`-accel tcg,thread=multi`) runs tests with adjusted timeouts.

---

## 7. Five-Phase Implementation Breakdown (Milestone 35)

- [ ] **Phase 35.1: Architectural Specification & Tooling Contract (`Standard 46`)**
- [ ] **Phase 35.2: Control Layer KVM Disk Builder (`CVMDiskImageBuilder` in `src/darkos/control/image.py`)**
- [ ] **Phase 35.3: DarkOS CLI Interface (`darkos kvm build` & `darkos image build --format qcow2`)**
- [ ] **Phase 35.4: Hardware Virtualization Execution Runtime (`KVMExecutor` in `src/darkos/control/executor.py`)**
- [ ] **Phase 35.5: Comprehensive Verification Suite & Capability Manifest Synchronization (`test/test_kvm_image_builder.py`)**
