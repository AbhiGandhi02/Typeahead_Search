import hashlib
import time
from bisect import bisect_right

NUM_NODES = 3
VIRTUAL_NODES_PER_NODE = 50
DEFAULT_TTL = 60  # seconds


class CacheNode:
    """Single logical cache node with TTL-based expiry."""

    def __init__(self, name: str):
        self.name = name
        self._store: dict[str, dict] = {}

    def get(self, key: str):
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.time() > entry["expires_at"]:
            del self._store[key]
            return None
        return entry["data"]

    def set(self, key: str, data, ttl: int = DEFAULT_TTL) -> None:
        self._store[key] = {"data": data, "expires_at": time.time() + ttl}

    def delete(self, key: str) -> None:
        self._store.pop(key, None)

    def size(self) -> int:
        return len(self._store)


class ConsistentHashRing:
    """
    Distributes cache keys across NUM_NODES physical nodes using consistent hashing.

    Each physical node has VIRTUAL_NODES_PER_NODE virtual nodes placed on an MD5
    hash ring (0 to 2^128). A lookup hashes the key and walks clockwise to the
    nearest virtual node, resolving to that virtual node's physical owner.

    Adding/removing a node only remaps keys between adjacent ring positions,
    not the entire keyspace.
    """

    def __init__(self, num_nodes: int = NUM_NODES, vnodes: int = VIRTUAL_NODES_PER_NODE):
        self._nodes: dict[str, CacheNode] = {}
        self._ring: list[int] = []          # sorted list of hash positions
        self._ring_map: dict[int, str] = {} # position -> physical node name

        for i in range(num_nodes):
            node_name = f"node-{i}"
            self._nodes[node_name] = CacheNode(node_name)
            for v in range(vnodes):
                vkey = f"{node_name}:vnode-{v}"
                pos = self._hash(vkey)
                self._ring.append(pos)
                self._ring_map[pos] = node_name

        self._ring.sort()

    @staticmethod
    def _hash(key: str) -> int:
        return int(hashlib.md5(key.encode()).hexdigest(), 16)

    def get_node(self, key: str) -> tuple[str, CacheNode]:
        """Return the (node_name, CacheNode) responsible for this key."""
        pos = self._hash(key)
        # Walk clockwise; wrap around to index 0 if past the last position
        idx = bisect_right(self._ring, pos) % len(self._ring)
        node_name = self._ring_map[self._ring[idx]]
        return node_name, self._nodes[node_name]

    def get(self, key: str) -> tuple[str, object, bool]:
        """Returns (node_name, data_or_None, is_hit)."""
        node_name, node = self.get_node(key)
        data = node.get(key)
        return node_name, data, data is not None

    def set(self, key: str, data, ttl: int = DEFAULT_TTL) -> None:
        _, node = self.get_node(key)
        node.set(key, data, ttl)

    def delete(self, key: str) -> None:
        _, node = self.get_node(key)
        node.delete(key)

    def node_stats(self) -> dict[str, int]:
        return {name: node.size() for name, node in self._nodes.items()}


cache_ring = ConsistentHashRing()
