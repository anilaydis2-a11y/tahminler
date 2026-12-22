"""V5 shadow experiment. Run from the repository root."""
import csv, json, math, html
from collections import defaultdict, deque
from datetime import datetime
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

TR = ZoneInfo('Europe/Istanbul')
OUT = Path('docs/v5')
MARKETS = ['1.5','2.5','3.5','KG','K8.5','K9.5','K10.5','MS','İY/MS']
SIDES = [['Alt','Üst']]*3 + [['Yok','Var']] + [['Alt','Üst']]*3 + [
    ['1','X','2'], [a+'/'+b for a in '1X2' for b in '1X2']]
BASE = [.80,.65,.70,.65,.70,.65,.65,.70,.70]
DEFAULT = np.array([1.35,1.35,5,5,1.35,.5])
NEIGHBORS = 150


def odds(row):
    # Use only non-closing quotes, de-vig each market separately.
    for prefix in ['Avg','B365']:
        try:
            values = np.array([float(row[prefix+k]) for k in ('H','D','A','>2.5','<2.5')])
            if not np.isfinite(values).all() or min(values)<=1:
                continue
            p = 1/values
            return np.r_[p[:3]/p[:3].sum(),p[3]/p[3:].sum()]
        except (KeyError,ValueError,TypeError):
            pass


def read(path):
    with path.open(encoding='utf-8-sig',errors='replace') as f:
        for r in csv.DictReader(f):
            try:
                d = datetime.strptime(r['Date'],'%d/%m/%Y').date().isoformat()
                yield (d,r['Div'],r['HomeTeam'],r['AwayTeam']), r
            except (ValueError,KeyError,TypeError):
                continue


def result(h,a):
