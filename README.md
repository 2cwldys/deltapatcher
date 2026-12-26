<p align="center">
  <img src="docs/images/logo.png" alt="" width="128">
</p>

<h1 align="center">Delta Patcher</h1>

<p align="center">
  <b>Delta patching for any game and any file.</b><br>
  Publish a folder, host it anywhere, and players download only what changed.
</p>

<p align="center">
  <a href="https://github.com/2cwldys/deltapatcher/actions/workflows/build.yml"><img alt="Builds" src="https://github.com/2cwldys/deltapatcher/actions/workflows/build.yml/badge.svg"></a>
  <a href="https://github.com/2cwldys/deltapatcher/actions/workflows/codeql.yml"><img alt="CodeQL" src="https://github.com/2cwldys/deltapatcher/actions/workflows/codeql.yml/badge.svg"></a>
  <a href="https://github.com/2cwldys/deltapatcher/actions/workflows/secret-scan.yml"><img alt="Secret scan" src="https://github.com/2cwldys/deltapatcher/actions/workflows/secret-scan.yml/badge.svg"></a>
  <img alt="Windows, Linux, macOS" src="https://img.shields.io/badge/Windows%20%7C%20Linux%20%7C%20macOS-f2a33a">
</p>

<p align="center">
  <a href="https://github.com/2cwldys/deltapatcher/releases/latest"><img alt="Download" src="https://img.shields.io/badge/Download-19b3a0?style=for-the-badge"></a>&nbsp;
  <a href="https://github.com/2cwldys/deltapatcher/wiki"><img alt="Read the wiki" src="https://img.shields.io/badge/Read_the_wiki-f2a33a?style=for-the-badge"></a>&nbsp;
  <a href="https://github.com/2cwldys/deltapatcher/wiki/Quick-start"><img alt="Quick start" src="https://img.shields.io/badge/Quick_start-2b3748?style=for-the-badge"></a>
</p>

<p align="center">
  <a href="https://github.com/2cwldys/deltapatcher/raw/main/docs/images/app-projects.png"><img src="docs/images/app-projects.png" alt="The DeltaPatcher app: every project at a glance" width="880"></a>
</p>

To DeltaPatcher, every file (a map, a texture pack, an executable) is bytes with a SHA-256 hash: a changed file
is fetched again, an unchanged one never is, and two identical files are stored once.

## Features

<p align="center">
  <a href="https://github.com/2cwldys/deltapatcher/raw/main/docs/images/features.png"><img src="docs/images/features.png" alt="DeltaPatcher's features. Release: one button to your server, host it anywhere, signed releases, shadow patches, pick do not type, patch notes. Update: only what changed, inside archives, safe updates, checked for malware, updates while you play, several projects. Share: project presets, presets that follow you, torrents if you want them. Look after it: statistics for publishers, backups, force stop, app and command line, in your containers." width="880"></a>
</p>

## How it works

```mermaid
flowchart LR
  A["Your folder<br/>pk3, zip, maps, textures, exe"] -->|release| B[("The store<br/>manifest.json<br/>blobs/&lt;sha256&gt;")]
  B -->|only missing files,<br/>over SFTP| C["Your server<br/>or any web host"]
  C -->|update: only<br/>what changed| E["Players' folders"]
```

1. **Release** hashes every file and writes a *store*: `manifest.json` lists every file, and `blobs/` holds
   each distinct file once, named by its SHA-256. A big archive also gets a small index of the files inside
   it, so an update fetches only the ones that changed.
2. It sends the store to your server, missing files first and the manifest last, so players never see
   half a release.
3. **Update** compares a player's folder with the manifest, downloads what it lacks, checks it, and swaps
   it in with a journal and a rollback copy.

## Checked for malware, on both ends

<p align="center">
  <a href="https://github.com/2cwldys/deltapatcher/raw/main/docs/images/file-check.png"><img src="docs/images/file-check.png" alt="An hourglass: new and changed files of a release go in at the top. Angry red bugs, the disguised programs, damaged models and malware, stay caught there. Clean files come out at the bottom, and only they are published or put in the game folder." width="880"></a>
</p>

New and changed files are looked at **before you publish them**, and once more on **each player's computer** before they
reach the game folder, whether they came from your server or from other players. One bad file stops the whole release or
update, and you are told which file and why.

Add [ClamAV](https://www.clamav.net), a free malware scanner, and it looks at them too: **Install ClamAV** in the app's
Settings, or `deltapatcher clamav` in a terminal. What is looked for, and what it cannot promise:
[Security](SECURITY.md#the-file-check-and-clamav).

ClamAV can be wrong about a file. If you trust the publisher, turn it off for that project alone: **ClamAV looks at this
project** on its **Update** page. Your other projects are still scanned.

## Get it

From the [latest release](https://github.com/2cwldys/deltapatcher/releases):

| | The app | The command line |
| --- | --- | --- |
| **Windows** | Installer: `DeltaPatcher-<version>-setup.exe`<br>No install: `...-windows-x64.zip`<br>One file: `...-portable.exe` | `deltapatcher-<version>-cli-windows-x64.exe` |
| **Linux**<br><sub>Ubuntu 22.04+, Debian 12+</sub> | `DeltaPatcher-<version>.AppImage`<br>or `...-linux-x64.tar.gz` | `deltapatcher-<version>-cli-linux-x64.tar.gz` |
| **macOS**<br><sub>Apple silicon</sub> | `DeltaPatcher-<version>-arm64.dmg`<br><sub>The first time: right-click it, then Open.</sub> | `deltapatcher-<version>-cli-macos-arm64.tar.gz` |

Everything is self-contained. Double-click the command line for a menu of plain questions (`--close`
makes it close when it is done); on Linux and macOS, unpack it with `tar -xzf` first, and give the AppImage
`chmod +x` once. Both keep themselves up to date: the app shows **Update DeltaPatcher** when a new version
is out, and the command line says `deltapatcher self-update`. To get every new build of `main` between
releases, choose **Branch** under **Settings**, **Updates come from**; choose **Releases** there to go back.

## Quick start

In the app:

1. **Release**: choose a folder, pick **This computer, to test**, and click **Release**.
2. **Update**: choose another folder, enter `http://localhost:8000/`, and click **Update**. Change a file,
   release again, update again: only that file travels.

On the command line:

```
deltapatcher release ./game --version 1.0 --to local
deltapatcher update ./my-install --source http://localhost:8000/
```

## Guides

Step by step, on the [wiki](https://github.com/2cwldys/deltapatcher/wiki):

- **[Quick start](https://github.com/2cwldys/deltapatcher/wiki/Quick-start)**: try it on your own PC in five minutes.
- **[For players](https://github.com/2cwldys/deltapatcher/wiki/For-players)**: keeping a game folder up to date.
- **[Publishing a release](https://github.com/2cwldys/deltapatcher/wiki/Publishing-a-release)**: releasing, protecting player files, signing, giving players the updater.
- **[Setting up a VPS](https://github.com/2cwldys/deltapatcher/wiki/Setting-up-a-VPS)**: deploy user, SSH key, Caddy, nginx or Apache, with or without a domain name.
- **[Command line](https://github.com/2cwldys/deltapatcher/wiki/Command-line)**: every command and option, exit codes, the settings file and logs.
- **[Docker and Pterodactyl](https://github.com/2cwldys/deltapatcher/wiki/Docker-and-Pterodactyl)**: keeping the files inside your containers at a release's version.
- **[The store and manifest](https://github.com/2cwldys/deltapatcher/wiki/Store-and-manifest-format)**: the files, the path rules, signatures, the update algorithm.
- **[Troubleshooting](https://github.com/2cwldys/deltapatcher/wiki/Troubleshooting)**: every error message and what to do.
- **[Security](SECURITY.md)**: what DeltaPatcher protects, what it leaves to you, how to report a problem.

## Limitations

- Not every archive patches inside: a `.gz`, `.tar.gz` or solid `.7z` needs *Repack archives so they patch inside*,
  a solid `.rar` patches only up to its first changed file, and an archive under 8 MiB, or from a folder or a
  torrent, comes whole ([Big archives](docs/PUBLISHING.md#big-archives)).
- SFTP uploads report progress per batch of files, not per byte, and a blob whose upload was cut is sent
  again whole (downloads resume; uploads do not).
- Publishing the same files with the same project details keeps the manifest as it was; publish when
  something changed (files, or the project's details) to make a new "previous release".
- The built-in server is for testing and LANs; on the internet, use a real web server
  ([Setting up a VPS](https://github.com/2cwldys/deltapatcher/wiki/Setting-up-a-VPS)).
- On Linux the tray icon needs a desktop with a tray (AppIndicator or an X tray).

## For developers

<details>
<summary><b>Use it from an AI assistant (MCP)</b></summary>

`deltapatcher mcp` runs DeltaPatcher as an MCP server, so Claude Code, Claude Desktop, VS Code or any other
MCP client can check, update, publish and release projects, read the guides, and run a self-test of the
whole cycle. It never handles a passphrase or a password. Claude Code opened in this repository offers it by
itself (`.mcp.json`). How to connect another assistant, and every tool: [mcp/README.md](mcp/README.md).

</details>

<details>
<summary><b>Build from source</b></summary>

You need [Python](https://www.python.org) 3.11 or later (the engine itself runs on 3.8 or later),
[Node.js](https://nodejs.org) 20 or later with npm, and [Git LFS](https://git-lfs.com) (the images and
icons are stored with it). The build installs nothing system-wide: Python packages go into `.venv`, pinned
in `requirements-build.txt`, and Node packages into `app/node_modules`, pinned in `app/package-lock.json`.

```
# Windows
powershell -ExecutionPolicy Bypass -File build.ps1          # the engine, the app, the release files (-Test: run the tests first)

# Linux, macOS
./build.sh                                                  # (--test, --engine-only)
```

The results are in `dist/`: `deltapatcher-cli[.exe]` (the command line, one file), `dist/engine/` (the
same engine as a folder, which starts faster; the app carries this one) and `dist/app/` with the app for
your system. Last, the build gathers this system's release files into `dist/release/`
(`tools/release_files.py`), named for a GitHub release. Each system's build runs on that system; the
*Builds* workflow does all three, and each of its artifacts is one system's `dist/release/`. `dist/` is
not tracked by git.

**Working on the app**: build the engine once (`build.ps1 -EngineOnly`), then `cd app`, `npm ci`,
`npm run dev`. Without a built engine the app runs the engine from source (`python -m deltapatcher`).

</details>

<details>
<summary><b>Release a new version of DeltaPatcher</b></summary>

1. **Set the version.** `python tools/version.py 0.0.0` writes it everywhere it is kept
   (`deltapatcher/__init__.py`, `app/package.json` and its lock file; `pyproject.toml` reads it from the
   code). `patch`, `minor` or `major` instead of a number gives the next one; `python tools/version.py`
   alone shows the version and checks that every copy agrees.
2. **Write what is new** in `packaging/releases/0.0.0.md`: the release's text on GitHub. **Commit and push** to `main`.
3. **Wait for the *Builds* run** (the repository's **Actions** tab) to pass on Windows, Linux and macOS.
4. **Tag it**: `git tag v0.0.0`, then `git push origin v0.0.0` (the tag must name the same version, or the build stops).
5. **The release makes itself**: *Builds* runs once more for the tag, and when all three systems have passed it publishes
   the release with your text and every file:

   | System | Files |
   | --- | --- |
   | Windows | `DeltaPatcher-0.0.0-setup.exe`, `DeltaPatcher-0.0.0-windows-x64.zip`, `DeltaPatcher-0.0.0-portable.exe`, `deltapatcher-0.0.0-cli-windows-x64.exe` |
   | macOS | `DeltaPatcher-0.0.0-arm64.dmg`, `DeltaPatcher-0.0.0-arm64-mac.zip`, `deltapatcher-0.0.0-cli-macos-arm64.tar.gz` |
   | Linux | `DeltaPatcher-0.0.0.AppImage`, `DeltaPatcher-0.0.0-linux-x64.tar.gz`, `deltapatcher-0.0.0-cli-linux-x64.tar.gz` |

   Every file carries the version in its name.
6. **Everyone on an older version is offered it**: the app shows **Update DeltaPatcher**, and the command
   line says `deltapatcher self-update`. They find the files by these names, so keep them as they are. Those who
   follow a branch are not: they have its newer build already, or get the next one.
7. **Add its compatibility fixture**, so every later version is tested against what this one writes:
   `git archive v0.0.0 deltapatcher | tar -x -C ../dp-0.0.0`, then
   `python tests/fixtures/compat/make_fixture.py ../dp-0.0.0 0.0.0`, and commit the new folder.

</details>

<details>
<summary><b>Builds of a branch</b></summary>

People can follow a branch instead of the releases (**Settings**, **Updates come from**). What they get is a
pre-release on the Releases page, one for each followed branch, tagged `branch-<name>`. It is never the latest
release, so nobody on the releases is offered it.

- **`main`**: every push that builds and passes its tests on all three systems replaces the pre-release
  `branch-main`. Nothing to do.
- **Another branch**: **Actions** > **Builds** > **Run workflow**, choose the branch, and leave **Let
  DeltaPatchers follow this branch** ticked. Run it again for each new build.
- **To stop**: delete the pre-release and its tag. Whoever follows the branch is offered nothing more until they
  choose something else.

The files carry the version, the branch and the commit: `DeltaPatcher-0.0.0-main-1a2b3c4-setup.exe`. Never attach
them to a release: a release gets files of its own, as above.

</details>

<details>
<summary><b>The repository, dependencies and tests</b></summary>

```
deltapatcher/     the engine (Python): publish, serve, update, deploy, signing, SSH, the command line
app/              the app (Electron, React, Tailwind): the window, which runs the engine
cli/              deltapatcher.bat / deltapatcher.sh: the command line straight from the repository
packaging/        the PyInstaller spec: the engine as one self-contained file, and as a folder for the app
tests/            the engine's tests
tools/            the icon, the screenshots, the social preview, the features picture, the secret scan, the release files, a branch's build, CI annotations, the version, the wiki, a README preview
docs/             the guides
```

| Part | At run time | To build |
| --- | --- | --- |
| Engine | Python's standard library; `cryptography` and `bcrypt` only to make keys and sign (checking signatures needs nothing), `paramiko` only to put your key on a server with its password | PyInstaller, Pillow (the icon) |
| App | Electron | electron-vite, React, Tailwind CSS, lucide-react, zustand, TypeScript, electron-builder |
| Deploys | the system's OpenSSH client (`ssh`, `sftp`, `ssh-keygen`, `ssh-add`), built into Windows 10+, Linux and macOS | |

**Tests**: `python -m unittest discover -s tests`. They publish, serve, update and roll back real folders
over HTTP, and refuse damaged blobs, missing blobs and malicious manifests. They sign and check releases,
release the same version again with changed files, deploy through a stand-in SFTP server, put a key on a
stand-in SSH server, update DeltaPatcher from a stand-in for GitHub, walk the menu, and drive the engine's
JSON mode the way the app does.

**The guides** live in `docs/` (and `docker/README.md`, `SECURITY.md`); the wiki is made from them with
`python tools/wiki.py <a clone of the wiki>`, then a commit and push there. Edit the files here, not the
wiki.

**The features picture** (`docs/images/features.png`) is drawn from the list in `tools/features/make.mjs`:
add a feature there, then run `node tools/features/make.mjs` (`npm ci` once in `app` and in
`tools/readme_preview`).

**Preview a guide** the way GitHub shows it: `npm ci` once in `tools/readme_preview`, then
`node tools/readme_preview/render.mjs [FILE.md] [--light]` writes `dist/preview/preview.html` and a
full-page `preview.png`, taken with the Edge, Chrome or Chromium already on your computer.

</details>

## Contributing

Pull requests are welcome. Every push and pull request is built and tested on Windows, Linux and macOS,
and checked by CodeQL and a secret scan. Run `python tools/secret_scan.py` before you commit: it refuses
keys, settings files and anything like them.
