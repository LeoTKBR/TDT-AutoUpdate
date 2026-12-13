# TDT ArcaneMP Server Updater

**English** | [Português (Brasil)](README.pt-BR.md)

An independent installer and updater for [ArcaneMP](https://arcane.mp/) dedicated servers, developed for the Travessa do Tranco community. It installs or updates the official server runtime through the MafiaHub API before launching the server on Windows and Linux.

> **This is not a client updater.** The official launcher already updates the game client for players. This project is not affiliated with MafiaHub or ArcaneMP.

## Features

- Automatic runtime installation in a new directory and updates for existing servers.
- Automatic Python setup; no `pip`, external Node.js installation, or additional Python libraries required.
- Checks the latest MafiaHub release before each startup.
- Selective downloads of `server/` (Windows) or `server-linux/` (Linux) using HTTP Range requests when available, with an optional full ZIP fallback that never installs the client.
- Supports ZIP archives with platform directories at the root or inside a versioned directory.
- Temporary extraction, ZIP CRC validation, and a runtime file allowlist.
- Runtime backups, rollback on installation failure, and interrupted transaction recovery.
- Prevents concurrent launches through this updater in the same directory.
- Preserves existing configurations, custom resources, and data.

## Requirements

| Windows | Linux |
| --- | --- |
| Windows 10/11 or a modern Windows Server, x64 (AMD64) | Linux x86-64 compatible with the official runtime; Ubuntu 24.04+ or Debian 13+ recommended |
| Windows PowerShell 5.1 or later | Bash and a supported package manager |
| Write access to the server directory | Write access and `sudo`/root access to install missing dependencies |
| HTTPS internet access to MafiaHub and python.org | HTTPS internet access to MafiaHub and system package repositories |

Allow enough disk space for the runtime, temporary files, backups, and the full release archive if needed. At least 2 GB of free space is recommended for the updater, in addition to the space required for your resources and database.

On Windows, the updater downloads portable Python 3.14.11 x64 from python.org and verifies its SHA-256 checksum. It does not install Python globally or modify the PATH. On Linux, it uses system Python 3.9+ and installs Python and certificates when necessary. On Ubuntu 24.04+/Debian 13+, it also prepares the official runtime libraries through APT. Other package managers (DNF, YUM, Pacman, and Zypper) are supported for Python and certificates, but may require additional server libraries. The `sudo` command may prompt for the administrator password.

## Installation

1. Download this repository as a ZIP (GitHub: **Code → Download ZIP**) or download a release published by the maintainer.
2. Extract the archive. Copy `start.bat`, `start.sh`, and the `updater/` directory to your server root, where `ArcaneMPServer.exe` or `ArcaneMPServer` is located. For a fresh installation, use an empty directory. Do not overwrite your existing project's README.
3. Stop any running server instance. Back up your data and database before updating a production server.
4. Run the launcher for your operating system. The script prepares the dependencies, queries the API, installs the runtime if needed, and launches the server.

There is no need to manually download the official ArcaneMP ZIP, install Python, or extract runtime binaries separately. A fresh installation creates `resources/`, `data/`, `logs/`, and a minimal `server.json` (port 27015) if they do not already exist.

**The updater does not install Foundations, MySQL/MariaDB, mods, or custom configurations.** For a complete Foundations-based server, follow its installation documentation and start the database before launching the server.

## Usage

### Windows

Double-click `start.bat` or run the following command in Command Prompt:

```bat
start.bat
```

### Linux

Run the script with Bash (no need to change its executable permissions first):

```bash
bash start.sh
```

Alternatively, use `chmod +x start.sh` followed by `./start.sh`. Run the script as your server user, not as root. It may use sudo to install missing dependencies.

### Available commands

| Operation | Windows | Linux |
| --- | --- | --- |
| Update and launch | `start.bat` | `bash start.sh` |
| Check version without installing the runtime | `start.bat --check` | `bash start.sh --check` |
| Update without launching | `start.bat --update-only` | `bash start.sh --update-only` |
| Restore the latest backup without launching | `start.bat --rollback` | `bash start.sh --rollback` |
| Pass arguments to ArcaneMP | `start.bat --port 28015` | `bash start.sh --port 28015` |

These commands also prepare the launcher's dependencies when necessary. Use `stop` in the server console before updating or restoring. The updater's lock does not detect server instances launched directly outside the launcher.

## Updated files

| Windows (`server/`) | Linux (`server-linux/`) |
| --- | --- |
| `ArcaneMPServer.exe` | `ArcaneMPServer` |
| `crashpad_handler.exe` | `crashpad_handler` |
| `libnode.dll` | `libnode.so` or `libnode.so.<version>` |

The allowlist supports version changes to the Linux shared library without requiring a specific version number. Old libraries are not automatically deleted. If an official package introduces unknown runtime files, the update is stopped so the updater can be reviewed.

The updater does not overwrite `server.json`, `resources/`, `data/`, `logs/`, `node_modules/`, `.git/`, scripts, gamemodes, or the database. The `client/` directory is never installed; if the full ZIP fallback is used, client files may be transferred as part of the archive, but they are not extracted.

## Configuration

The `updater/config.json` file ships with these default values:

```json
{
  "autoUpdate": true,
  "initialVersion": null,
  "approvedVersion": null,
  "startOfflineOnApiError": false,
  "allowFullZipFallback": true,
  "maxBackups": 5,
  "timeoutSeconds": 30,
  "downloadRetries": 3
}
```

| Option | Description |
| --- | --- |
| `autoUpdate` | Automatically installs the latest version before startup. Set to `false` to launch the existing runtime. |
| `initialVersion` | Known local version before the first run (e.g., `"1.18.2"`). Leave `null` if unknown; the first run will install the available release. |
| `approvedVersion` | Allows installation only of the specified version; `null` accepts the latest release. Does not download historical releases. |
| `startOfflineOnApiError` | Allows the existing runtime to launch if the API version check fails; does not ignore installation errors. |
| `allowFullZipFallback` | Allows downloading the full ZIP archive when HTTP Range requests are unavailable. |
| `maxBackups` | Number of runtime backups to retain. |
| `timeoutSeconds` | Network timeout per operation. |
| `downloadRetries` | Number of attempts for download operations that support retries. |

The version installed by the updater is recorded in `updater/version.json`. Do not edit this file manually. `approvedVersion` does not perform downgrades; if the approved version is already installed, newer unapproved releases are skipped.

## Backups and rollback

Before replacing runtime binaries, the updater creates a backup under `backups/arcane-runtime/pre-*/`. If an error occurs while replacing files, it attempts to restore the previous version. Interrupted transactions are recovered on the next run. Unresolved errors prevent server startup.

To manually restore the previous version, stop the server, run `--rollback`, and set `autoUpdate` to `false` before launching again to avoid reinstalling the latest release. A fresh installation in an empty directory also creates a backup manifest; restoring it removes the newly installed runtime binaries.

**Important:** runtime rollback is not a database backup and does not guarantee compatibility with scripts or Foundations migrations. The updater does not test whether the new server version actually starts or whether players can connect. Make complete backups and test releases in a staging environment before deploying to production.

## How the API works

```text
GET https://api.mafiahub.dev/mods/hogwarts-mp/releases/latest
GET https://api.mafiahub.dev/mods/hogwarts-mp/releases/latest/download
```

The historical ArcaneMP slug is `hogwarts-mp`. The download endpoint redirects to a temporary URL. The updater checks the version before and after extraction, validates the ZIP structure, and verifies the CRCs of extracted files. If a versioned root directory exists, it also validates its version suffix. For ZIP archives without a versioned directory, release identity depends on the API and HTTP response.

CRC validation is not a cryptographic signature for the ArcaneMP package; the download source is the official HTTPS API and its redirects. The Python bootstrap uses a pinned SHA-256 checksum from the official Python release page.

## Troubleshooting

- **API/CDN unavailable:** try again. To allow offline startup with an existing runtime, adjust `startOfflineOnApiError`.
- **Access denied:** check directory permissions and make sure the server is stopped. Do not run the server as administrator/root by default.
- **Incompatible GLIBC:** use a modern distribution recommended by the ArcaneMP documentation.
- **Unknown version or archive structure:** do not force the installation. Review the logs and open an issue including the error and operating system.
- **Portable Python error:** check connectivity, permissions, and logs. If the local cache is corrupted, remove only `updater/python-3.14.11-amd64/` and run the launcher again.
- **Server starts but resources fail:** check compatibility with Foundations and your custom resources; the updater does not update them.

## Publishing and contributing

Publish only the updater files, the README files, and the tests. Never commit `server.json`, tokens, `.env` files, player data, backups, game executables, or Python caches to a public repository. This project does not redistribute ArcaneMP or Python binaries. The maintainer should select a license before distributing the code as open source.

Run local tests without downloading ArcaneMP:

```bash
python3 -m unittest discover -s tests -v
```

## References

- [Official documentation — hosting a server](https://docs.arcane.mp/guides/hosting-a-server/run-a-server/)
- [ArcaneMP Server API](https://docs.arcane.mp/reference/server/)
- [MafiaHub Framework](https://github.com/MafiaHub/Framework)
- [LatchAdmin — public endpoint reference](https://github.com/heylatch/latchadmin/blob/main/internal/release/release.go)
- [Python 3.14.11 — official distribution and checksum](https://www.python.org/downloads/release/python-31411/)

An independent project by the Travessa do Tranco community.
