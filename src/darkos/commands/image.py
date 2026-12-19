"""
DarkOS CLI: Container Image, Bootable ISO Appliance & Birth/Update Command.
Implements Standard 41.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.image_report import (
    birth_payload,
    build_payload,
    iso_payload,
    resolve_action,
    sync_payload,
)
from ..control.image import (
    CVMImageBuilder,
    CVMISOBuilder,
    BirthLifecycle,
    UpdateClient,
)


class ImageCommand(BaseCommand):
    """Command managing CVM container images, ISO appliances, birth lifecycle, and updates."""

    @property
    def name(self) -> str:
        return "image"

    @property
    def help(self) -> str:
        return "Build custom CVM container images, bootable ISO appliances, and manage birth/update lifecycles"

    @property
    def aliases(self) -> List[str]:
        return ["iso", "appliance", "birth", "update"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )

        sub_actions = parser.add_subparsers(
            dest="image_action",
            help="Appliance action to execute (build, iso, birth, update)",
        )

        # 1. build (Container Image)
        build_p = sub_actions.add_parser("build", help="Build custom CVM container image")
        build_p.add_argument("--tag", default="darkos/cvm:latest", help="Container image tag")
        build_p.add_argument("--dockerfile", default=None, help="Path to custom Dockerfile")
        build_p.add_argument("--context", default=None, help="Build context directory")
        build_p.add_argument("--lang", default=None, metavar="LANG",
                            help="Language profile image (python default, rust -> darkos/cvm-rust:latest)")
        build_p.add_argument("--push", action="store_true", help="Push to container registry after build")
        build_p.add_argument("--no-cache", action="store_true", help="Do not use cache during build")
        build_p.add_argument("--dry-run", action="store_true", help="Simulate container build")

        # 2. iso (Bootable Live ISO)
        iso_p = sub_actions.add_parser("iso", help="Build bootable live ISO appliance")
        iso_p.add_argument("--output", default="darkos-cvm.iso", help="Output ISO file path")
        iso_p.add_argument("--label", default="DARKOS_LIVE", help="Volume label for ISO")
        iso_p.add_argument("--dry-run", action="store_true", help="Simulate ISO build")
        iso_p.add_argument("--allow-stub", action="store_true", help="Permit fallback dummy stub if xorriso is absent")
        iso_p.add_argument("--strict", action="store_true", help="Require valid xorriso/grub toolchain")


        # 3. birth (First-Boot Autonomous Scaffolding)
        birth_p = sub_actions.add_parser("birth", help="Execute first-boot zero-touch workspace birth")
        birth_p.add_argument("--workspace", default="/workspace", help="Target workspace path")
        birth_p.add_argument("--name", default=None, help="Project name")
        birth_p.add_argument("--tier", type=int, default=60, help="Poset stratum tier")
        birth_p.add_argument("--executor", default="docker", help="Sandbox execution engine")
        birth_p.add_argument("--auto-update", action="store_true", default=True, help="Auto-sync upstream updates")

        # 4. update (Post-Birth Upstream Update Acquisition)
        update_p = sub_actions.add_parser("update", help="Acquire upstream standards and template updates")
        update_p.add_argument("--upstream", default=None, help="Upstream git repository URL")
        update_p.add_argument("--target", default=".", help="Target workspace path")
        update_p.add_argument("--check-only", action="store_true", help="Only check for available updates")
        update_p.add_argument("--dry-run", action="store_true", help="Simulate update synchronization")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "image_action", None)

        # If invoked via alias 'iso', 'birth', or 'update' without explicit action subcommand
        action = resolve_action(action, getattr(args, "command", "image"))

        if action in ("build", "image"):
            tag = getattr(args, "tag", "darkos/cvm:latest")
            dockerfile = getattr(args, "dockerfile", None)
            context = getattr(args, "context", None)
            lang = getattr(args, "lang", None)
            push = getattr(args, "push", False)
            no_cache = getattr(args, "no_cache", False)
            dry_run = getattr(args, "dry_run", False)

            if lang == "rust" and tag == "darkos/cvm:latest":
                tag = "darkos/cvm-rust:latest"
            print(f"📦 [DarkOS] Building Container Image: {tag} (Standard 41)"
                  + (f" [lang={lang}]" if lang else ""))
            res = CVMImageBuilder.build_image(
                tag=tag,
                dockerfile=dockerfile,
                context_dir=context,
                dry_run=dry_run,
                push=push,
                no_cache=no_cache,
                lang=lang,
            )

            if getattr(args, "json", False):
                print(json.dumps(build_payload(res), indent=2))
            else:
                if res.success:
                    verb = "dry-run ok for" if dry_run else "successfully built"
                    print(f"✅ Container image '{res.tag}' {verb}.")
                    if res.output:
                        print(res.output)
                else:
                    print(f"❌ Image build failed: {res.error}", file=sys.stderr)
            return 0 if res.success else 1

        elif action == "iso":
            output_iso = getattr(args, "output", "darkos-cvm.iso")
            label = getattr(args, "label", "DARKOS_LIVE")
            dry_run = getattr(args, "dry_run", False)
            allow_stub = getattr(args, "allow_stub", False)
            strict = getattr(args, "strict", False)

            print(f"💿 [DarkOS] Building Live Bootable ISO Appliance: {output_iso} (Standard 41)")
            iso_res = CVMISOBuilder.build_iso(
                output_path=output_iso,
                label=label,
                dry_run=dry_run,
                allow_stub=allow_stub,
                strict=strict,
            )


            if getattr(args, "json", False):
                print(json.dumps(iso_payload(iso_res), indent=2))
            else:
                if iso_res.success:
                    print(f"✅ Bootable ISO '{output_iso}' successfully built.")
                    if iso_res.output:
                        print(iso_res.output)
                else:
                    print(f"❌ ISO build failed: {iso_res.error}", file=sys.stderr)
            return 0 if iso_res.success else 1

        elif action == "birth":
            workspace = getattr(args, "workspace", "/workspace")
            pname = getattr(args, "name", None)
            tier = getattr(args, "tier", 60)
            executor = getattr(args, "executor", "docker")
            auto_update = getattr(args, "auto_update", True)

            print(f"🌱 [DarkOS] Executing Autonomous Appliance Birth on: {workspace}")
            birth_res = BirthLifecycle.execute_birth(
                workspace_path=workspace,
                project_name=pname,
                tier=tier,
                executor=executor,
                auto_update=auto_update,
            )

            if getattr(args, "json", False):
                print(json.dumps(birth_payload(birth_res), indent=2))
            else:
                print(f"  • Initialized       : {birth_res.initialized}")
                print(f"  • Compliance Passed : {birth_res.compliance_passed}")
                print(f"  • Upstream Updated  : {birth_res.updated}")
                if birth_res.errors:
                    print(f"  ⚠️ Errors encountered: {birth_res.errors}")
                else:
                    print("🎉 Appliance Birth Complete: Sovereign node operational.")
            return 0 if birth_res.compliance_passed else 1

        elif action == "update":
            upstream = getattr(args, "upstream", None)
            target = getattr(args, "target", ".")
            check_only = getattr(args, "check_only", False)
            dry_run = getattr(args, "dry_run", False)

            if check_only:
                check_res = UpdateClient.check_updates(upstream_url=upstream)
                print(f"🔍 [DarkOS] Upstream Update Check: {check_res.message}")
                return 0
            else:
                print(f"🔄 [DarkOS] Synchronizing Upstream Updates for: {target}")
                sync_res = UpdateClient.sync_updates(
                    target_path=target,
                    upstream_url=upstream,
                    dry_run=dry_run,
                )
                if getattr(args, "json", False):
                    print(json.dumps(sync_payload(sync_res), indent=2))
                else:
                    if sync_res.success:
                        print(f"✅ {sync_res.message}")
                    else:
                        print(f"❌ Update sync failed: {sync_res.message}", file=sys.stderr)
                return 0 if sync_res.success else 1

        else:
            print(f"❌ Unknown appliance action: {action}", file=sys.stderr)
            return 1
