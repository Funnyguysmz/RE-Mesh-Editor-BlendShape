import ctypes
import hashlib
import os
from pathlib import Path
import re
import struct
import uuid


STAGES = {0: "ps", 1: "vs", 2: "gs", 3: "hs", 4: "ds", 5: "cs", 6: "lib", 13: "ms", 14: "as"}
def sha256(data):
    return hashlib.sha256(data).hexdigest()


def unpack(data, fmt, offset):
    if offset < 0 or offset + struct.calcsize(fmt) > len(data):
        raise ValueError(f"Out-of-bounds {fmt} at {offset:#x}")
    return struct.unpack_from(fmt, data, offset)


def u32(data, offset):
    return unpack(data, "<I", offset)[0]


def u64(data, offset):
    return unpack(data, "<Q", offset)[0]


def cstring(data, offset, end):
    if not 0 < offset < end:
        return None
    stop = data.find(b"\0", offset, min(end, offset + 512))
    if stop <= offset or any(not 32 <= c < 127 for c in data[offset:stop]):
        return None
    return data[offset:stop].decode("ascii")


def decode_dxbc(data, offset):
    if data[offset:offset + 4] != b"DXBC":
        raise ValueError(f"No DXBC container at {offset:#x}")
    version, size, count = unpack(data, "<III", offset + 20)
    if version != 1 or count > 32 or size < 32 + count * 4 or offset + size > len(data):
        raise ValueError(f"Invalid DXBC header at {offset:#x}")
    chunks, ranges = [], []
    for i in range(count):
        relative = u32(data, offset + 32 + i * 4)
        if relative < 32 + count * 4 or relative + 8 > size:
            raise ValueError("DXBC chunk table overlaps header or exceeds container")
        start = offset + relative
        tag = data[start:start + 4].decode("ascii")
        length = u32(data, start + 4)
        if relative + 8 + length > size:
            raise ValueError("DXBC chunk exceeds container")
        ranges.append((relative, relative + 8 + length))
        chunks.append({"tag": tag, "offset": start, "relative_offset": relative, "size": length})
    ordered = sorted(ranges)
    if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("Overlapping DXBC chunks")
    dxil = next((c for c in chunks if c["tag"] == "DXIL"), None)
    if dxil is None:
        raise ValueError("This inspector expects DXIL containers")
    start = dxil["offset"] + 8
    program_version, words, magic, dxil_version, bitcode_relative, bitcode_size = unpack(data, "<6I", start)
    bitcode = start + 8 + bitcode_relative
    if magic != 0x4C495844 or words * 4 != dxil["size"]:
        raise ValueError("Invalid DXIL program header")
    if bitcode < start + 24 or bitcode + bitcode_size > start + dxil["size"]:
        raise ValueError("DXIL bitcode out of bounds")
    if data[bitcode:bitcode + 4] != b"BC\xc0\xde":
        raise ValueError("Invalid LLVM bitcode signature")
    kind = program_version >> 16
    model = f"{(program_version >> 4) & 15}.{program_version & 15}"
    return {
        "offset": offset, "size": size, "sha256": sha256(data[offset:offset + size]),
        "stage": STAGES.get(kind, str(kind)), "shader_model": model,
        "dxil_version": f"{dxil_version >> 8}.{dxil_version & 255}",
        "bitcode_offset": bitcode, "bitcode_size": bitcode_size,
        "container_hash_raw": data[offset + 4:offset + 20].hex(), "chunks": chunks,
    }


class GUID(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_ubyte * 16)]


class DxcBuffer(ctypes.Structure):
    _fields_ = [("ptr", ctypes.c_void_p), ("size", ctypes.c_size_t), ("encoding", ctypes.c_uint32)]


def guid(text):
    return GUID((ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le))


class DxcDisassembler:
    """Owned IDxcCompiler3: decode input bytes without executing shader code."""

    def __init__(self, dll):
        if os.name != "nt":
            raise RuntimeError("The optional DXC DLL bridge requires Windows")
        self.dll_path = Path(dll).resolve()
        self.dll = ctypes.WinDLL(str(self.dll_path))
        self.dll.DxcCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
        self.dll.DxcCreateInstance.restype = ctypes.c_int32
        self.compiler = ctypes.c_void_p()
        self.check(self.dll.DxcCreateInstance(
            ctypes.byref(guid("73e22d93-e6ce-47f3-b5bf-f0664f39c1b0")),
            ctypes.byref(guid("228b4687-5a6a-4730-900c-9702b2203f54")), ctypes.byref(self.compiler)))

    @staticmethod
    def check(hr):
        if hr < 0:
            raise RuntimeError(f"DXC HRESULT {hr & 0xffffffff:#010x}")

    @staticmethod
    def method(obj, index, result, *types):
        vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *types)(vtable[index])

    def release(self, obj):
        if obj:
            self.method(obj, 2, ctypes.c_uint32)(obj)

    def close(self):
        self.release(self.compiler)
        self.compiler = None

    def disassemble(self, data):
        source = ctypes.create_string_buffer(data)
        buffer = DxcBuffer(ctypes.cast(source, ctypes.c_void_p), len(data), 0)
        result, blob = ctypes.c_void_p(), ctypes.c_void_p()
        try:
            self.check(self.method(self.compiler, 4, ctypes.c_int32, ctypes.POINTER(DxcBuffer), ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
                self.compiler, ctypes.byref(buffer), ctypes.byref(guid("58346cda-dde7-4497-9461-6f87af5e0659")), ctypes.byref(result)))
            status = ctypes.c_int32()
            self.check(self.method(result, 3, ctypes.c_int32, ctypes.POINTER(ctypes.c_int32))(result, ctypes.byref(status)))
            self.check(status.value)
            self.check(self.method(result, 4, ctypes.c_int32, ctypes.POINTER(ctypes.c_void_p))(result, ctypes.byref(blob)))
            pointer = self.method(blob, 3, ctypes.c_void_p)(blob)
            size = self.method(blob, 4, ctypes.c_size_t)(blob)
            return ctypes.string_at(pointer, size).rstrip(b"\0").decode("utf-8")
        finally:
            self.release(blob)
            self.release(result)


def reflected_struct_members(body):
    """Recover nested DXC comment fields; offsets remain absolute from $Element.

    Return None for incomplete/unknown trees, so reconstruction fails closed.
    Keep the legacy flat variables alongside this tree for inspection callers.
    """
    stack, root = [], None
    for line in body.splitlines():
        opening = re.fullmatch(r';\s+struct (?:hostlayout\.)?struct\.(\w+)\s*',line)
        if opening:
            stack.append({'struct_type':opening[1], 'members':[]})
            continue
        closing = re.fullmatch(r';\s+} (\$Element|\w+(?:\[\d+\])?);\s+; Offset:\s*(\d+)(?: Size:\s*(\d+))?\s*',line)
        if closing:
            if not stack:return None
            node=stack.pop();node.update(name=closing[1],offset=int(closing[2]))
            if stack:
                stack[-1]['members'].append(node)
            elif closing[1]=='$Element' and root is None:
                root=node
            else:return None
            continue
        variable=re.fullmatch(r';\s+(.+?)\s+(\w+(?:\[\d+\])?);\s+; Offset:\s*(\d+)\s*',line)
        if variable and stack:
            stack[-1]['members'].append({'type':variable[1].strip(),'name':variable[2],'offset':int(variable[3])})
    return root['members'] if root and not stack else None


def reflection(text):
    entry = re.search(r"; EntryFunctionName: (.+)", text)
    if entry is None:
        entry = re.search(r"define void @([^ (]+)", text)
    section = text.split("; Buffer Definitions:", 1)[-1].split("; Resource Bindings:", 1)[0]
    def fields(body):
        variables = []
        for line in body.splitlines():
            # DXC 在长字段名后可能输出 ";; Offset:"；两种分隔都要接受。
            variable = re.search(r";\s+(.+?)\s+(\w+(?:\[[^]]+\])?);+\s*;?\s*Offset:\s*(\d+)", line)
            if variable and not variable[1].strip().startswith("}"):
                variables.append({"type": variable[1].strip(), "name": variable[2], "offset": int(variable[3])})
        return variables

    cbuffers = []
    for match in re.finditer(r"; cbuffer (\S+)(.*?)(?=; cbuffer |; Resource bind info|\Z)", section, re.S):
        size = re.search(r"Size:\s*(\d+)", match[2])
        cbuffers.append({"name": match[1], "size": int(size[1]) if size else None, "variables": fields(match[2])})
    structured = []
    for match in re.finditer(r"; Resource bind info for (\S+)(.*?)(?=; Resource bind info|; cbuffer |\Z)", section, re.S):
        size = re.search(r"\} \$Element;\s+; Offset:\s*0 Size:\s*(\d+)", match[2])
        if size:
            item={'name': match[1], 'size': int(size[1]), 'variables': fields(match[2])}
            members=reflected_struct_members(match[2])
            if members and any('members' in x for x in members):item['members']=members
            structured.append(item)
        else:
            scalar = re.search(r';\s+(\w+) \$Element;\s+; Offset:\s*0 Size:\s*(\d+)', match[2])
            if scalar:
                structured.append({'name': match[1], 'size': int(scalar[2]), 'element_type': scalar[1], 'variables': []})
    resources = []
    binding_section = text.split("; Resource Bindings:", 1)
    if len(binding_section) == 2:
        for line in binding_section[1].split("; ViewId state:", 1)[0].splitlines():
            if re.match(r"; \w+\s+(?:cbuffer|texture|sampler|UAV)", line):
                resources.append(line[2:].strip())
    return {"entry": entry[1] if entry else None, "cbuffers": cbuffers,
            "structured_buffers": structured, "resource_binding_rows": resources}
