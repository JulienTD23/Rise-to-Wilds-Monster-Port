"""Parse / rebuild a Wwise music-switch decision tree (bank v140/v145, 12-byte nodes)."""
import struct

def locate(b, o):
    """Return (n_args, groups_off, tree_size_off) for music switch object o."""
    body, end = o['body'], o['end']
    for q in range(body, end - 5):
        size = struct.unpack_from('<I', b, q)[0]
        if size and size % 12 == 0 and q + 5 + size == end:
            for n in range(1, 33):            # Wilds' battle switch has 16 arguments
                at = q - 5 * n - 4
                if at > body and struct.unpack_from('<I', b, at)[0] == n:
                    return n, at, q
    raise ValueError('decision tree not found')

class Node:
    __slots__ = ('key', 'audio', 'weight', 'prob', 'children')
    def __init__(self, key, audio=None, weight=50, prob=100, children=None):
        self.key, self.audio, self.weight, self.prob, self.children = key, audio, weight, prob, children or []

def parse(b, o):
    n, at, q = locate(b, o)
    size = struct.unpack_from('<I', b, q)[0]
    mode = b[q + 4]
    base = q + 5
    count = size // 12
    raw = [struct.unpack_from('<IIHH', b, base + i * 12) for i in range(count)]
    def build(i, depth):
        key, child, w, p = raw[i]
        if depth == n:
            return Node(key, child, w, p)
        idx, cnt = child & 0xFFFF, child >> 16
        return Node(key, None, w, p, [build(idx + k, depth + 1) for k in range(cnt)])
    root = build(0, 0)
    groups = struct.unpack_from(f'<{n}I', b, at + 4)
    return {'n': n, 'groups': groups, 'mode': mode, 'root': root, 'tree_off': q, 'count': count,
            'tree_end': base + size}

def serialize(root, n):
    """Breadth-first layout; children of each node contiguous and sorted by key."""
    order, level = [root], [root]
    index = {id(root): 0}
    while level:
        nxt = []
        for node in level:
            node.children.sort(key=lambda c: c.key)
            for c in node.children:
                index[id(c)] = len(order); order.append(c); nxt.append(c)
        level = nxt
    out = bytearray()
    depth = {id(root): 0}
    for node in order:
        for c in node.children: depth[id(c)] = depth[id(node)] + 1
    for node in order:
        if depth[id(node)] == n:
            child = node.audio
        else:
            first = index[id(node.children[0])] if node.children else 0
            child = first | (len(node.children) << 16)
        out += struct.pack('<IIHH', node.key, child, node.weight, node.prob)
    return bytes(out)

def paths(node, n, prefix=()):
    if not node.children and node.audio is not None:
        yield prefix + (node.key,), node.audio
    for c in node.children:
        yield from paths(c, n, prefix + (node.key,))
