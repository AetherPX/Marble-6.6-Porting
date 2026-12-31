#!/usr/bin/env bash
set -euo pipefail
: "${GITHUB_WORKSPACE:?}" "${RUNNER_TEMP:?}"
repo=$GITHUB_WORKSPACE
root=$RUNNER_TEMP/marble
mkdir -p "$root"
cd "$root"
lock() { jq -er --arg name "$1" --arg field "$2" '.sources[$name][$field]' "$repo/config/upstream-lock.json"; }
fetch_pinned() {
    local dir=$1 url=$2 rev=$3
    git init -q "$dir"
    for delay in 2 8 16; do
        git -C "$dir" fetch -q --depth=1 --no-tags "$url" "$rev" && break
        sleep "$delay"
    done
    git -C "$dir" checkout -q --detach "$rev"
    test "$(git -C "$dir" rev-parse HEAD)" = "$rev"
}
fetch_source() { fetch_pinned "$1" "$(lock "$2" url)" "$(lock "$2" revision)"; }
fetch_source src kernel
fetch_source modules vendor_modules
ln -s src sm8450
git -C src apply --index "$repo/patches/kernel/stable-6.6.165.patch"
test "$(git -C src write-tree)" = "$(jq -r '.stable.merged_tree' "$repo/config/upstream-lock.json")"
for i in 0 1; do
    version=$(jq -er ".updates[$i].tag" "$repo/config/upstream-lock.json")
    git -C src apply --index --whitespace=error-all "$repo/patches/kernel/stable-${version#v}.patch"
    test "$(git -C src write-tree)" = "$(jq -er ".updates[$i].merged_tree" "$repo/config/upstream-lock.json")"
done
grep -qx 'SUBLEVEL = 167' src/Makefile
git -C src apply --index --whitespace=error-all "$repo/patches/kernel/marble-6.6.167-mm-kabi.patch"
git -C src apply "$repo/patches/kernel/ufs-resume.patch"
git -C src apply --exclude='KernelSU/*' "$repo/patches/kernel/seccomp-detached-filter.patch"
git -C src apply "$repo/patches/thinlto/kernel.patch"
git -C src apply "$repo/patches/thinlto/mihw-memlat.patch"
test ! -e src/drivers/mihw
test ! -e src/include/linux/mihw_memlat.h
cp -R "$repo/drivers/mihw" src/drivers/
cp "$repo/include/linux/mihw_memlat.h" src/include/linux/
sha256sum --quiet -c "$repo/config/mihw-sources.sha256"
git -C modules apply "$repo/patches/drivers/0001-0002-group-e.mbox"
git -C modules apply "$repo/patches/thinlto/drivers.patch"
sha256sum --quiet -c "$repo/config/thinlto-sources.sha256"
git -C modules apply "$repo/patches/drivers/marble-wlan-recovery.patch"
git -C modules apply "$repo/patches/drivers/marble-wlan-rx-flush.patch"
git -C modules apply "$repo/patches/drivers/marble-wlan-qmi-vote.patch"
git -C modules apply "$repo/patches/drivers/marble-wlan-tx-ac-threshold.patch"
git -C modules apply "$repo/patches/drivers/marble-wlan-on-retry.patch"
# Each module fix is independently removable. Run after the RC3.1 stack.
for fix in "$repo"/patches/stability/modules/*.patch; do
    if [ -f "$fix" ]; then git -C modules apply --whitespace=error-all "$fix"; fi
done
git -C src apply "$repo/patches/kernel/marble-fp.patch"
cp "$repo/drivers/input/fingerprint/xiaomi_fingerprint.c" src/drivers/input/fingerprint/
git -C src apply "$repo/patches/kernel/marble-millet.patch"
cp "$repo/drivers/android/"{marble_millet.c,millet_wire.h} src/drivers/android/
git -C src apply "$repo/patches/kernel/icc-debugfs.patch"
git -C src apply "$repo/patches/kernel/marble-minet.patch"
cp "$repo/net/"{marble_flow.h,marble_minet.c,marble_miwill.c} src/net/
cp "$repo/config/kernels/abi_symbollist.raw" src/
python3 -B "$repo/ci/rootless_release.py"
mkdir out
bash src/scripts/kconfig/merge_config.sh -m -O out \
    "$repo/config/kernels/rootless.config" "$repo/config/kernels/marble66-thin.fragment"

url=$(lock clang url)
rev=$(lock clang revision)
tc=$(lock clang toolchain)
mkdir -p "llvm/$tc"
if curl -fLsS --retry 2 --connect-timeout 20 --max-time 420 \
    "$url/+archive/$rev/$tc.tar.gz" -o clang.tar.gz && tar -xzf clang.tar.gz -C "llvm/$tc"; then
    bin="$root/llvm/$tc/bin"
else
    git init -q prebuilt
    git -C prebuilt fetch --filter=blob:none --depth=1 --no-tags "$url" "$rev"
    git -C prebuilt remote add aosp "$url"
    git -C prebuilt config remote.aosp.promisor true
    git -C prebuilt config remote.aosp.partialclonefilter blob:none
    git -C prebuilt checkout "$rev" -- "$tc"
    bin="$root/prebuilt/$tc/bin"
fi
"$bin/clang" --version | tee clang-version.txt
grep -F 'r510928' clang-version.txt
for tool in ld.lld llvm-ar llvm-nm llvm-objcopy llvm-strip; do test -x "$bin/$tool"; done
echo "$bin" >> "$GITHUB_PATH"
