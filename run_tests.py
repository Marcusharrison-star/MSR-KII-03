#!/usr/bin/env python3
"""Test runner for EcoGen Diagnostics."""
import importlib.util
import os
import sys
import unittest

if __name__ == "__main__":
    current_dir = os.path.dirname(os.path.abspath(__file__))
    tests_dir = os.path.join(current_dir, "tests")

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    missing_files = []

    for test_file in ["test_analysis.py", "test_api.py"]:
        test_path = os.path.join(tests_dir, test_file)
        if not os.path.exists(test_path):
            missing_files.append(test_path)
            continue
        spec = importlib.util.spec_from_file_location(test_file[:-3], test_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        suite.addTests(loader.loadTestsFromModule(mod))

    if missing_files:
        for path in missing_files:
            print(f"ERROR: Missing expected test file: {path}", file=sys.stderr)
        sys.exit(1)

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if result.testsRun == 0:
        print("ERROR: No tests were executed.", file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if result.wasSuccessful() else 1)
