"""Verify TileOP ABI compatibility with the built clang."""
import argparse
import os
import re
import subprocess
from pathlib import Path

PROBE = '#include "common/pto_tileop_abi.hpp"\nint main() { return 0; }\n'


def extract(pattern, text):
    match = re.search(pattern, text, re.M)
    return match.group(1) if match else None


def main():
    parser = argparse.ArgumentParser(description='Verify TileOP ABI compatibility.')
    parser.add_argument('clang', type=Path)
    parser.add_argument('--target', default='linx64v5-linux-musl')
    args = parser.parse_args()

    if not (args.clang.is_file() and os.access(args.clang, os.X_OK)):
        raise SystemExit(f'Invalid clang executable: {args.clang}')

    resdir = subprocess.check_output([str(args.clang), '-print-resource-dir'], text=True).strip()
    tileop_inc = Path(resdir) / 'include' / 'tileop-api'
    abi_hdr = tileop_inc / 'common' / 'pto_tileop_abi.hpp'
    if not abi_hdr.is_file():
        raise SystemExit(f'Missing TileOP ABI header: {abi_hdr}')

    macros = subprocess.check_output(
        [str(args.clang), f'--target={args.target}', '-dM', '-E', '-x', 'c', os.devnull],
        text=True,
    )
    abi_min = extract(r'^#define __linx_tileop_abi_min__\s+(\S+)', macros)
    abi_max = extract(r'^#define __linx_tileop_abi_max__\s+(\S+)', macros)
    abi_req = extract(r'^#define TILEOP_REQUIRED_ABI_VERSION\s+(\S+)', abi_hdr.read_text(encoding='utf-8'))
    if not (abi_min and abi_max and abi_req):
        raise SystemExit(
            f'FAIL: missing TileOP ABI macros (min={abi_min!r} max={abi_max!r} required={abi_req!r})'
        )

    result = subprocess.run(
        [str(args.clang), f'--target={args.target}', '-fsyntax-only', '-x', 'c++', '-I', str(tileop_inc), '-'],
        input=PROBE,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(result.returncode)

    contract = f'compiler [{abi_min},{abi_max}], TileOP requires {abi_req}'
    output_path = os.environ.get('GITHUB_OUTPUT')
    if output_path:
        with open(output_path, 'a', encoding='utf-8') as fh:
            fh.write(f'abi_contract={contract}\n')
    print(f'TileOP ABI check PASS: {contract}')


if __name__ == '__main__':
    main()
