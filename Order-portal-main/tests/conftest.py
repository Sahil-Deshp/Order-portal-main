"""
Pytest configuration file for test suite
Ensures complete isolation from production database and files
"""

import pytest
import os
import shutil


def pytest_configure(config):
    """
    Called before test run starts
    Set up test environment
    """
    print("\n" + "="*60)
    print("Starting Test Suite - Order Portal API")
    print("="*60)
    print("⚠️  Using isolated test database: test_suite.db")
    print("⚠️  Using isolated uploads directory: test_uploads/")
    print("⚠️  Your main test.db and uploads/ will NOT be affected")
    print("="*60 + "\n")


def pytest_unconfigure(config):
    """
    Called after all tests finish
    Clean up test artifacts
    """
    print("\n" + "="*60)
    print("Test Suite Completed - Cleaning Up")
    print("="*60)
    
    # Clean up test database
    if os.path.exists("test_suite.db"):
        try:
            os.remove("test_suite.db")
            print("✓ Removed test database: test_suite.db")
        except Exception as e:
            print(f"⚠️  Could not remove test_suite.db: {e}")
    
    # Clean up test uploads directory
    if os.path.exists("test_uploads"):
        try:
            shutil.rmtree("test_uploads")
            print("✓ Removed test uploads: test_uploads/")
        except Exception as e:
            print(f"⚠️  Could not remove test_uploads: {e}")
    
    # Clean up any .pyc files or __pycache__
    if os.path.exists("__pycache__"):
        try:
            shutil.rmtree("__pycache__")
            print("✓ Removed cache files")
        except:
            pass
    
    print("="*60 + "\n")


@pytest.fixture(scope="session")
def verify_isolation():
    """
    Verify that we're not using the production database
    """
    assert not os.path.exists("test.db") or os.path.getmtime("test.db") < os.path.getmtime(__file__), \
        "Test suite should not modify test.db"
    
    # Ensure test database is separate
    assert "test_suite.db" in open("test_main.py").read(), \
        "Test suite must use separate database"


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """
    Make test results available to fixtures
    """
    outcome = yield
    rep = outcome.get_result()
    setattr(item, "rep_" + rep.when, rep)