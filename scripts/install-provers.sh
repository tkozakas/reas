#!/usr/bin/env bash
# Builds Vampire, E, Mace4 and tptp_to_ladr from source into PREFIX (default ~/.local/bin).
# The versions are the ones recorded in data/tools.json.
set -euo pipefail

VAMPIRE_VERSION=5.1.0
E_VERSION=3.2.5
LADR_VERSION=LADR-2009-11A

PREFIX=${1:-$HOME/.local/bin}
CC=${CC:-cc}
JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
# LADR is K&R-era C that newer compilers reject by default.
LADR_CFLAGS="-O2 -Wno-implicit-int -Wno-implicit-function-declaration -std=gnu89"

mkdir -p "$PREFIX"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

fetch() {
    curl -fsSL "$1" | tar -xz -C "$work"
}

install_vampire() {
    local src="$work/vampire"
    git clone --quiet --depth 1 --branch "v$VAMPIRE_VERSION" https://github.com/vprover/vampire "$src"
    # Only the required submodules: z3 is optional and very large.
    git -C "$src" submodule update --quiet --init --depth 1 viras cadical
    cmake -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release
    cmake --build "$src/build" --target vampire -j "$JOBS"
    install -m 755 "$src/build/vampire" "$PREFIX/vampire"
}

install_eprover() {
    fetch "https://github.com/eprover/eprover/archive/refs/tags/E-$E_VERSION.tar.gz"
    local src="$work/eprover-E-$E_VERSION"
    (cd "$src" && ./configure && make rebuild)
    install -m 755 "$src/PROVER/eprover" "$PREFIX/eprover"
}

ladr_lib() {
    local src="$work/$LADR_VERSION"
    [[ -d "$src" ]] || fetch "https://www.cs.unm.edu/~mccune/prover9/download/$LADR_VERSION.tar.gz"
    make -C "$src/ladr" libladr.a CC="$CC" CFLAGS="$LADR_CFLAGS"
}

# Mace4 and tptp_to_ladr are linked by hand: the upstream Makefiles put -lm before
# the libraries, which linkers with --as-needed reject.
install_mace4() {
    ladr_lib
    local src="$work/$LADR_VERSION/mace4.src"
    make -C "$src" libmace4.a mace4.o CC="$CC" CFLAGS="$LADR_CFLAGS"
    # shellcheck disable=SC2086
    "$CC" $LADR_CFLAGS -o "$src/mace4" "$src/mace4.o" "$src/libmace4.a" "$src/../ladr/libladr.a" -lm
    install -m 755 "$src/mace4" "$PREFIX/mace4"
}

install_tptp_to_ladr() {
    ladr_lib
    local src="$work/$LADR_VERSION/provers.src"
    # shellcheck disable=SC2086
    "$CC" $LADR_CFLAGS -o "$src/tptp_to_ladr" "$src/tptp_to_ladr.c" "$src/../ladr/libladr.a" -lm
    install -m 755 "$src/tptp_to_ladr" "$PREFIX/tptp_to_ladr"
}

tools=(vampire eprover mace4 tptp_to_ladr)
status=()
failed=0

for i in "${!tools[@]}"; do
    tool=${tools[$i]}
    if [[ -x "$PREFIX/$tool" ]]; then
        status[$i]="skipped (already present)"
        continue
    fi
    echo "== $tool: building"
    set +e
    (set -e; "install_$tool")
    rc=$?
    set -e
    if ((rc == 0)); then
        status[$i]=installed
    else
        echo "== $tool: build failed (exit $rc)" >&2
        status[$i]=failed
        failed=1
    fi
done

echo
for i in "${!tools[@]}"; do
    echo "${tools[$i]}: ${status[$i]}"
done

if ((failed == 0)); then
    echo
    "$PREFIX/vampire" --version || failed=1
    "$PREFIX/eprover" --version || failed=1
    echo "done, make sure $PREFIX is on PATH"
fi

exit "$failed"
