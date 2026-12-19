"""
DarkOS CLI: Cryptographic Command Execution Handlers.
Implements execution logic for PKI, identity lifecycle, and PASETO token operations.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from typing import Optional

from ..crypto.gateway import SecurityGateway
from ..crypto.identity import ComponentPKIEngine
from ..crypto.keystore import KeyStoreError, LocalKeyStore
from ..crypto.models import ComponentIdentityDocument, KeyType, TrustAnchor
from ..crypto.paseto import PasetoTokenEngine


def handle_init(args: argparse.Namespace, keystore: LocalKeyStore) -> int:
    component_id = args.component_id
    caps = [c.strip() for c in args.capabilities.split(",") if c.strip()]
    stratum = 0 if args.root else args.stratum

    try:
        if not args.force:
            try:
                keystore.load_cid(component_id)
                print(f"Error: Identity '{component_id}' already exists. Use --force to overwrite.", file=sys.stderr)
                return 1
            except KeyStoreError:
                pass

        signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
        exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

        keystore.save_key(component_id, signing_kp)
        keystore.save_key(component_id, exchange_kp)

        if args.root:
            anchor = TrustAnchor(
                root_id=component_id,
                name=args.name,
                signing_public_key=signing_kp.public_hex(),
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            keystore.save_trust_anchor(anchor)
            cid = ComponentPKIEngine.create_cid(
                component_id=component_id,
                name=args.name,
                domain=args.domain,
                stratum=0,
                signing_keypair=signing_kp,
                exchange_keypair=exchange_kp,
                issuer_id=component_id,
                capabilities=caps,
            )
        else:
            anchor = keystore.load_trust_anchor()
            issuer_kp = None
            issuer_id = None
            if anchor:
                try:
                    issuer_kp = keystore.load_key(anchor.root_id, KeyType.ED25519)
                    issuer_id = anchor.root_id
                except Exception:
                    issuer_kp = None
            cid = ComponentPKIEngine.create_cid(
                component_id=component_id,
                name=args.name,
                domain=args.domain,
                stratum=stratum,
                signing_keypair=signing_kp,
                exchange_keypair=exchange_kp,
                issuer_keypair=issuer_kp,
                issuer_id=issuer_id,
                capabilities=caps,
            )

        keystore.save_cid(cid)

        if getattr(args, "json", False):
            print(cid.to_json())
        else:
            print(f"✅ Initialized cryptographic identity '{component_id}' (Stratum {stratum})")
            print(f"   • Ed25519 Signing Public Key  : {signing_kp.public_hex()}")
            print(f"   • X25519 Exchange Public Key  : {exchange_kp.public_hex()}")
            print(f"   • CID Document Saved          : {keystore.root_dir / f'{component_id}.cid.json'}")
        return 0
    except Exception as e:
        print(f"Error initializing identity: {e}", file=sys.stderr)
        return 1


def handle_id(args: argparse.Namespace, keystore: LocalKeyStore) -> int:
    component_id = args.component_id
    try:
        cid = keystore.load_cid(component_id)
        if getattr(args, "json", False):
            print(cid.to_json())
        else:
            print(f"Component Identity Document: {cid.component_id}")
            print(f"  • Name                : {cid.name}")
            print(f"  • Domain              : {cid.domain}")
            print(f"  • Stratum             : {cid.stratum}")
            print(f"  • Signing Public Key  : {cid.signing_public_key}")
            print(f"  • Exchange Public Key : {cid.exchange_public_key}")
            print(f"  • Issued At           : {cid.issued_at}")
            print(f"  • Expires At          : {cid.expires_at}")
            print(f"  • Capabilities        : {', '.join(cid.capabilities) if cid.capabilities else 'None'}")
            print(f"  • Issuer ID           : {cid.issuer_id}")
            print(f"  • Issuer Signature    : {cid.issuer_signature[:32]}...")
        return 0
    except KeyStoreError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def handle_verify(args: argparse.Namespace, keystore: LocalKeyStore) -> int:
    cid_path = Path(args.cid_path).resolve()
    if not cid_path.exists():
        print(f"Error: CID file not found at {cid_path}", file=sys.stderr)
        return 1

    try:
        cid = ComponentIdentityDocument.from_json(cid_path.read_text(encoding="utf-8"))
        anchor: Optional[TrustAnchor] = None
        if args.anchor:
            anchor_path = Path(args.anchor).resolve()
            anchor = TrustAnchor.from_dict(json.loads(anchor_path.read_text(encoding="utf-8")))
        else:
            anchor = keystore.load_trust_anchor()

        valid, errors = ComponentPKIEngine.verify_cid(cid, trust_anchor=anchor)
        if getattr(args, "json", False):
            out = {
                "valid": valid,
                "component_id": cid.component_id,
                "errors": errors,
                "anchored": anchor is not None,
            }
            print(json.dumps(out, indent=2))
        else:
            if valid:
                print(f"✅ CID verification PASSED for '{cid.component_id}'")
                if anchor:
                    print(f"   • Anchored to Root: {anchor.root_id}")
                else:
                    print("   • Self-signed identity verified")
            else:
                print(f"❌ CID verification FAILED for '{cid.component_id}':")
                for err in errors:
                    print(f"   - {err}")
        return 0 if valid else 1
    except Exception as e:
        print(f"Error reading or verifying CID: {e}", file=sys.stderr)
        return 1


def handle_list(args: argparse.Namespace, keystore: LocalKeyStore) -> int:
    ids = keystore.list_identities()
    if getattr(args, "json", False):
        print(json.dumps(ids, indent=2))
    else:
        print(f"Registered Component Identities ({len(ids)} total):")
        for comp_id in ids:
            print(f"  • {comp_id}")
    return 0


def handle_token_mint(args: argparse.Namespace, keystore: LocalKeyStore) -> int:
    sub = args.sub
    ttl = getattr(args, "ttl", 3600)
    stratum = getattr(args, "stratum", 1)
    caps = [c.strip() for c in getattr(args, "capabilities", "").split(",") if c.strip()]
    now = datetime.now(timezone.utc)
    exp = now + timedelta(seconds=ttl)

    claims = {
        "sub": sub,
        "iss": getattr(args, "issuer_id", None) or "darkos-root",
        "aud": getattr(args, "aud", "darkos.mesh"),
        "stratum": stratum,
        "capabilities": caps,
        "iat": now.isoformat(),
        "exp": exp.isoformat(),
    }

    try:
        anchor = keystore.load_trust_anchor()
        issuer_id = anchor.root_id if anchor else sub
        claims["iss"] = issuer_id

        kp = keystore.load_key(issuer_id, KeyType.ED25519)
        if not kp.private_bytes:
            print(f"Error: Private key for issuer '{issuer_id}' not available in keystore.", file=sys.stderr)
            return 1

        token = PasetoTokenEngine.mint_public(claims, kp.private_bytes)

        if getattr(args, "json", False):
            print(json.dumps({"token": token, "claims": claims}, indent=2))
        else:
            print(f"✅ Minted PASETO v4.public token for '{sub}':")
            print(f"   {token}")
        return 0
    except Exception as e:
        print(f"Error minting token: {e}", file=sys.stderr)
        return 1


def handle_token_verify(args: argparse.Namespace, keystore: LocalKeyStore) -> int:
    token = args.token
    req_cap = getattr(args, "capability", None)
    max_stratum = getattr(args, "max_stratum", None)

    try:
        anchor = keystore.load_trust_anchor()
        gateway = SecurityGateway(trust_anchor=anchor)
        valid, claims, err = gateway.authenticate_token(
            token=token,
            required_capability=req_cap,
            max_stratum=max_stratum,
        )

        if getattr(args, "json", False):
            print(json.dumps({"valid": valid, "claims": claims, "error": err}, indent=2))
        else:
            if valid:
                print(f"✅ PASETO token verification PASSED")
                print(f"   • Subject      : {claims.get('sub')}")
                print(f"   • Stratum      : {claims.get('stratum')}")
                print(f"   • Capabilities : {', '.join(claims.get('capabilities', []))}")
                print(f"   • Expires At   : {claims.get('exp')}")
            else:
                print(f"❌ PASETO token verification FAILED: {err}", file=sys.stderr)
        return 0 if valid else 1
    except Exception as e:
        print(f"Error verifying token: {e}", file=sys.stderr)
        return 1
