# Vice Custom Code Signing Policy

This document describes how official **Vice Custom** releases are built, verified, and code-signed.

## Overview

- **Project:** Vice Custom (`https://github.com/NexusRisen/Vice-Custom`)
- **License:** GNU General Public License v3.0 (GPL-3.0) with upstream attribution in `NOTICE`
- **Purpose:** Free, open-source, offline single-player GTA VI story-mode save editor (no online/multiplayer modification, no telemetry, no adware, no bundled copyrighted keys).
- **Windows Authenticode Signing Status:** Enrollment in progress with **SignPath Foundation** (free open-source code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/)).
- **Release Integrity Signing (Active):** Every release (`Windows`, `macOS`, and `Linux`) also ships with `SHA256SUMS.txt` signed with Vice Custom's Ed25519 release key (`SHA256:a3dc7c70738b2ef3eded2168282bd86ce186631cbc11b910b73700deba50e2b6`), verified automatically by the built-in updater.

---

## What Is Signed

When SignPath Foundation Windows Authenticode signing is active, only first-party executables built from this public repository are signed:

- **Signed by Vice Custom's SignPath pipeline:**
  - `ViceCustom-<version>-Setup.exe` (Windows Setup installer)
  - `ViceCustom.exe` (Windows desktop launcher inside `ViceCustom-<version>-windows-x64.zip`)
- **Not re-signed (retain original upstream signatures):**
  - Official Microsoft `Microsoft.Web.WebView2.*` / `WebView2Loader.dll` binaries
  - Official `python.org` embeddable Python runtime binaries

---

## Build & Signing Pipeline

1. **Trusted Build System:** Official Windows release artifacts submitted for Authenticode signing are compiled directly on GitHub-hosted `windows-latest` runners via [.github/workflows/build-cross-platform.yml](../.github/workflows/build-cross-platform.yml).
2. **Automated Submission:** Unsigned release artifacts (`vicecustom-windows-unsigned`) are submitted directly from GitHub Actions to SignPath via `signpath/github-action-submit-signing-request`.
3. **Origin Verification:** SignPath verifies that the artifact originates from an untampered run of the configured GitHub Actions workflow in `NexusRisen/Vice-Custom`.
4. **Manual Approval:** Production release signing requests require explicit review and approval by an authorized project maintainer before SignPath applies the HSM-backed certificate.

---

## Team Roles & Security Controls

- **Maintainer / Committer / Approver:** `NexusRisen` (https://github.com/NexusRisen)
- Multi-factor authentication (MFA) is enforced on GitHub and SignPath accounts with repository write or signing approval privileges.
- No private signing keys are ever committed to this repository.

---

## Privacy Policy

Vice Custom does **not** collect analytics, telemetry, crash reports, advertising identifiers, or user tracking data. The application runs locally on `127.0.0.1` and only contacts external endpoints explicitly initiated by the user (GitHub Releases for update checks, GarlicSaves for PS5 save crypto when signed in by the user, or Microsoft Xbox endpoints when using Xbox Cloud mode). Full details are documented in [README.md](../README.md#privacy-and-garlicsaves-sign-in).

---

## Verifying a Release

- **Windows Authenticode (once SignPath enrollment is active):** Right-click `ViceCustom-<version>-Setup.exe` or `ViceCustom.exe` -> **Properties** -> **Digital Signatures** -> verify **SignPath Foundation** is listed as the signer.
- **Ed25519 Release Manifest (all OSes):** Verify `SHA256SUMS.txt` against `SHA256SUMS.txt.sig` using OpenSSL 3 and Vice Custom's public key documented in [README.md](../README.md#auto-updates-and-signature-verification).

Report any security or signing concerns via [SECURITY.md](../SECURITY.md).
