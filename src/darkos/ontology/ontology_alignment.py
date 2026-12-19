"""
DarkOS Control Layer: Multi-Schema Security & SBOM Semantic Aligner.
Aligns SARIF vulnerability reports and SPDX/CycloneDX SBOMs into DSF-O entities.
"""

from typing import Any, Dict, List, Optional
from .ontology_graph import DSFO, Literal, RDF, RDFS, TypedRDFGraph, URIRef


class AlignmentError(Exception):
    """Base exception for ontology alignment operations."""


class SchemaAligner:
    """Translates third-party security and dependency formats into DSF-O ontology models."""

    @classmethod
    def align_sarif(
        cls,
        sarif_data: Dict[str, Any],
        graph: Optional[TypedRDFGraph] = None,
        run_id: str = "default_run",
    ) -> TypedRDFGraph:
        """Translates SARIF static analysis results into dsfo:SecurityVulnerability triples."""
        g = graph if graph is not None else TypedRDFGraph()
        runs = sarif_data.get("runs", [])
        finding_count = 0

        for r_idx, run in enumerate(runs):
            tool_name = run.get("tool", {}).get("driver", {}).get("name", "Analyzer")
            results = run.get("results", [])

            for res_idx, res in enumerate(results):
                rule_id = res.get("ruleId", f"RULE-{res_idx}")
                level = res.get("level", "warning")
                msg_text = res.get("message", {}).get("text", "")
                finding_count += 1

                clean_rule = rule_id.replace(":", "_").replace("/", "_")
                vuln_uri = URIRef(f"urn:darkos:vulnerability:{run_id}:{clean_rule}:{finding_count}")

                g.add(vuln_uri, RDF.type, DSFO["SecurityVulnerability"])
                g.add(vuln_uri, RDFS.label, Literal(f"[{tool_name}] {rule_id}"))
                g.add(vuln_uri, DSFO["ruleId"], Literal(rule_id))
                g.add(vuln_uri, DSFO["severityLevel"], Literal(level))
                if msg_text:
                    g.add(vuln_uri, DSFO["defectMessage"], Literal(msg_text.strip()))

                # Process location references
                for loc in res.get("locations", []):
                    phys = loc.get("physicalLocation", {})
                    uri_val = phys.get("artifactLocation", {}).get("uri")
                    line_no = phys.get("region", {}).get("startLine")

                    if uri_val:
                        clean_loc = uri_val.replace("\\", "/").lstrip("/").replace("/", "_").replace(".", "_")
                        file_uri = URIRef(f"urn:darkos:module:{clean_loc}")
                        g.add(vuln_uri, DSFO["defectOf"], file_uri)
                        g.add(file_uri, DSFO["hasDefect"], vuln_uri)
                    if line_no is not None:
                        g.add(vuln_uri, DSFO["startLine"], Literal(line_no))

        return g

    @classmethod
    def align_sbom(
        cls,
        sbom_data: Dict[str, Any],
        graph: Optional[TypedRDFGraph] = None,
    ) -> TypedRDFGraph:
        """Translates SPDX or CycloneDX SBOM manifests into dsfo:PackageDependency triples."""
        g = graph if graph is not None else TypedRDFGraph()

        # Check for SPDX format
        if "packages" in sbom_data:
            cls._align_spdx_packages(sbom_data.get("packages", []), g)
        # Check for CycloneDX format
        elif "components" in sbom_data:
            cls._align_cyclonedx_components(sbom_data.get("components", []), g)
        else:
            raise AlignmentError("Unrecognized SBOM format: missing 'packages' (SPDX) or 'components' (CycloneDX)")

        return g

    @classmethod
    def _align_spdx_packages(cls, packages: List[Dict[str, Any]], g: TypedRDFGraph) -> None:
        """Extracts SPDX packages into dsfo:PackageDependency entities."""
        for pkg in packages:
            name = pkg.get("name")
            ver = pkg.get("versionInfo", "unspecified")
            lic = pkg.get("licenseConcluded") or pkg.get("licenseDeclared")
            if not name:
                continue

            clean_name = name.replace("/", "_").replace("@", "").replace(":", "_")
            pkg_uri = URIRef(f"urn:darkos:package:{clean_name}:{ver}")

            g.add(pkg_uri, RDF.type, DSFO["PackageDependency"])
            g.add(pkg_uri, RDFS.label, Literal(f"{name}@{ver}"))
            g.add(pkg_uri, DSFO["packageName"], Literal(name))
            g.add(pkg_uri, DSFO["packageVersion"], Literal(ver))
            if lic and lic != "NOASSERTION":
                g.add(pkg_uri, DSFO["hasLicense"], Literal(str(lic)))

    @classmethod
    def _align_cyclonedx_components(cls, components: List[Dict[str, Any]], g: TypedRDFGraph) -> None:
        """Extracts CycloneDX components into dsfo:PackageDependency entities."""
        for comp in components:
            name = comp.get("name")
            ver = comp.get("version", "unspecified")
            purl = comp.get("purl")
            if not name:
                continue

            clean_name = name.replace("/", "_").replace("@", "").replace(":", "_")
            pkg_uri = URIRef(f"urn:darkos:package:{clean_name}:{ver}")

            g.add(pkg_uri, RDF.type, DSFO["PackageDependency"])
            g.add(pkg_uri, RDFS.label, Literal(f"{name}@{ver}"))
            g.add(pkg_uri, DSFO["packageName"], Literal(name))
            g.add(pkg_uri, DSFO["packageVersion"], Literal(ver))
            if purl:
                g.add(pkg_uri, DSFO["purl"], Literal(purl))

            licenses = comp.get("licenses", [])
            for lic_entry in licenses:
                lic_name = lic_entry.get("license", {}).get("id") or lic_entry.get("license", {}).get("name")
                if lic_name:
                    g.add(pkg_uri, DSFO["hasLicense"], Literal(lic_name))
