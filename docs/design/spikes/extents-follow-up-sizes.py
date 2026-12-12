#!/usr/bin/env python3
"""Builds the extents-follow-up spike's web core once per construction (kernel.md section 8.1 items 2, 4 and 5).

For each build below, crates/partsmith-wasm/src/main.rs keeps only the calls of the named facade
functions in the `results` array of `keep_extents_follow_up_spike` (and, unless the build keeps
every call, drops the two profile calls after it), scripts/build-wasm.sh builds the core, and the
size and SHA-256 of ui/public/core/partsmith_core.wasm are printed with the size less the base's.
main.rs is restored byte for byte after each build. The last build is the committed main.rs, so
the core left in ui/public/core is the branch's own.

Usage: python3 -I extents-follow-up-sizes.py <worktree> (at the branch's last commit, 917bb74)
It needs what scripts/build-wasm.sh needs (an activated Emscripten SDK and
OCCT_ROOT_WASM32_UNKNOWN_EMSCRIPTEN) and CARGO_TARGET_DIR.
"""

import hashlib
import re
import subprocess
import sys
from pathlib import Path

# The same build at the base commit 2a8c069 in the spike's worktree (kernel.md section 8.1 item 8).
BASE_BYTES = 15_720_503

BUILDS = [
    ("extrude_to only", {"extrude_to"}, 1),
    ("revolve_split only", {"revolve_split"}, 1),
    ("revolve_feature only", {"revolve_feature"}, 1),
    ("whole branch (every call)", None, 3),
]

OPENING = "    let results = [\n"
CLOSING = "    ];\n"
PROFILES = "    let origin = Point2 { x: 0.0, y: 0.0 };\n"


def variant(source, kept, expected):
    head, rest = source.split(OPENING, 1)
    body, tail = rest.split(CLOSING, 1)
    elements = [line + "\n" for line in body.splitlines() if line.strip()]
    if kept is not None:
        elements = [e for e in elements if re.match(r"\s*(\w+)\(", e).group(1) in kept]
        before, after = tail.split(PROFILES, 1)
        tail = before + after[after.index("}\n", after.rindex("));")) :]
    if len(elements) != expected:
        raise SystemExit(f"expected {expected} calls, kept {len(elements)}")
    return head + OPENING + "".join(elements) + CLOSING + tail


def main():
    worktree = Path(sys.argv[1]).resolve()
    main_rs = worktree / "crates/partsmith-wasm/src/main.rs"
    core = worktree / "ui/public/core/partsmith_core.wasm"
    original = main_rs.read_bytes()
    try:
        for name, kept, expected in BUILDS:
            main_rs.write_text(variant(original.decode(), kept, expected))
            subprocess.run(["scripts/build-wasm.sh"], cwd=worktree, check=True)
            data = core.read_bytes()
            print(
                f"SIZE {name}: {len(data)} bytes, delta {len(data) - BASE_BYTES}, sha256 {hashlib.sha256(data).hexdigest()}",
                flush=True,
            )
            main_rs.write_bytes(original)
    finally:
        main_rs.write_bytes(original)


main()
