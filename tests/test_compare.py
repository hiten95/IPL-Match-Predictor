import importlib.util
import unittest


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("numpy","sklearn","xgboost")),
                     "Install requirements-ml.txt for training tests")
class ComparisonTests(unittest.TestCase):
    def test_relative_age_weights(self):
        import numpy as np
        from src.ipl_predictor.recency import weights
        w = weights([2015,2016,2021,2024,2026],2027)
        np.testing.assert_allclose(w/w[-1],[.2,.4,.7,.9,1])
        self.assertAlmostEqual(w.mean(),1)
        with self.assertRaises(ValueError):
            weights([2026,2027],2027)

    def test_folds_metrics_and_reversal(self):
        import numpy as np
        from src.ipl_predictor.compare import FAMILIES, folds, metrics, train, predict
        from src.ipl_predictor.cricket import NAMES
        years = np.array([2023,2024,2025,2026])
        earlier,current = next(folds(years,[2025]))
        self.assertEqual(years[earlier].tolist(),[2023,2024])
        self.assertEqual(years[current].tolist(),[2025])
        score = metrics(np.array([1,0]),[.5,.25])
        self.assertEqual(score["accuracy"],.75)
        self.assertEqual(score["ties"],1)
        x = np.random.default_rng(42).normal(size=(100,len(NAMES)))
        for family in FAMILIES:
            config = (family,0,"all")
            model = train(config,x,(x[:,0]>0).astype(int))
            p = predict(model,config,x)
            self.assertTrue(np.all((p>=0)&(p<=1)))
            np.testing.assert_allclose(p+predict(model,config,-x),1)
