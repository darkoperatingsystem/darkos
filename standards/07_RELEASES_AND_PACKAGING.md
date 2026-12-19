# Standard 07: Releases, Standalone Packaging & Checksums

## Overview
Every system must provide deterministic, standalone release bundles that can be distributed, verified, and run independently of the development toolchain.

---

## 1. Release Bundle Anatomy

A standalone binary release tarball (`<package>-v<version>-<os>-<arch>.tar.gz`) must contain:
```
<package>-v<version>-<os>-<arch>/
├── bin/
│   └── <executable>          # Stripped, optimized native binary executable
├── stdlib/ / ontologic-lib/  # Standard library modules and schemas
├── examples/                 # Real-world domain examples and fixtures
├── README.md                 # Project documentation
└── LICENSE                   # Distribution license (e.g. Apache 2.0 / MIT)
```

---

## 2. Packaging Automation Protocol (`scripts/package_release.sh`)

Every repository must provide a release script adhering to strict bash safety flags:

```bash
#!/usr/bin/env bash
set -euo pipefail

VERSION="1.0.0"
DIST_DIR="dist"
ARCH="$(uname -m)"
OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
PACKAGE_NAME="ontologic-v${VERSION}-${OS}-${ARCH}"
TARGET_DIR="${DIST_DIR}/${PACKAGE_NAME}"

# 1. Build optimized release binary
echo "🔨 Building release binary..."
stack build --ghc-options="-Wall -Werror -O2"

BIN_PATH="$(stack path --local-install-root)/bin/ontologic-exe"

# 2. Stage distribution files
echo "📦 Staging release bundle..."
rm -rf "${TARGET_DIR}" "${TARGET_DIR}.tar.gz"
mkdir -p "${TARGET_DIR}/bin" "${TARGET_DIR}/ontologic-lib" "${TARGET_DIR}/examples"

cp "$BIN_PATH" "${TARGET_DIR}/bin/ontologic"
chmod +x "${TARGET_DIR}/bin/ontologic"
cp ontologic-lib/*.logic "${TARGET_DIR}/ontologic-lib/"
cp examples/*.logic "${TARGET_DIR}/examples/"
cp README.md LICENSE "${TARGET_DIR}/"

# 3. Create compressed tarball
echo "🗜️  Archiving release tarball..."
tar -czf "${DIST_DIR}/${PACKAGE_NAME}.tar.gz" -C "${DIST_DIR}" "${PACKAGE_NAME}"

# 4. Generate SHA256 checksum
echo "🔑 Generating SHA256 checksum..."
(cd "${DIST_DIR}" && sha256sum "${PACKAGE_NAME}.tar.gz" > "${PACKAGE_NAME}.tar.gz.sha256")

echo "✅ Release package successfully created: ${DIST_DIR}/${PACKAGE_NAME}.tar.gz"
```
