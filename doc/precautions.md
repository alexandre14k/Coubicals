# Precautions

Coubicals is under active development. Keep backups of important work and test unfamiliar features with non-essential files first.

## Local files and commands

- Coubicals accesses the real files and folders available to your operating-system account. It is not a virtual machine or a security sandbox.
- Copy, move, rename and delete operations affect those files. Review the destination, especially when overwriting.
- The Coubicals Trash is the project-local `trash/` directory, not necessarily the operating system's Trash. Review and restore needed files before removing a project folder.
- Verify archive contents and extraction destinations before extracting unfamiliar archives.
- Terminal and IDE commands run using your account's permissions. Run only commands you understand and trust.

## Internet, privacy and captures

- The browser keeps its web cache and cookies in memory, but this does not provide anonymity or prevent websites, networks or external services from receiving information. Downloads and bookmarks can persist.
- Review websites before entering sensitive information. Keep the operating system and dependencies up to date.
- Weather requests use the configured location through Open-Meteo. Avoid sharing profiles containing locations or personal favourites.
- Local media and online streams may contain third-party material. Respect the applicable terms.
- Check screenshots and recordings before sharing them; they may contain private content or audio.

## Setup and maintenance

Launch `run/run.sh` on Linux or `run/run.bat` on Windows. The launcher installs dependencies into `out/env/` using the setup command.

| Command | Purpose |
| --- | --- |
| `s` | Install dependencies. |
| `b` | Start Coubicals. |
| `c` | Clean generated environment and resources (reinstall before starting again). |
| `k` | Clear the console. |
| `m` | Display the command menu. |
| `x` | Quit the launcher. |

Cleaning removes `out/env/` and `out/res/`, not the profile or project Trash. It preserves any existing `out/exp/` export.

## Development and publication

In the developer checkout, command `e` creates a fresh public source export in `out/exp/`. This command is absent from exported copies.

Configure the copyright holder and contact information in the developer's `me.py`; the version comes from `version.py`. The exporter packages the generated metadata, not these developer-only files. It places README and the project's BSD licence at the export root, copies `doc/` and `img/`, and retains third-party notices and licence texts under `lic/`. Installed Python packages, runtime data and the user's profile are not included.

Review the original code, attribution, third-party notices, dependency licences and exported files before distributing them. See [third-party notices](../lic/THIRD-PARTY-NOTICES.md) and the project LICENSE. The setup inventory `out/res/THIRD-PARTY-INSTALLED.md` is a useful starting point, not a complete licence audit.
