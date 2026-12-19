"""Check the actual arm64 Image banner and all in-tree and external modules."""
from pathlib import Path
from hashlib import sha256
import hashlib
import json
import os
import shutil
import subprocess

import sys
from marble_sign import check_signer, sign_all

repo = Path(__file__).resolve().parents[1]
root = Path(os.environ["RUNNER_TEMP"]) / "marble"
out = root / "out"
dest = root / "artifacts"
release = (out / "include/config/kernel.release").read_text().strip()
expected = json.loads((repo / "config/upstream-lock.json").read_text())["kernel_release"]
image = out / "arch/arm64/boot/Image"
if release != expected or f"Linux version {release} ".encode() not in image.read_bytes():
    raise ValueError(f"Image banner / kernel.release mismatch: {release}, expected {expected}")
if "CONFIG_FINGERPRINT_XIAOMI_FP=y" not in (out / ".config").read_text().splitlines():
    raise ValueError("Marble fingerdown driver missing from configuration")
if not any(m.removeprefix("kernel/") == "drivers/input/fingerprint/xiaomi_fingerprint.ko"
           for m in (out / "modules.builtin").read_text().splitlines()):
    raise ValueError("Marble fingerdown driver not built into Image")
if b"xiaomi-fingerprint\0" not in image.read_bytes() or b"fingerdown\0" not in image.read_bytes():
    raise ValueError("Fingerprint OF match or attribute name missing from Image")
if b"v3.0.0-5a3ec414@builtin-new" in image.read_bytes():
    raise ValueError("Unexpected Nova version in rootless Image")
with (out / "System.map").open() as symbols:
    for line in symbols:
        if (fields := line.split()) and fields[-1].startswith(("ksu_", "kernelsu_", "susfs_", "sukisu_")):
            raise ValueError(f"Unexpected root symbol: {fields[-1]}")
if sys.argv[1:] == ["--cert-only"]:
    check_signer(out, image.read_bytes(), initial=True)
    sys.exit(0)
if sys.argv[1:]:
    raise SystemExit("Unexpected arguments")
dest.mkdir()
for f in (image, out / ".config", out / "Module.symvers", out / "System.map"):
    if not f.stat().st_size:
        raise ValueError(f"Empty {f}")
    shutil.copyfile(f, dest / f.name)

layout = json.loads((repo / "config/module-layout-reference.json").read_text())
vendor_boot = {Path(r["path"]).name for r in layout.get("vendor_boot", [])
               if r["path"].endswith(".ko") and r.get("payload_sha256")}
vendor_dlkm = {Path(r["path"]).name for r in layout.get("vendor_dlkm", [])
               if r["path"].endswith(".ko") and r.get("payload_sha256")}
vendor = {Path(r["path"]).name for r in layout.get("vendor", [])
          if r["path"].endswith(".ko") and r.get("payload_sha256")}
required = {Path(r["path"]).name for entries in layout.values() for r in entries
            if r["path"].endswith(".ko") and r.get("payload_sha256")}
if len(required) != 441 or len(vendor_boot) != 86:
    raise ValueError("Unexpected module manifest")
categories = {}
for name in required:
    if name in vendor:
        categories[name] = "vendor"
    elif name in vendor_boot:
        categories[name] = "vendor_boot"
    elif name in vendor_dlkm:
        categories[name] = "vendor_dlkm"
    else:
        raise ValueError(f"Unclassified module: {name}")
names = set()
modules = []
rows = []
magic = None
for group, folder in [("kernel", out), ("external", root / "modules")]:
    for mod in sorted(folder.rglob("*.ko")):
        if mod.is_symlink() or not mod.is_file():
            raise ValueError(mod)
        if mod.name in names:
            raise ValueError(f"Duplicated module name: {mod.name}")
        if mod.name not in categories:
            raise ValueError(f"Unexpected module: {mod.name}")
        names.add(mod.name)
        modules.append((mod, Path(categories[mod.name]) / "lib/modules" / mod.name))
if required != names:
    raise ValueError(sorted(required ^ names))

sign_all(out, dest, image.read_bytes(), modules)
details = ["name\tsha256\tvermagic\tCMS"]
for mod, rel in modules:
    target = dest / rel
    value = subprocess.check_output(["modinfo", "-F", "vermagic", target], text=True).strip()
    if magic is None:
        magic = value
    if not value.startswith(release + " ") or value != magic:
        raise ValueError(f"vermagic mismatch: {rel}: {value!r} vs {magic!r}")
    if mod.name in ("msm_drm.ko", "sched-walt.ko"):
        symbols = subprocess.check_output(["llvm-nm", "--defined-only", target], text=True)
        actual = {s[-1].split(".llvm.")[0] for line in symbols.splitlines() if (s := line.split())}
        if mod.name == "msm_drm.ko":
            wanted = set((repo / "config/mi-display-symbols.txt").read_text().splitlines())
            if len(wanted) != 61:
                raise ValueError("Expected the 61 A3 symbols")
        else:
            wanted = {"do_core_ctl", "core_ctl_thread", "store_min_cpus", "store_max_cpus"}
        if wanted - actual:
            raise ValueError(f"Missing from {rel}: {sorted(wanted - actual)}")
    digest = sha256(target.read_bytes()).hexdigest()
    rows.append(f"{digest}  {rel}")
    details.append(f"{mod.name}\t{digest}\t{value}\tverified")
(dest / "verified-modules.tsv").write_text("\n".join(details) + "\n")
(dest / "modules.sha256").write_text("\n".join(rows) + "\n")
by_name = {mod.name: dest / rel for mod, rel in modules}
for category in ("vendor", "vendor_boot", "vendor_dlkm"):
    folder = dest / category / "lib/modules"
    folder.mkdir(parents=True, exist_ok=True)
    if not any(item.suffix == ".ko" for item in folder.iterdir()):
        (folder / ".keep").write_text("")
wifi = by_name["qca_cld3_qca6490.ko"]
print("Signed Wi-Fi bytes:", wifi.stat().st_size)
if not 10_000_000 < wifi.stat().st_size < 20_000_000:
    raise ValueError("Check Wi-Fi debug stripping")
dtbo = Path(os.environ["RUNNER_TEMP"]) / "verified-dtbo.img"
shutil.copyfile(dtbo, dest / "dtbo.img")
if sha256((dest / "dtbo.img").read_bytes()).hexdigest() != "534314b025c7c039e57fc90307218a09e53a32d36bbcb47f964f6c06c8cdfca8":
    raise ValueError("DTBO changed after preflight")
summary = f"{len(rows)} CMS signatures verified against Image, 441/441 expected names, vermagic: {magic}"
print(summary)
with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
    print(summary, file=f)
with (dest / "SHA256SUMS").open("w") as manifest:
    for item in sorted(p for p in dest.rglob("*") if p.is_file() and p.name != "SHA256SUMS"):
        with item.open("rb") as data:
            print(hashlib.file_digest(data, "sha256").hexdigest(), " ",
                  item.relative_to(dest), sep="", file=manifest)
