# Standard 46: KVM Hardware Virtual Machine Appliance & Virtual Disk Image Generation

**Status:** RATIFIED  
**Category:** Appliances, Virtualization & Packaging (Tier 10: Infrastructure & Utility)  
**Applies to:** DarkOS packaging pipeline, `CVMDiskImageBuilder`, `darkos kvm build`, and hypervisor deployment runtimes.

---

## 1. Context & Purpose
DarkOS appliances provide self-contained, reproducible operational environments. While Docker/OCI images (`Standard 41`) and live ISO appliances enable containerized and bare-metal live booting, enterprise cloud environments and virtualization clusters (QEMU, KVM, Proxmox, OpenStack, AWS) mandate partitioned, sparse virtual disk images (`qcow2`, `raw`).

Standard 44 defines the architectural invariants and pipeline for synthesizing bootable KVM disk appliances directly from DarkOS container rootfs and appliance templates without requiring unprivileged host root permissions.

---

## 2. Invariants & Requirements

1. **Unprivileged User-Space Filesystem Population:**
   - Disk synthesis must never require host `root` or `sudo losetup` privileges.
   - The ext4 filesystem volume must be synthesized in user space utilizing `mke2fs -d <rootfs_dir>` or equivalent unprivileged tooling.
2. **Sparse Allocation & Format Standardization:**
   - The primary emission format is `.qcow2` (QEMU Copy-On-Write v3) supporting sparse allocation, compression, and snapshot chaining.
   - Raw disk images (`.raw`) are supported via stream conversion (`qemu-img convert -O raw`).
3. **Partition & Bootloader Architecture:**
   - Disk images must include a hybrid partition table (GPT + BIOS Boot Partition for legacy MBR compatibility, and EFI System Partition for modern UEFI hypervisors).
   - GRUB2 serves as the default bootloader, loading the pre-seeded kernel (`vmlinuz`) and initial ramdisk (`initrd.img`).
4. **Cloud-Init NoCloud Headless Provisioning:**
   - Disk appliances must support automated Cloud-Init provisioning via an attached NoCloud seed volume or drive containing `user-data` and `meta-data`.
   - On first boot, Cloud-Init executes `darkos-birth.service`, executing repository scaffolding and birth verification.
5. **Deterministic Artifact Naming & Manifest Registration:**
   - Default artifact path: `dist/darkos-cvm.qcow2`.
   - Every generated disk image must be registered in `docs/capabilities.json` under `CAP-IMAGE-KVM`.

---

## 3. Tooling Pipeline Architecture

```mermaid
flowchart TD
    A["DarkOS Appliance Container (CVMImageBuilder)"] -->|docker export / unpack| B["Extracted Rootfs Tree"]
    B -->|mke2fs -d (unprivileged ext4)| C["Raw Partition Image"]
    C -->|GRUB2 bootloader + GPT layout| D["Partitioned Raw Disk"]
    D -->|qemu-img convert -O qcow2 -c| E["Compressed Sparse qcow2 Image"]
    F["CloudInitConfig (user-data/meta-data)"] -->|mkisofs / NoCloud| G["Seed Configuration Volume"]
    E & G --> H["Ready-to-Boot KVM / QEMU Appliance"]
```

---

## 4. Verification & Validation
- **Command:** `pytest test/test_kvm_image_builder.py`
- **CLI Gate:** `darkos capabilities --verify`
