# Linx Toolchain Build

This repository contains the top-level build flow for the Linx LLVM + musl toolchain.

This is the **main** build track. See [VERSIONS.md](VERSIONS.md) for both
matched component sets, source commit records, and switching instructions.

## Components

`make init-src` creates `src/` and checks out the required component repositories:

| Directory | Repository | Branch |
| --- | --- | --- |
| `src/llvm-project` | `https://github.com/LinxISA/llvm-project-linx.git` | `dev-llvm15-0.60` |
| `src/musl` | `https://github.com/LinxISA/linx-musl.git` | `linx` |
| `src/jemalloc` | `https://github.com/LinxISA/jemalloc.git` | `linx` |
| `src/linux-linxisa` | `https://github.com/LinxISA/linux.git` | `main` |
| `src/Linx-TileOP-API` | `https://github.com/LinxISA/Linx-TileOP-API.git` | `linx-0.60` |

## Quick Start

Install the host build tools first:

```sh
sudo apt-get install -y git make cmake ninja-build gcc g++ python3 autoconf m4
```

Initialize component sources:

```sh
make init-src
```

Build the `linx64v5-linux-musl` toolchain:

```sh
make WITH_TARGET=linx64v5-linux-musl
```

Package the build output:

```sh
make package
```

The default install tree is `output/linx_blockisa_llvm_musl`, and the package is written to:

```text
output/linx_blockisa_llvm_musl.tar.gz
```

Only `WITH_TARGET=linx64v5-linux-musl` is supported by the top-level Makefile.

## Releases

Run **Cut Release** in Actions on the target build branch (e.g. `main`) with a
new `v*` `build_tag`:

- `llvm_tag`, `tileop_tag` (optional): leave empty to use the default branch head
  declared in `scripts/init-src.sh`, or specify an existing tag in that component repo.
- `musl`, `jemalloc`, `linux`: always resolve to their default branch head.

The workflow previews all resolved commits in the job summary and pushes an immutable
annotated tag on `HEAD` (existing tags are rejected). The pushed `v*` tag triggers:

- `build-toolchain-linux.yml` — `x86_64` and `aarch64` Linux packages
- `build-toolchain-mac.yml` — macOS arm64 package (experimental)

Each workflow verifies the tag manifest, builds the pinned commits, and attaches its
package to the GitHub Release along with the build inputs and TileOP ABI contract:

```text
linx_blockisa_llvm_musl-x86_64-linux.tar.gz
linx_blockisa_llvm_musl-aarch64-linux.tar.gz
linx_blockisa_llvm_musl-arm64-macos.tar.gz   (experimental)
```
