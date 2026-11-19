# Security Policy

This repository is private. Treat every configuration value as a secret.

## Reporting a vulnerability
Contact the repository owner directly. Do not open a public issue for security problems.

## Secrets
- Never commit `.env`, database dumps, tokens, passwords, or Cloudflare credentials.
- `.env` is git-ignored; the installer writes it with mode `600`.
- Rotate any credential that has ever appeared in a commit or chat log.

## Production notes
- Keep the app behind HTTPS (nginx + Let's Encrypt).
- Change all default staff PINs before going live.
- Restrict SSH and PostgreSQL ports with a firewall.
