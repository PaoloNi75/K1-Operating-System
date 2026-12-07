# Security policy

K1 puts AI agents at the centre of your computer, so we take security seriously.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Use GitHub's private reporting instead: go to the **Security** tab of this repository and click **Report a vulnerability**. Only the maintainers can see your report.

Please include:

- what the problem is and where (file, line, or feature);
- how to reproduce it, step by step;
- what an attacker could do with it.

We will answer as soon as we can, fix the problem, and credit you if you wish.

## Supported versions

Only the latest version on the `main` branch receives security fixes.

## Known limitations (version 0.1)

We prefer to tell you, rather than let you find out:

- **Unsigned browser extension (optional).** K1 Tabs is a local Firefox extension that is not yet signed by Mozilla. It is **not installed by default**. If you choose it (`--schede`), the installer turns off Firefox's signature check for extensions: from then on, only install extensions you trust.
- **Agents act with your permissions.** An AI agent can do anything your user account can do. Never give it password-less `sudo`, and keep secrets out of the folders it reads.
- **Cloud agents send data to their provider.** What you write to a cloud agent is processed by that company, under its own terms.
