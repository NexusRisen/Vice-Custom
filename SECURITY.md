# Security

## Reporting a problem

Please don't open a public issue for a security problem. Vice Custom provides support exclusively via Discord (no email support):

- Join **[discord.gg/vicecustom](https://discord.gg/vicecustom)** and open a private support ticket or message NexusRisen directly.
- You can also submit a private report via [GitHub Security Advisories](https://github.com/NexusRisen/Vice-Custom/security/advisories).

Say what you found, which version, and how to reproduce it. You'll get an answer, and a fix goes into the next release with credit if you want it.

## What counts

Vice Custom runs on your own computer, and your PS5 talks to it over your home network. A security problem is, for example:

- a way for another device on the network to reach the app's pages, its files or the saves it holds;
- an update that installs without a valid signature (releases are signed with Vice Custom's Ed25519 release key, and the app verifies `SHA256SUMS.txt.sig`);
- the app sending a save, an account ID or a sign-in anywhere it shouldn't;
- a crafted save or zip that makes the app write outside its own folders.

## Versions

Only the latest release gets security fixes. Vice Custom 1.0.0 and later check and install signed updates automatically.

## Downloads & Code Signing

Download Vice Custom only from the [official releases on GitHub](https://github.com/NexusRisen/Vice-Custom/releases) or [vicecustom.net](https://vicecustom.net). Fake "GTA 6" tools spread malware; verify `SHA256SUMS.txt` and `SHA256SUMS.txt.sig` before running any third-party copy. See [docs/code-signing-policy.md](docs/code-signing-policy.md) for our Windows Authenticode code signing policy and SignPath Foundation enrollment details.
