"""Baseline in-game win probability (home team) = the 'fair price' yardstick.

P(home wins) = sigmoid( b0 + b1 * margin/sqrt((secs_left+30)/60) + b2 * pre_logit * min(secs_left/2880, 1) )

 - margin = home - away points. Dividing by sqrt(minutes left) follows the random-walk logic:
   a lead matters more the less time there is for it to be overturned.
 - pre_logit = logit of the PRE-GAME home win probability (from Elo here; from the opening market
   price if you have it). Its weight fades as the game goes on, since the score absorbs the information.
It deliberately knows nothing about lineups, fouls or who is on the floor: that is the stated limitation.
"""
import json
import numpy as np
from sklearn.linear_model import LogisticRegression


def features(margin, secs_left, pre_logit):
    margin, secs_left, pre_logit = map(np.asarray, (margin, secs_left, pre_logit))
    x1 = margin / np.sqrt((np.maximum(secs_left, 0) + 30) / 60.0)
    x2 = pre_logit * np.clip(secs_left / 2880.0, 0, 1)
    return np.column_stack([x1, x2])


def fit(df):
    m = LogisticRegression(penalty=None, max_iter=2000)  # no C: works across sklearn versions
    m.fit(features(df.margin, df.secs_left, df.pre_logit), df.home_win)
    return dict(b0=float(m.intercept_[0]), b1=float(m.coef_[0][0]), b2=float(m.coef_[0][1]))


def predict(params, margin, secs_left, pre_logit):
    X = features(margin, secs_left, pre_logit)
    z = params["b0"] + params["b1"] * X[:, 0] + params["b2"] * X[:, 1]
    return 1 / (1 + np.exp(-z))


def save(params, path):
    json.dump(params, open(path, "w"), indent=1)


def load(path):
    return json.load(open(path))
