"""
Unit & Integration Tests for DarkOS PASETO v4 Tokens & Microservice Security Gateway.
Validates v4.public, v4.local, bearer token extraction, capability authorization, and CLI commands.
"""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

import pytest
from darkos.crypto.gateway import SecurityGateway
from darkos.crypto.identity import ComponentPKIEngine
from darkos.crypto.models import KeyType
from darkos.crypto.paseto import PasetoError, PasetoTokenEngine


def test_paseto_v4_public_mint_and_verify():
    """Verify PASETO v4.public asymmetric token signing, verification, and tamper rejection."""
    signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    now = datetime.now(timezone.utc)
    claims = {
        "sub": "agent-swarm-worker-01",
        "iss": "darkos-genesis-root",
        "aud": "darkos.mesh",
        "stratum": 2,
        "capabilities": ["ONTOLOGY_CHECK", "TASK_DISPATCH"],
        "exp": (now + timedelta(hours=1)).isoformat(),
    }

    token = PasetoTokenEngine.mint_public(claims, signing_kp.private_bytes)
    assert token.startswith("v4.public.")
    assert re.match(r"^v4\.public\.[A-Za-z0-9_-]+$", token) is not None

    # Positive verification
    valid, rec_claims, err = PasetoTokenEngine.verify_public(token, signing_kp.public_bytes)
    assert valid is True
    assert err is None
    assert rec_claims["sub"] == "agent-swarm-worker-01"
    assert rec_claims["capabilities"] == ["ONTOLOGY_CHECK", "TASK_DISPATCH"]
    assert rec_claims["stratum"] == 2

    # Wrong public key rejection
    wrong_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    valid_wrong, _, err_wrong = PasetoTokenEngine.verify_public(token, wrong_kp.public_bytes)
    assert valid_wrong is False
    assert "signature verification failed" in err_wrong.lower()

    # Tampered token string rejection
    parts = token.split(".")
    tampered_payload = parts[2][:-4] + "AAAA"
    tampered_token = f"v4.public.{tampered_payload}"
    valid_tamp, _, err_tamp = PasetoTokenEngine.verify_public(tampered_token, signing_kp.public_bytes)
    assert valid_tamp is False


def test_paseto_v4_public_expiration():
    """Verify that expired PASETO tokens fail verification."""
    signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    claims = {
        "sub": "agent-expired",
        "exp": past,
    }

    token = PasetoTokenEngine.mint_public(claims, signing_kp.private_bytes)
    valid, _, err = PasetoTokenEngine.verify_public(token, signing_kp.public_bytes)
    assert valid is False
    assert "expired" in err.lower()


def test_paseto_v4_local_mint_and_verify():
    """Verify PASETO v4.local symmetric authenticated encryption roundtrip and tamper detection."""
    symm_key = os.urandom(32)
    claims = {
        "sub": "agent-internal-sidecar",
        "secret_directive": "EXECUTE_ISOLATED_PROBE",
        "exp": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
    }

    token = PasetoTokenEngine.mint_local(claims, symm_key)
    assert token.startswith("v4.local.")
    assert re.match(r"^v4\.local\.[A-Za-z0-9_-]+$", token) is not None

    # Positive decryption
    valid, rec_claims, err = PasetoTokenEngine.verify_local(token, symm_key)
    assert valid is True
    assert err is None
    assert rec_claims["sub"] == "agent-internal-sidecar"
    assert rec_claims["secret_directive"] == "EXECUTE_ISOLATED_PROBE"

    # Wrong key rejection
    wrong_key = os.urandom(32)
    valid_wrong, _, err_wrong = PasetoTokenEngine.verify_local(token, wrong_key)
    assert valid_wrong is False
    assert "tampered" in err_wrong.lower() or "mismatch" in err_wrong.lower()


def test_security_gateway_token_authentication():
    """Verify SecurityGateway capability enforcement and stratum policy checks."""
    signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    gateway = SecurityGateway(signing_pub_bytes=signing_kp.public_bytes)

    claims = {
        "sub": "worker-42",
        "stratum": 2,
        "capabilities": ["ONTOLOGY_CHECK", "TASK_RUN"],
        "exp": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }
    token = PasetoTokenEngine.mint_public(claims, signing_kp.private_bytes)

    # 1. Valid without constraints
    valid, _, err = gateway.authenticate_token(token)
    assert valid is True and err is None

    # 2. Valid with granted capability
    valid_cap, _, err_cap = gateway.authenticate_token(token, required_capability="ONTOLOGY_CHECK")
    assert valid_cap is True and err_cap is None

    # 3. Rejected for ungranted capability
    valid_miss, _, err_miss = gateway.authenticate_token(token, required_capability="ROOT_MUTATE")
    assert valid_miss is False
    assert "missing required capability" in err_miss.lower()

    # 4. Stratum checks
    valid_stratum_pass, _, _ = gateway.authenticate_token(token, max_stratum=2)
    assert valid_stratum_pass is True

    valid_stratum_fail, _, err_strat = gateway.authenticate_token(token, max_stratum=1)
    assert valid_stratum_fail is False
    assert "stratum 2 exceeds max allowed 1" in err_strat.lower()


def test_security_gateway_http_header_handling():
    """Verify SecurityGateway HTTP header parsing and standard status code mapping."""
    signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    gateway = SecurityGateway(signing_pub_bytes=signing_kp.public_bytes)

    claims = {
        "sub": "api-client",
        "capabilities": ["QUERY_TELEMETRY"],
        "exp": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }
    valid_token = PasetoTokenEngine.mint_public(claims, signing_kp.private_bytes)

    # 1. Missing header -> 401
    status, res = gateway.handle_http_headers({})
    assert status == 401
    assert "Missing Authorization header" in res["detail"]

    # 2. Invalid auth scheme -> 401
    status, res = gateway.handle_http_headers({"Authorization": "Basic dXNlcjpwYXNz"})
    assert status == 401
    assert "expected 'Bearer <token>'" in res["detail"]

    # 3. Valid Bearer token -> 200
    status, res = gateway.handle_http_headers({"Authorization": f"Bearer {valid_token}"})
    assert status == 200
    assert res["sub"] == "api-client"

    # 4. Forbidden capability -> 403
    status, res = gateway.handle_http_headers(
        {"Authorization": f"Bearer {valid_token}"},
        required_capability="ADMIN_WRITE",
    )
    assert status == 403
    assert "missing required capability" in res["detail"].lower()


def test_crypto_cli_token_mint_and_verify():
    """Verify darkos crypto token mint and verify subcommands."""
    with tempfile.TemporaryDirectory() as tmpdir:
        env = os.environ.copy()
        env["DARKOS_KEYSTORE_DIR"] = tmpdir

        # 1. Initialize root identity
        init_cmd = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "init",
            "--component-id",
            "darkos-root",
            "--root",
            "--json",
        ]
        res_init = subprocess.run(init_cmd, env=env, capture_output=True, text=True)
        assert res_init.returncode == 0

        # 2. Mint token
        mint_cmd = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "token",
            "mint",
            "--sub",
            "sidecar-node",
            "--cap",
            "ONTOLOGY_CHECK,MESH_TRACE",
            "--stratum",
            "2",
            "--json",
        ]
        res_mint = subprocess.run(mint_cmd, env=env, capture_output=True, text=True)
        assert res_mint.returncode == 0
        mint_data = json.loads(res_mint.stdout)
        token = mint_data["token"]
        assert token.startswith("v4.public.")

        # 3. Verify token with valid capability
        ver_cmd = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "token",
            "verify",
            token,
            "--cap",
            "ONTOLOGY_CHECK",
            "--json",
        ]
        res_ver = subprocess.run(ver_cmd, env=env, capture_output=True, text=True)
        assert res_ver.returncode == 0
        ver_data = json.loads(res_ver.stdout)
        assert ver_data["valid"] is True
        assert ver_data["claims"]["sub"] == "sidecar-node"

        # 4. Verify token fails when asserting missing capability
        ver_fail_cmd = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "token",
            "verify",
            token,
            "--cap",
            "SUPERUSER_WRITE",
            "--json",
        ]
        res_ver_fail = subprocess.run(ver_fail_cmd, env=env, capture_output=True, text=True)
        assert res_ver_fail.returncode == 1
        fail_data = json.loads(res_ver_fail.stdout)
        assert fail_data["valid"] is False
        assert "missing required capability" in fail_data["error"].lower()
