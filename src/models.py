"""Model classes, kept in their own module so the saved final_model.pkl loads from any script."""
import numpy as np
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import config as C

class ProvinceMean(BaseEstimator, RegressorMixin):
    """B0: mean wealth of the training clusters in the same province and urban/rural stratum."""
    def fit(self, X, y):
        d = X[["province", "is_urban"]].assign(y=y)
        self.cell_ = d.groupby(["province", "is_urban"])["y"].mean()
        self.prov_ = d.groupby("province")["y"].mean()
        self.all_ = float(np.mean(y))
        return self

    def predict(self, X):
        out = []
        for p, u in zip(X["province"], X["is_urban"]):
            out.append(self.cell_.get((p, u), self.prov_.get(p, self.all_)))
        return np.array(out)


class Blend(BaseEstimator, RegressorMixin):
    """Average of ridge (good with many weak features) and gradient boosting (non-linear)."""
    def fit(self, X, y):
        self.ridge_ = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                    RidgeCV(alphas=np.logspace(-2, 4, 25))).fit(X, y)
        self.gbm_ = make_pipeline(SimpleImputer(strategy="median"), HistGradientBoostingRegressor(
            max_iter=400, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=10,
            l2_regularization=1.0, random_state=C.SEED)).fit(X, y)
        return self

    def predict(self, X):
        return 0.5 * self.ridge_.predict(X) + 0.5 * self.gbm_.predict(X)


def ridge():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         RidgeCV(alphas=np.logspace(-2, 4, 25)))


def gbm():
    return make_pipeline(SimpleImputer(strategy="median"), HistGradientBoostingRegressor(
        max_iter=400, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=10,
        l2_regularization=1.0, random_state=C.SEED))


