#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${ROOT_DIR}/src"
SOURCE_MODE="${SOURCE_MODE:-branch}"

[[ $# == 0 ]] || { echo "Unexpected arguments" >&2; exit 2; }
mkdir -p "${SRC_DIR}"

sync_repo() {
  local name="$1"
  local url="$2"
  local branch="$3"
  local dir="${SRC_DIR}/${name}"
  local sha listing actual

  case "${SOURCE_MODE}" in
    resolve)
      listing="$(git ls-remote --exit-code --refs "${url}" "refs/heads/${branch}")"
      sha="${listing%%$'\t'*}"
      [[ "${sha}" =~ ^[0-9a-f]{40}$ ]] || exit 1
      printf '%s %s\n' "${name}" "${sha}"
      return ;;
    pinned)
      sha="$(awk -v name="${name}" '$1 == name {print $2}' "${SOURCE_LOCK:?missing source lock}")"
      [[ "${sha}" =~ ^[0-9a-f]{40}$ && ! -e "${dir}" ]] || exit 1
      git init -q "${dir}"
      git -C "${dir}" fetch --no-tags --depth=1 "${url}" "${sha}"
      git -C "${dir}" checkout -q --detach FETCH_HEAD
      actual="$(git -C "${dir}" rev-parse HEAD)"
      [[ "${actual}" == "${sha}" ]] || exit 1
      echo "${name} ${actual}"
      return ;;
    branch) ;;
    *) echo "Unknown SOURCE_MODE: ${SOURCE_MODE}" >&2; exit 1 ;;
  esac

  if [[ -d "${dir}/.git" ]]; then
    echo "Updating ${name} (${branch})"
    git -C "${dir}" remote set-url origin "${url}"
    git -C "${dir}" fetch --prune origin "+refs/heads/${branch}:refs/remotes/origin/${branch}"
    git -C "${dir}" checkout -B "${branch}" "origin/${branch}"
  else
    if [[ -e "${dir}" ]]; then
      echo "Refusing to replace non-git path: ${dir}" >&2
      exit 1
    fi
    echo "Cloning ${name} (${branch})"
    git clone --branch "${branch}" --single-branch "${url}" "${dir}"
  fi
}

# Parsed by scripts/release-inputs.py; keep one sync_repo call per component.
sync_repo "llvm-project" "https://github.com/LinxISA/llvm-project-linx.git" "dev-llvm15-0.60"
sync_repo "musl" "https://github.com/LinxISA/linx-musl.git" "linx"
sync_repo "jemalloc" "https://github.com/LinxISA/jemalloc.git" "linx"
sync_repo "linux-linxisa" "https://github.com/LinxISA/linux.git" "main"
sync_repo "Linx-TileOP-API" "https://github.com/LinxISA/Linx-TileOP-API.git" "linx-0.60"

if [[ "${SOURCE_MODE}" != resolve ]]; then
  echo "Component repositories are ready under ${SRC_DIR}." >&2
fi
