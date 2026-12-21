"""Stage the mesh and its RE4 material dependencies before replacing files."""
import hashlib
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from .hybrid_mmtr.verified import KNOWN, FOUR_SOURCE, FOUR_PACKED


def stm(path):
    return next((p for p in path.parents if p.name.lower() == "stm"
                 and p.parent.name.lower() == "natives"), None)


def dxc(directory):
    folders = [directory] if directory else [os.environ.get("RE4_DXC_DIR")]
    if not directory:
        if os.environ.get("VULKAN_SDK"):
            folders.append(Path(os.environ["VULKAN_SDK"]) / "Bin")
        kits = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        folders.extend(sorted((kits / "Windows Kits/10/bin").glob("10.*/x64"), reverse=True))
    for folder in folders:
        if folder and Path(folder).is_absolute() and all(
                (Path(folder) / name).is_file() for name in ("dxcompiler.dll", "dxil.dll")):
            return Path(folder) / "dxcompiler.dll"
    raise ValueError("请选择可信的 Microsoft DXC bin/x64 目录，需要 dxcompiler.dll 和 dxil.dll")


def entries(data):
    if data[:4] != b"MDF\0":
        raise ValueError("Expected RE4 MDF2.32")

    def string(offset):
        pos = offset
        while pos + 1 < len(data) and pos - offset < 2048:
            if data[pos:pos + 2] == b"\0\0":
                return data[offset:pos].decode("utf-16le")
            pos += 2
        raise ValueError("Invalid MDF string offset")

    for i in range(struct.unpack_from("<H", data, 6)[0]):
        # RE4 MDF2.32: 100-byte material header, absolute UTF-16 pointers.
        base = 16 + i * 100
        name, path = struct.unpack_from("<Q76xQ", data, base)
        yield string(name), string(path), base + 84


def resource(root, name):
    path = (root / (name + ".221007879")).resolve()
    if not path.is_relative_to(root.resolve()) or not name.lower().endswith(".mmtr"):
        raise ValueError(f"Invalid MMTR path: {name}")
    return path


def material_files(source, root, output, affected, compiler, four_issues=None):
    data = bytearray(source.read_bytes())
    materials = list(entries(data))
    missing = affected.difference(name for name, _, _ in materials)
    if missing:
        raise ValueError(f"MDF 缺少材质 {sorted(missing)}")
    cache, files, links = {}, {}, {}
    four_paths = set()
    for name, path, offset in materials:
        if name not in affected:
            continue
        if path not in links:
            raw = resource(root, path).read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            four = digest in (FOUR_SOURCE, FOUR_PACKED)
            if four:
                four_paths.add(path)
            if digest not in KNOWN and path != f"_Chainsaw/MasterMaterial/Custom/H10/{digest}.mmtr":
                from .hybrid_mmtr.compiler import convert
                try:
                    raw = convert(raw, dxc(compiler), cache, four=four)
                except Exception as exc:
                    raise ValueError(f"{name} / {path}: {exc}") from exc
                digest = hashlib.sha256(raw).hexdigest()
            new = f"_Chainsaw/MasterMaterial/Custom/H10/{digest}.mmtr"
            files[resource(output, new)] = raw
            if path != new:
                links[path] = len(data)
                data.extend((new + "\0").encode("utf-16le"))
            else:
                links[path] = None
        if path in four_paths and four_issues and name in four_issues:
            raise ValueError(f"{name}: {four_issues[name]}")
        if links[path] is not None:
            struct.pack_into("<Q", data, offset, links[path])
    for name, path, _ in entries(data):
        if name in affected and resource(output, path) not in files:
            raise ValueError("MDF reference verification failed")
    return files, bytes(data)


def export_bundle(filename, origin, affected, write_mesh, mdf="", stm_dir="", compiler="", four_issues=None):
    dest = Path(filename).absolute()
    if not dest.name.lower().endswith(".mesh.221108797"):
        raise ValueError("RE4 Hybrid 输出文件名须为 *.mesh.221108797")
    target = dest.with_suffix("").with_suffix(".mdf2.32")
    source = Path(mdf) if mdf else target
    if not mdf and not source.is_file() and origin:
        source = Path(origin).with_suffix("").with_suffix(".mdf2.32")
    if not source.is_file() or not source.name.lower().endswith(".mdf2.32"):
        raise ValueError("请选择对应的源 MDF2.32 材质文件")
    root = Path(stm_dir) if stm_dir else stm(source) or source.parent / "natives/STM"
    if not root.is_dir():
        raise ValueError("请指定包含源 MMTR 的 natives/STM 目录")
    output = stm(dest) or dest.parent / "natives/STM"
    files, files_mdf = material_files(source, root, output, affected, compiler, four_issues)
    files[target] = files_mdf
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder)
        write_mesh(tmp / dest.name)
        staged = {}
        for i, (path, content) in enumerate(files.items()):
            if path.is_file() and path.read_bytes() == content:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            staged[path] = tmp / str(i)
            staged[path].write_bytes(content)
        staged[dest] = tmp / dest.name
        replaced = {}
        try:
            for i, (path, payload) in enumerate(staged.items()):
                previous = None
                if path.exists():
                    if not path.is_file():
                        raise ValueError(f"Not a file: {path}")
                    previous = tmp / f"old{i}"
                    os.replace(path, previous)
                replaced[path] = previous
                os.replace(payload, path)
        except Exception:
            for path, previous in reversed(list(replaced.items())):
                if previous:
                    os.replace(previous, path)
                elif path.exists():
                    path.unlink()
            raise
    print("RE4 Hybrid MDF", target, "MMTR root", output)
