"""Mixed RE4R skinning. The two high bit pairs are a per-vertex discriminator."""
import numpy as np


def marked(ids):
    return (ids[:, 3] & ids[:, 7]) >= 192


def decode(ids, weights):
    wide = marked(ids)
    if weights[wide, 6:].any():
        raise ValueError("Invalid RE4 hybrid marker on a 7/8-influence vertex")
    result = ids.astype("<u2")
    words = np.ascontiguousarray(ids[wide]).view("<u4")
    result[wide, :6] = ((words[:, :, None] >> [0, 10, 20]) & 1023).reshape(-1, 6)
    result[wide, 6:] = 0
    return result


def encode(ids, weights):
    ids = np.where(weights != 0, ids, 0)
    if (ids > 1023).any() or (ids < 0).any():
        raise ValueError("RE4 hybrid bone index outside 0..1023")
    wide = (ids >= 256).any(axis=1)
    packed = ids.astype("u1")
    weights = weights.copy()
    # Avoid accidental tags on legacy rows. Move index and weight together.
    for row in np.flatnonzero(marked(packed) & ~wide):
        choices = np.flatnonzero(ids[row] < 192)
        if not len(choices):
            raise ValueError(f"Vertex {row}: ambiguous legacy marker, reorder palette")
        swap = [7, choices[0]]
        for array in (packed, weights):
            array[row, swap] = array[row, swap[::-1]]
    order = np.argsort(weights[wide] == 0, axis=1, kind="stable")
    weights[wide] = np.take_along_axis(weights[wide], order, axis=1)
    if weights[wide, 6:].any():
        raise ValueError("A 10-bit vertex cannot have more than six weights")
    slots = np.take_along_axis(ids[wide], order, axis=1)[:, :6].astype("<u4")
    triples = slots.reshape(-1, 2, 3)
    words = 0xc0000000 | triples[:, :, 0] | (triples[:, :, 1] << 10) | (triples[:, :, 2] << 20)
    packed[wide] = words.astype("<u4").view("u1")
    return packed, weights


def check_four(ids, active):
    """Single-INDEX shaders ignore the second word. Never drop an influence."""
    wide = ((ids >= 256) & active).any(axis=1)
    excess = wide & (active.sum(axis=1) > 3)
    if excess.any():
        return f"顶点 {np.argmax(excess)} 的四槽材质扩展后最多支持 3 个影响，请先调整权重或骨骼顺序"
    collision = ~wide & active[:, 3] & (ids[:, 3] >= 192)
    if collision.any():
        return f"顶点 {np.argmax(collision)} 第四个索引与四槽扩展标记冲突，请调整骨骼顺序"


def prepare(mesh, original, four_issues=None):
    """Keep source palette stable, reserving legacy slots for 7/8 influence rows."""
    palette = mesh.skeleton.weightedBones
    if len(palette) > 1024:
        raise ValueError("RE4 hybrid supports up to 1024 weighted bones")
    names = set(palette)
    preferred = list(dict.fromkeys([n for n in original if n in names] + palette))
    constrained = set()
    full = set()
    parts = []
    for lod in mesh.mainMeshLODList:
        for group in lod.visconGroupList:
            for part in group.subMeshList:
                if not len(part.weightIndicesList):
                    continue
                ids = np.asarray(part.weightIndicesList)
                active = np.asarray(part.weightList) > 0
                required = ids[active & (active.sum(axis=1)[:, None] > 6)]
                constrained.update(palette[i] for i in np.unique(required))
                for row in ids[active.all(axis=1)]:
                    full.add(tuple(sorted(palette[i] for i in row)))
                parts.append((part, ids, active))
    if len(constrained) > 256:
        raise ValueError("7/8-weight vertices collectively require more than 256 bones")
    if not constrained.issubset(preferred[:256]):
        preferred.sort(key=lambda name: name not in constrained)
    # An eight-weight vertex needs at least one byte below 192 to escape
    # a false marker. Keep one representative in the low range for each row.
    if any(set(row).isdisjoint(preferred[:192]) for row in full):
        low = set()
        for row in sorted(full):
            if low.isdisjoint(row):
                low.add(min(row, key=preferred.index))
        if len(low) > 192:
            raise ValueError("Too many overlapping legacy markers, adjust bone order")
        preferred[:256] = sorted(preferred[:256], key=lambda name: name not in low)
    positions = {name: i for i, name in enumerate(preferred)}
    mapping = np.array([positions[n] for n in palette], dtype="<u2")
    affected = set()
    count = 0
    for part, ids, active in parts:
        part.weightIndicesList = mapped = mapping[ids]
        rows = ((mapped >= 256) & active).any(axis=1)
        name = mesh.materialNameList[part.materialIndex]
        if four_issues is not None:
            issue = check_four(mapped, active)
            if issue:
                four_issues.setdefault(name, issue)
        if rows.any():
            affected.add(name)
            count += int(rows.sum())
    palette[:] = preferred
    print(f"RE4 Hybrid: {len(palette)} palette entries, {count} wide vertices", sorted(affected))
    return affected
