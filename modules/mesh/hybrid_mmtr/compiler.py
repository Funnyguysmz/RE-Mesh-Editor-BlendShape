"""RE4 .221007879 SDF records and DXIL skinning rewrite only."""
import re
import struct
from .inspect_mmtr import decode_dxbc
from .hashes import xxh64
from .dxc import reflection_differences
from .dxil_assembly import DxilAssembly, retain_reflection

def parse(b):
    if not b[:4] == b'SDF\x00':
        raise ValueError("Unsupported RE4 MMTR: b[:4] == b'SDF\\x00'")
    groups, count, start = struct.unpack_from('<HHQ', b, 4)
    if not (groups == 3 and 0 < start < len(b)):
        raise ValueError('Unsupported RE4 MMTR: groups == 3 and 0 < start < len(b)')
    shaders = []
    off = start
    while off < len(b):
        s = decode_dxbc(b, off)
        s['index'] = len(shaders)
        s['trailer_offset'] = off + s['size']
        if not s['trailer_offset'] + 8 <= len(b):
            raise ValueError("Unsupported RE4 MMTR: s['trailer_offset'] + 8 <= len(b)")
        s['trailer_valid'] = xxh64(b[off:s['trailer_offset']], 0xffffffff) == struct.unpack_from('<Q', b, s['trailer_offset'])[0]
        if not s['trailer_valid']:
            raise ValueError("Unsupported RE4 MMTR: s['trailer_valid']")
        shaders.append(s)
        off = s['trailer_offset'] + 8
    if not off == len(b):
        raise ValueError('Unsupported RE4 MMTR: off == len(b)')
    by = {s['offset']: s for s in shaders}
    records = []
    for i in range(groups * count):
        off = 16 + i * 0x108
        if not off + 0x108 <= start:
            raise ValueError('Unsupported RE4 MMTR: off + 0x108 <= start')
        ptr = struct.unpack_from('<Q', b, off)[0]
        if not 0 < ptr < start:
            raise ValueError('Unsupported RE4 MMTR: 0 < ptr < start')
        end = b.index(b'\x00', ptr, start)
        name = b[ptr:end].decode('ascii')
        if not (name and len(name) < 256):
            raise ValueError('Unsupported RE4 MMTR: name and len(name) < 256')
        refs = []
        for field in range(8, 64, 8):
            pointer = struct.unpack_from('<Q', b, off + field)[0]
            sizepos = off + 0xb8 + (field - 8) // 2
            length = struct.unpack_from('<I', b, sizepos)[0]
            if pointer:
                if not pointer in by:
                    raise ValueError('Unsupported RE4 MMTR: pointer in by')
                s = by[pointer]
                if not s['size'] == length:
                    raise ValueError("Unsupported RE4 MMTR: s['size'] == length")
                refs.append(dict(field=field, size_field=sizepos - off, shader=s['index'], stage=s['stage']))
            elif not length == 0:
                raise ValueError('Unsupported RE4 MMTR: length == 0')
        records.append(dict(index=i, offset=off, name=name, refs=refs))
    names = [r['name'] for r in records]
    if not all((names[g * count:(g + 1) * count] == names[:count] for g in range(groups))):
        raise ValueError('Unsupported RE4 MMTR: all((names[g * count:(g + 1) * count] == names[:count] for g in range(groups)))')
    rebuilt = b[:start] + b''.join((b[s['offset']:s['trailer_offset'] + 8] for s in shaders))
    if not rebuilt == b:
        raise ValueError('Unsupported RE4 MMTR: rebuilt == b')
    return dict(groups=groups, records_per_group=count, shader_start=start, record_size=264, records=records, shaders=shaders, noop_byte_equal=True)

def rebuild(raw, info, changes):
    prefix = bytearray(raw[:info['shader_start']])
    offsets = {}
    pieces = []
    cursor = len(prefix)
    for s in info['shaders']:
        offsets[s['index']] = cursor
        blob = changes.get(s['index'], raw[s['offset']:s['trailer_offset']])
        pieces.extend([blob, struct.pack('<Q', xxh64(blob, 0xffffffff))])
        cursor += len(blob) + 8
    for r in info['records']:
        for ref in r['refs']:
            i = ref['shader']
            struct.pack_into('<Q', prefix, r['offset'] + ref['field'], offsets[i])
            if i in changes:
                struct.pack_into('<I', prefix, r['offset'] + ref['size_field'], len(changes[i]))
    out = bytes(prefix) + b''.join(pieces)
    j = parse(out)
    if not j['records'] == info['records']:
        raise ValueError("Unsupported RE4 MMTR: j['records'] == info['records']")
    for s, t in zip(info['shaders'], j['shaders'], strict=True):
        if not out[t['offset']:t['trailer_offset']] == changes.get(s['index'], raw[s['offset']:s['trailer_offset']]):
            raise ValueError("Unsupported RE4 MMTR: out[t['offset']:t['trailer_offset']] == changes.get(s['index'], raw[s['offset']:s['trailer_offset']])")
    return out

def patch(ir, vs, four=False):
    """Trace the verified INDEX inputs or pre-wave CS operands.

    Insert the discriminator before any skinning arithmetic. Numeric SSA
    operands keep their numbering because all inserted values are named.
    """
    if vs:
        slots = {int(n): int(slot) for n, slot in re.findall('^; INDEX\\s+(\\d+)\\s+xyzw\\s+(\\d+)', ir, re.M)}
        allowed = ({0: 4},) if four else ({0: 4, 1: 5}, {0: 4, 1: 6})
        if slots not in allowed:
            raise ValueError(f"Unexpected INDEX inputs: {slots}")
        loads = {}
        rows = []
        for row in re.finditer('^  %(\\d+) = call i32 @dx.op.loadInput.i32\\(i32 4, i32 (\\d+), i32 0, i8 (\\d+), i32 undef\\).*?$', ir, re.M):
            num, sig, ch = map(int, row.groups())
            if sig in slots.values():
                if (sig, ch) in loads:
                    raise ValueError("Duplicate INDEX input channel")
                rows.append(row)
                loads[sig, ch] = str(num)
                start = row.end() + 1
        if len(loads) != len(slots) * 4:
            raise ValueError("Missing INDEX input channels")
        args = [loads[slots[j], k] for j in range(len(slots)) for k in range(4)]
    else:
        args = re.findall(' = call i32 @dx.op.waveReadLaneFirst.i32\\(i32 118, i32 %(\\d+)\\)', ir)
        if four:
            if len(args) != 5 or args[4] != args[0]:
                raise ValueError("Expected four skinning operands and a repeated first operand")
        elif len(args) != 16 or set(args[:8]) != set(args[8:]):
            raise ValueError("Expected two sets of eight skinning operands")
        start = ir.rfind('\n', 0, ir.index(' = call i32 @dx.op.waveReadLaneFirst.i32')) + 1
    a, b = (ir[:start], ir[start:])
    width = 4 if four else 8
    args = args[:width]
    if len(set(args)) != width:
        raise ValueError('Repeated or missing bone indices')
    # Some outline VS variants load y only in a later conditional block.
    # Read all four inputs in the entry block so every use is dominated.
    # Keep the old numeric SSA definitions to preserve DXIL numbering.
    delayed = vs and four and re.search(r"^  (?:br |switch )", ir[rows[0].start():start], re.M)
    original = args
    if delayed:
        a, b = ir[:rows[0].start()], ir[rows[0].start():]
        if re.search(r"^  (?:br |switch )", a, re.M):
            raise ValueError("INDEX input outside the entry block")
        args = [f"hybridInput{k}" for k in range(width)]
        for row in rows:
            channel = int(row.group(3))
            a += row.group(0).replace("%" + row.group(1) + " =", "%" + args[channel] + " =") + "\n"
    # Decode three 10-bit slots per little-endian word, with bits 30..31 reserved.
    if four:
        code = [f'  %wide = icmp uge i32 %{args[3]}, 192']
    else:
        code = [f'  %both = and i32 %{args[3]}, %{args[7]}', '  %wide = icmp uge i32 %both, 192']
    for k, i in enumerate(args):
        if not len(re.findall('%' + i + '\\b', a)) == 1:
            raise ValueError("Unsupported RE4 MMTR: len(re.findall('%' + i + '\\\\b', a)) == 1")
        if k < (3 if four else 6):
            start = k // 3 * 4 + k % 3
            shift = k % 3 * 2
            lo, hi = args[start:start + 2]
            code.extend([f'  %lo{k} = lshr i32 %{lo}, {shift}', f'  %hi{k} = shl i32 %{hi}, {8 - shift}', f'  %joined{k} = or i32 %lo{k}, %hi{k}', f'  %idx{k} = and i32 %joined{k}, 1023'])
            val = f'%idx{k}'
        else:
            val = '0'
        code.append(f'  %decoded{k} = select i1 %wide, i32 {val}, i32 %{i}')
        operand = r"%" + original[k] + r"\b(?!\s*=)"
        b, count = re.subn(operand, f'%decoded{k}', b)
        if not count >= 1:
            raise ValueError('Unsupported RE4 MMTR: count >= 1')
    return a + '\n'.join(code) + '\n' + b

def interface_chunks(data: bytes):
    info = decode_dxbc(data, 0)
    return {c['tag']: data[c['offset'] + 8:c['offset'] + 8 + c['size']] for c in info['chunks'] if c['tag'] in ('ISG1', 'OSG1', 'PSG1', 'SFI0')}

def convert(raw, dll, cache, four=False):
    info = parse(raw)
    refs = [(r["name"], ref) for r in info["records"] for ref in r["refs"]]
    targets = {ref["shader"] for name, ref in refs
               if "Skinning" in name and ref["stage"] in ("vs", "cs")}
    if not targets or any(ref["shader"] in targets and "Skinning" not in name
                          for name, ref in refs):
        raise ValueError("Missing or shared skinning shader, cannot isolate RE4 skinning")
    changes = {}
    comp = DxilAssembly(dll)
    try:
        for index in sorted(targets):
            shader = info["shaders"][index]
            key = (shader["sha256"], four)
            if key not in cache:
                src = raw[shader["offset"]:shader["trailer_offset"]]
                old = comp.disassemble(src)
                blob, _ = comp.assemble(patch(old, shader["stage"] == "vs", four))
                blob, _ = comp.validate(retain_reflection(blob, src))
                actual = comp.disassemble(blob)
                if (interface_chunks(blob) != interface_chunks(src)
                        or reflection_differences(old, actual)
                        or actual.count("select i1 %wide") != (4 if four else 8)):
                    raise ValueError(f"DXIL contract mismatch at {index}")
                cache[key] = blob
            changes[index] = cache[key]
    finally:
        comp.close()
    print("RE4 Hybrid validated", len(changes), "VS/CS shaders")
    return rebuild(raw, info, changes)
