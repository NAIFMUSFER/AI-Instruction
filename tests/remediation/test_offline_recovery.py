"""Self-contained two-bucket restore rehearsal. No database or cloud access."""
import hashlib
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import offline_recovery as R


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "synthetic"
        self.copy = self.folder / "sealed"
        self.restored = self.folder / "restored"
        self.root.mkdir()
        (self.root / "database.dump").write_bytes(b"synthetic database fixture")
        self.meta = {"sources": [], "objects": []}
        for legacy in [False, True]:
            project, src = str(uuid.uuid4()), str(uuid.uuid4())
            image, preview = b"fake input", b"fake preview"
            stored = src if legacy else str(uuid.UUID(hex=sha(image)[:32]))
            self.put(f"{R.PLANS}/{project}/{stored}/original", image)
            self.put(f"{R.PLANS}/{project}/{src}/preview", preview)
            self.meta["sources"].append(dict(project=project, source=src, original=sha(image), preview=sha(preview)))
        base = f"{R.DESIGNS}/{project}/{uuid.uuid4()}/"
        content = b"synthetic model"
        entry = dict(file_id="file_abcdefgh", filename="test.glb", media_type="model/gltf-binary",
                     size=len(content), sha256=sha(content))
        self.put(base + entry["file_id"], content)
        self.put(base + "manifest.json", json.dumps([entry]).encode())
        self.save()

    def put(self, name, content):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        self.meta["objects"].append(name)

    def save(self):
        (self.root / "inventory.json").write_text(json.dumps(self.meta))

    def test_recover_both_buckets_and_old_originals(self):
        checksum, n = R.stage(self.root, self.copy)
        self.assertEqual(n, 6)
        self.assertEqual(R.stage(self.copy, self.restored, checksum), (checksum, n))
        self.assertEqual(R.inventory(self.root), R.inventory(self.restored))
        self.assertEqual(self.restored.stat().st_mode & 0o777, 0o700)
        with self.assertRaises(ValueError):
            R.stage(self.copy, self.restored, checksum)

    def test_hidden_recovery_files_included_without_exposing_them_in_delivery(self):
        base = self.meta["objects"][-1].rsplit("/", 1)[0]
        for extra in R.PRIVATE:
            self.put(base + "/" + extra, b"private synthetic")
        self.save()
        checksum, count = R.stage(self.root, self.copy)
        self.assertEqual(count, 8)
        (self.copy / base / "file_answerasreceived").write_bytes(b"different")
        with self.assertRaises(ValueError):
            R.stage(self.copy, self.restored, checksum)

    def test_database_drift(self):
        checksum, _ = R.stage(self.root, self.copy)
        (self.copy / "database.dump").write_bytes(b"unrelated")
        with self.assertRaises(ValueError):
            R.stage(self.copy, self.restored, checksum)
        self.assertFalse(self.restored.exists())

    def test_wrong_file_and_missing_source(self):
        path = self.root / self.meta["objects"][1]
        path.write_bytes(b"different")
        with self.assertRaises(ValueError):
            R.stage(self.root, self.copy)
        path.unlink()
        self.meta["objects"].pop(1)
        self.save()
        with self.assertRaises(ValueError):
            R.stage(self.root, self.copy)

    def test_delivery_must_match_manifest(self):
        (self.root / self.meta["objects"][-2]).write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            R.stage(self.root, self.copy)

    def test_shared_and_legacy_originals_must_both_match(self):
        row = self.meta["sources"][0]
        duplicate = f"{R.PLANS}/{row['project']}/{row['source']}/original"
        self.put(duplicate, b"fake input")
        self.save()
        self.assertEqual(R.stage(self.root, self.copy)[1], 7)
        (self.root / duplicate).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            R.inventory(self.root)

    def test_incomplete_delivery_descriptor_is_not_restorable(self):
        path = self.root / self.meta["objects"][-1]
        entry = json.loads(path.read_text())[0]
        for change in [dict(filename=""), dict(media_type=None), dict(size=-1), dict(size=41943041)]:
            path.write_text(json.dumps([dict(entry, **change)]))
            with self.assertRaises(ValueError):
                R.inventory(self.root)

    def test_unlisted_files_and_links(self):
        rogue = self.root / "other"
        rogue.write_bytes(b"other")
        with self.assertRaises(ValueError):
            R.stage(self.root, self.copy)
        rogue.unlink()
        rogue.symlink_to(self.root / "database.dump")
        with self.assertRaises(ValueError):
            R.stage(self.root, self.copy)

    def test_no_traversal_or_nested_destination(self):
        with self.assertRaises(ValueError):
            R.stage(self.root, self.root / "output")
        self.meta["objects"].append("../other")
        self.save()
        with self.assertRaises(ValueError):
            R.stage(self.root, self.copy)

    def test_interrupted_copy_leaves_no_recovery_folder(self):
        with patch.object(R.shutil, "copyfileobj", side_effect=OSError):
            with self.assertRaises(OSError):
                R.stage(self.root, self.copy)
        self.assertFalse(self.copy.exists())


if __name__ == "__main__":
    unittest.main()
