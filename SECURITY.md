# Security Policy

## Supported versions
The latest released minor version receives security fixes.

## Reporting a vulnerability
Please use GitHub's private vulnerability reporting ("Security" tab -> "Report a vulnerability") on this repository. Do not open a public issue for a vulnerability. Include the affected version, a description, reproduction steps and the impact. You should receive an acknowledgement within a few days; this is a volunteer-maintained project and no response-time guarantee is made.

## Scope and design notes
Helmet runs local scripts as hooks and an installer that edits files under `.claude/`. See [docs/security.md](docs/security.md) for the threat model, what the guard does and does not enforce, and how the installer protects existing files. Reports about bypasses of the guard, unsafe installer behavior (overwrites, path escapes), or accidental data transmission are in scope.
