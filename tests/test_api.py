import os
import sys
import types
import unittest
import importlib.util

# Setup mock flask environment if flask is not installed locally
if 'flask' not in sys.modules:
    flask_mod = types.ModuleType('flask')

    class MockFlask:
        def __init__(self, name):
            self.config = {}
            self.routes = {}
            self.errorhandlers = {}

        def errorhandler(self, code):
            def decorator(f):
                self.errorhandlers[code] = f
                return f
            return decorator

        def route(self, rule, methods=None):
            def decorator(f):
                self.routes[rule] = f
                return f
            return decorator

    class MockRequest:
        def __init__(self):
            self.files = {}
            self.args = {}

    flask_mod.Flask = MockFlask
    flask_mod.request = MockRequest()

    def jsonify(data):
        return data

    flask_mod.jsonify = jsonify
    sys.modules['flask'] = flask_mod

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
api_dir = os.path.join(project_root, "api")
if project_root not in sys.path:
    sys.path.insert(0, project_root)
if api_dir not in sys.path:
    sys.path.insert(0, api_dir)

spec = importlib.util.spec_from_file_location('index', os.path.join(api_dir, 'index.py'))
index_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(index_mod)
import flask


class MockFile:
    def __init__(self, filename, content_bytes):
        self.filename = filename
        self.content_bytes = content_bytes

    def read(self):
        return self.content_bytes


class TestEcoGenAPI(unittest.TestCase):
    """Integration test suite for EcoGen Diagnostics API endpoints."""

    def setUp(self):
        flask.request.files = {}
        flask.request.args = {}

    def test_health_endpoint(self):
        """Verify GET /api/health returns 200 with service confirmation."""
        res, code = index_mod.health()
        self.assertEqual(code, 200)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("service"), "EcoGen Diagnostics")

    def test_rewritten_path_routing(self):
        """Verify Vercel rewritten ?path= routes health, upload, 405, and 404 accurately."""
        flask.request.args = {"path": "health"}
        res, code = index_mod.health()
        self.assertEqual(code, 200)
        self.assertTrue(res.get("ok"))

        flask.request.args = {"path": "upload"}
        res, code = index_mod.health()
        self.assertEqual(code, 405)

        flask.request.args = {"path": "health"}
        res, code = index_mod.upload()
        self.assertEqual(code, 405)

        flask.request.args = {"path": "nonexistent"}
        res, code = index_mod.health()
        self.assertEqual(code, 404)

        flask.request.args = {"path": "nonexistent"}
        res, code = index_mod.upload()
        self.assertEqual(code, 404)

    def test_upload_missing_file_field(self):
        """Verify POST /api/upload returns 400 when 'file' is not in request.files."""
        flask.request.files = {}
        res, code = index_mod.upload()
        self.assertEqual(code, 400)
        self.assertIn("No file uploaded", res["error"])

    def test_upload_invalid_extension(self):
        """Verify POST /api/upload returns 400 when file is not .csv."""
        flask.request.files = {
            "file": MockFile("genotypes.txt", b"some,text,data")
        }
        res, code = index_mod.upload()
        self.assertEqual(code, 400)
        self.assertIn("Only .csv files are supported", res["error"])

    def test_upload_empty_file(self):
        """Verify POST /api/upload returns 400 when file is 0 bytes."""
        flask.request.files = {
            "file": MockFile("empty.csv", b"")
        }
        res, code = index_mod.upload()
        self.assertEqual(code, 400)
        self.assertIn("empty", res["error"].lower())

    def test_upload_oversized_file(self):
        """Verify POST /api/upload returns 413 when file exceeds 4 MB."""
        oversized_bytes = b"A" * (4 * 1024 * 1024 + 10)
        flask.request.files = {
            "file": MockFile("large.csv", oversized_bytes)
        }
        res, code = index_mod.upload()
        self.assertEqual(code, 413)
        self.assertIn("exceeds the 4 MB limit", res["error"])

    def test_upload_duplicate_locus_columns(self):
        """Verify POST /api/upload rejects duplicate locus columns with 400."""
        csv_content = (
            b"Individual_ID,Locus1_A1,Locus1_A2,Locus1_A1,Locus1_A2\n"
            b"Ind_1,100,102,100,100\n"
        )
        flask.request.files = {
            "file": MockFile("dup.csv", csv_content)
        }
        res, code = index_mod.upload()
        self.assertEqual(code, 400)
        self.assertIn("duplicate column", res["error"].lower())

    def test_upload_utf8_bom_csv(self):
        """Verify POST /api/upload strips UTF-8 BOM when Locus1_A1 is the first column."""
        csv_content = "\ufeffLocus1_A1,Locus1_A2\n142,150\n142,142\n".encode("utf-8")
        flask.request.files = {
            "file": MockFile("bom.csv", csv_content)
        }
        res, code = index_mod.upload()
        self.assertEqual(code, 200)
        self.assertEqual(res["summary"]["sample_count"], 2)
        self.assertEqual(res["summary"]["locus_count"], 1)

    def test_upload_invalid_utf8_bytes(self):
        """Verify POST /api/upload rejects non-UTF-8 files with a clear 400 error."""
        flask.request.files = {
            "file": MockFile("latin1.csv", b"Locus1_A1,Locus1_A2\n\xff\xfe,150\n")
        }
        res, code = index_mod.upload()
        self.assertEqual(code, 400)
        self.assertIn("utf-8", res["error"].lower())

    def test_upload_valid_csv(self):
        """Verify POST /api/upload successfully processes valid CSV data."""
        csv_content = (
            b"Individual_ID,Locus1_A1,Locus1_A2,Locus2_A1,Locus2_A2\n"
            b"Ind_1,142,150,100,100\n"
            b"Ind_2,142,142,100,104\n"
            b"Ind_3,150,150,104,104\n"
        )
        flask.request.files = {
            "file": MockFile("population.csv", csv_content)
        }
        res, code = index_mod.upload()
        self.assertEqual(code, 200)
        self.assertIn("status", res)
        self.assertIn("summary", res)
        self.assertEqual(res["summary"]["sample_count"], 3)
        self.assertEqual(res["summary"]["locus_count"], 2)


if __name__ == "__main__":
    unittest.main()
