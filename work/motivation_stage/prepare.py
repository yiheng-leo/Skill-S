"""Extract and deterministically relabel the four public EoH-S TSP training sets."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import pickle
import random

import numpy as np


COMMIT = "7d4b1f77d1b101125cd713b1d247e3a2e46cf407"
FILES = {
    (3, 0.03): "19265cf6cc1d42e54af53e290870829219e11c5cfefa7b9fded33a85f1dc2518",
    (3, 0.07): "2fd829f08447807e5a2aa25df3c5080195f60a4d4d8fa915aa18fbeb8cd0342b",
    (10, 0.03): "182bfd320f0b71d7970df8ef7ad4510affa99fc0b660cb9f3f7190d0d008cd83",
    (10, 0.07): "080fa0f15f2caade8c17404989b886052b3706c205b9b972f9e48db0af3810e9",
}


class ArrayUnpickler(pickle.Unpickler):
    """Load only the four known NumPy pickles after verifying their hashes."""

    def find_class(self, module, name):
        scope = {
            "numpy": {"dtype", "ndarray"},
            "numpy.core.multiarray": {"_reconstruct", "scalar"},
        }
        if name not in scope.get(module, set()):
            raise pickle.UnpicklingError(f"Unexpected object {module}.{name}")
        return super().find_class(module, name)


def prepare(directory):
    maps = []
    source_files = []
    seen = set()
    for (clusters, sigma), expected in FILES.items():
        filename = f"dataset_tsp_{clusters}_{sigma:.2f}_32_training.pkl"
        raw = (directory / filename).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"File differs from the pinned public dataset: {filename}")
        entries = ArrayUnpickler(BytesIO(raw)).load()
        if len(entries) != 32:
            raise ValueError(f"Expected 32 maps in {filename}")
        source_files.append({"filename": filename, "sha256": expected, "count": len(entries)})
        for source_index, (coordinates, _, _) in enumerate(entries):
            map_id = f"k{clusters}-s{sigma:.2f}-{source_index:02d}"
            if coordinates.ndim != 2 or coordinates.shape[1] != 2 or len(coordinates) < 3:
                raise ValueError(f"Invalid shape in {map_id}")
            if not np.all(np.isfinite(coordinates) & (coordinates >= 0) & (coordinates <= 1)):
                raise ValueError(f"Invalid coordinates in {map_id}")
            points = coordinates.tolist()
            signature = tuple(sorted(map(tuple, points)))
            if signature in seen:
                raise ValueError(f"Duplicate map in {map_id}")
            seen.add(signature)
            seed = int.from_bytes(sha256(f"motivation-v1/{map_id}".encode()).digest(), "big")
            random.Random(seed).shuffle(points)
            maps.append({"id": map_id, "clusters": clusters, "sigma": sigma,
                         "source_index": source_index, "n": len(points),
                         "family": "tsp", "coordinates": points})

    destination = Path(__file__).resolve().parent / "data"
    destination.mkdir(exist_ok=True)
    output = destination / "maps.json"
    output.write_text(json.dumps(maps, separators=(",", ":"), allow_nan=False) + "\n")
    manifest = {
        "source_directory": f"https://github.com/FeiLiu36/EoH-S/tree/{COMMIT}/datasets/tsp",
        "source_commit": COMMIT, "files": source_files, "maps": len(maps),
        "maps_json_sha256": sha256(output.read_bytes()).hexdigest(),
        "source_index": "Zero-based index in the source pickle.",
        "city_order": "Start with source coordinates in source order. Use Python random.Random(seed).shuffle on that list. Seed is the full SHA-256 digest of UTF-8 'motivation-v1/{map_id}' as a big-endian integer. All skills share the same city numbering and start at 0.",
        "coordinates": "Converted source coordinates to JSON numbers exactly; ignored source distances and baseline.",
    }
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Prepared {len(maps)} unique maps, {min(m['n'] for m in maps)}–{max(m['n'] for m in maps)} cities.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_directory", type=Path, help="Path to EoH-S/datasets/tsp")
    prepare(parser.parse_args().source_directory)
