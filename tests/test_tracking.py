"""Run with python -m unittest discover -s tests -p test_tracking.py."""
import unittest
import tempfile
import importlib.util


@unittest.skipUnless(importlib.util.find_spec("mlflow"), "Install requirements-tracking.txt")
class TrackingTest(unittest.TestCase):
    def test_registry_roundtrip(self):
        import mlflow
        import numpy as np
        from track_models import setup, register
        from src.ipl_predictor.compare import FAMILIES, NAMES, train
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            setup(tmp, "Synthetic registry check")
            rng = np.random.default_rng(42)
            x = rng.normal(size=(180,len(NAMES)))
            y = (x[:,4] > 0).astype(int)
            for name in FAMILIES:
                cfg = (name,1,"team")
                with mlflow.start_run(run_name="synthetic-"+name):
                    register(cfg, (train(cfg,x,y), x[:10]), "Smoke")
                version = mlflow.MlflowClient().get_model_version("Smoke-"+name, "1")
                self.assertEqual(version.status, "READY")
