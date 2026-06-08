"""Bootstrap tests."""
import os
import tempfile
import unittest
from unittest.mock import patch

import bootstrap


class TestBootstrap(unittest.TestCase):
    def test_ensure_creates_from_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample_dir = os.path.join(tmp, "examples")
            data_dir = os.path.join(tmp, "data")
            os.makedirs(sample_dir)
            os.makedirs(data_dir)
            sample_path = os.path.join(sample_dir, "sample_memories.json")
            with open(sample_path, "w", encoding="utf-8") as fp:
                fp.write("[]")

            target = os.path.join(data_dir, "memories.json")
            with patch.object(bootstrap, "project_root", return_value=tmp):
                with patch.object(bootstrap, "get_memories_path", return_value=target):
                    path = bootstrap.ensure_memories_file()
            self.assertEqual(path, target)
            self.assertTrue(os.path.isfile(target))


if __name__ == "__main__":
    unittest.main()
