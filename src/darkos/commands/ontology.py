"""
DarkOS CLI: 4-Tier Realist Ontological Framework & Fleet Spidering Command.
Implements BFO 2020, CCO, DSF Domain Ontology, and OntoLogic compilation.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from .ontology_bil import handle_bil_command, register_bil_subparser
from .ontology_corpus import handle_corpus_command
from .ontology_firewall import handle_firewall_command
from .ontology_lifting_cmd import handle_align_command, handle_lift_command
from .ontology_propose import handle_propose_action
from .ontology_query import handle_query_command, handle_serialize_command
from .ontology_reasoner import handle_reasoner_command
from .ontology_spider import handle_spider_action, handle_status_action
from ..ontology.ontology import OntologySpider
from ..ontology.ontology_reasoner import OntologyReasoner


class OntologyCommand(BaseCommand):
    """Command managing 4-tier ontological models, OntoLogic compilation, and component fleet spidering."""

    @property
    def name(self) -> str:
        return "ontology"

    @property
    def help(self) -> str:
        return "Inspect, compile, and spider 4-tier BFO/CCO/DSF ontologies across component repositories"

    @property
    def aliases(self) -> List[str]:
        return ["onto", "bfo"]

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
            dest="ontology_action",
            help="Ontology action (status, spider, lint, verify, corpus, reasoner, firewall)",
        )

        # 1. status
        status_p = sub_actions.add_parser("status", help="Display status of local 4-tier ontology foundation")
        status_p.add_argument("--json", action="store_true", help="Output telemetry as JSON")

        # 2. spider
        spider_p = sub_actions.add_parser("spider", help="Spider component repositories and seed Tier 4 ontologies")
        spider_p.add_argument("--root", action="append", help="Root directory to spider (can specify multiple)")
        spider_p.add_argument("--max-depth", type=int, default=3, help="Maximum traversal depth (default: 3)")
        spider_p.add_argument("--dry-run", action="store_true", help="Simulate spidering without writing files")
        spider_p.add_argument("--json", action="store_true", help="Output results as JSON")

        # 3. lint
        lint_p = sub_actions.add_parser("lint", help="Lint a target .logic file using native OntoLogic compiler")
        lint_p.add_argument("--file", default="ontology/factory_domain.logic", help="Target .logic file to validate")

        # 4. verify
        verify_p = sub_actions.add_parser("verify", help="Verify 4-tier ontology completeness and syntax")
        verify_p.add_argument("--consistency", action="store_true", help="Validate DL satisfiability and SMT invariants")
        verify_p.add_argument("--json", action="store_true", help="Output results as JSON")

        # 5. corpus
        corpus_p = sub_actions.add_parser("corpus", help="Inspect and verify normative BFO 2020 & CCO corpus")
        corpus_sub = corpus_p.add_subparsers(dest="corpus_action", help="Corpus action (list, verify, inspect)")
        list_c = corpus_sub.add_parser("list", help="List vendored normative modules")
        list_c.add_argument("--json", action="store_true", help="Output results as JSON")
        ver_c = corpus_sub.add_parser("verify", help="Verify cryptographic integrity of normative modules")
        ver_c.add_argument("--json", action="store_true", help="Output results as JSON")
        insp_c = corpus_sub.add_parser("inspect", help="Inspect a specific normative module")
        insp_c.add_argument("module", help="Name of module to inspect")
        insp_c.add_argument("--json", action="store_true", help="Output results as JSON")

        # 6. reasoner
        reasoner_p = sub_actions.add_parser("reasoner", help="Description Logic reasoning and SMT co-solver verification")
        reasoner_sub = reasoner_p.add_subparsers(dest="reasoner_action", help="Reasoner action (verify, subsumption, predicates)")
        r_ver = reasoner_sub.add_parser("verify", help="Verify concept satisfiability and SMT invariants")
        r_ver.add_argument("--json", action="store_true", help="Output results as JSON")
        r_sub = reasoner_sub.add_parser("subsumption", help="Test subsumption relation between two concepts")
        r_sub.add_argument("child", help="Child concept IRI")
        r_sub.add_argument("parent", help="Parent concept IRI")
        r_sub.add_argument("--json", action="store_true", help="Output results as JSON")
        r_pred = reasoner_sub.add_parser("predicates", help="Print generated SMT predicate assertions")
        r_pred.add_argument("--json", action="store_true", help="Output results as JSON")

        # 7. firewall
        fw_p = sub_actions.add_parser("firewall", help="Validate payloads against formal ontologies and SHACL shapes")
        fw_p.add_argument("target", nargs="?", default="planning/factory.config.json", help="Target file or directory")
        fw_p.add_argument("--shape", "-s", help="Custom SHACL shapes file (.ttl)")
        fw_p.add_argument("--ontology", "-o", help="Custom ontology axioms file (.ttl)")
        fw_p.add_argument("--repair", action="store_true", help="Compute RFC 6902 JSON Patch repairs")
        fw_p.add_argument("--in-place", action="store_true", help="Apply repairs in-place (used with --repair)")
        fw_p.add_argument("--fail-on-warning", action="store_true", help="Strict quality gates")
        fw_p.add_argument("--json", action="store_true", help="Output results as JSON")

        # 8. query
        query_p = sub_actions.add_parser("query", help="Execute SPARQL 1.1 queries against an ontology graph")
        query_p.add_argument("query", nargs="?", help="SPARQL query string")
        query_p.add_argument("--sparql", "-s", help="SPARQL query string")
        query_p.add_argument("--file", "-f", help="Target ontology file (.ttl)")
        query_p.add_argument("--json", action="store_true", help="Output results as JSON")

        # 9. serialize
        ser_p = sub_actions.add_parser("serialize", help="Serialize ontology graph (turtle, ntriples, jsonld)")
        ser_p.add_argument("input_file", help="Input RDF file (.ttl)")
        ser_p.add_argument("--format", "-F", choices=["turtle", "ntriples", "jsonld"], default="turtle")
        ser_p.add_argument("--output", "-o", help="Output file (default stdout)")

        # 10. lift
        lift_p = sub_actions.add_parser("lift", help="Lift Python source AST into RDF ontology triples")
        lift_p.add_argument("target", help="Target Python file or directory")
        lift_p.add_argument("--format", "-F", choices=["turtle", "ntriples", "jsonld"], default="turtle")
        lift_p.add_argument("--output", "-o", help="Output file (default stdout)")

        # 11. align
        align_p = sub_actions.add_parser("align", help="Align SARIF security reports or SBOMs into RDF graph")
        align_p.add_argument("file", help="Input SARIF or SBOM JSON file")
        align_p.add_argument("--type", "-t", choices=["auto", "sarif", "sbom"], default="auto")
        align_p.add_argument("--format", "-F", choices=["turtle", "ntriples", "jsonld"], default="turtle")
        align_p.add_argument("--output", "-o", help="Output file (default stdout)")

        # 12. bil (Tier 20 Bounded Invariant Logic & CLIF Translator)
        register_bil_subparser(sub_actions)

        # 13. propose
        propose_p = sub_actions.add_parser(
            "propose",
            help="Propose product-specific BFO/CCO/DSF-O domain ontology (.ttl + .logic)",
        )
        propose_p.add_argument("--target-dir", type=Path, default=Path("."), help="Target repository directory (default: .)")
        propose_p.add_argument("--dry-run", action="store_true", help="Simulate proposal without writing files")
        propose_p.add_argument("--json", action="store_true", help="Output results as JSON")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "ontology_action", None) or "status"

        if action == "status":
            return handle_status_action(args)
        elif action == "spider":
            return handle_spider_action(args)
        elif action == "lint":
            return self._execute_lint(args)
        elif action == "verify":
            return self._execute_verify(args)
        elif action == "corpus":
            return handle_corpus_command(args)
        elif action == "reasoner":
            return handle_reasoner_command(args)
        elif action == "firewall":
            return handle_firewall_command(args)
        elif action == "query":
            return handle_query_command(args)
        elif action == "serialize":
            return handle_serialize_command(args)
        elif action == "lift":
            return handle_lift_command(args)
        elif action == "align":
            return handle_align_command(args)
        elif action == "bil":
            return handle_bil_command(args)
        elif action == "propose":
            return handle_propose_action(args)

        print(f"Unknown ontology action: {action}", file=sys.stderr)
        return 1

    def _execute_lint(self, args: argparse.Namespace) -> int:
        logic_file = getattr(args, "file", "ontology/factory_domain.logic")
        res = OntologySpider.lint_with_ontologic(logic_file)

        if res.get("success", False):
            print(f"✅ [OntoLogic] Validation passed for: {logic_file}")
            if res.get("output"):
                print(f"   {res['output']}")
            return 0
        else:
            print(f"❌ [OntoLogic] Validation failed for: {logic_file}", file=sys.stderr)
            if res.get("error"):
                print(f"   {res['error']}", file=sys.stderr)
            return 1

    def _execute_verify(self, args: argparse.Namespace) -> int:
        root = Path.cwd()
        onto_dir = root / "ontology"

        required_files = [
            "tier1_bfo_2020.ttl", "tier2_cco_midlevel.ttl", "tier3_factory_domain.ttl", "domain_schema.ttl",
            "bfo_2020.logic", "cco_core.logic", "factory_domain.logic", "bfo_binding.cql",
        ]
        missing = [rf for rf in required_files if not (onto_dir / rf).is_file()]
        lint_res = OntologySpider.lint_with_ontologic(onto_dir / "factory_domain.logic")

        consistency_res = None
        consistency_ok = True
        if getattr(args, "consistency", False):
            r = OntologyReasoner()
            r.load_normative_corpus()
            res = r.check_consistency()
            consistency_ok = res.is_consistent
            consistency_res = {"consistent": res.is_consistent, "classes": res.total_classes, "latency_ms": res.execution_ms}

        success = len(missing) == 0 and lint_res.get("success", True) and consistency_ok
        data = {
            "all_files_present": len(missing) == 0,
            "missing_files": missing,
            "ontologic_lint": lint_res,
            "consistency_check": consistency_res,
            "verified": success,
        }

        if getattr(args, "json", False):
            print(json.dumps(data, indent=2))
            return 0 if success else 1

        print("🔍 [DarkOS] 4-Tier Ontology Verification Gate")
        if missing:
            print(f"❌ Missing files in {onto_dir}: {missing}", file=sys.stderr)
            return 1
        print("  ✅ All 8 canonical 4-tier ontology manifests present.")
        if lint_res.get("success", False):
            print("  ✅ OntoLogic SMT logic validation passed.")
        else:
            print(f"  ❌ OntoLogic lint failed: {lint_res.get('error') or 'unknown error'}", file=sys.stderr)
        if consistency_res:
            print(f"  ✅ DL Satisfiability verified ({consistency_res['classes']} classes in {consistency_res['latency_ms']:.2f}ms).")
        return 0 if success else 1
