"""Piyasa oranlarina dayali tahmin. Gecmis maclardaki (skor + acilis oranlari) iliskiyi ogrenir,
yaklasan maclarin acilis oranlarindan olasilik uretir. Gerekli: pandas, numpy, scikit-learn."""
import glob, os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression

TR = ZoneInfo("Europe/Istanbul"); UK = ZoneInfo("Europe/London")
COMBOS = ["1/1", "1/X", "1/2", "X/1", "X/X", "X/2", "2/1", "2/X", "2/2"]
ODDS = ["AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5"]
lg = lambda p: np.log(p / (1 - p))


def feats(d):
    s = 1 / d["Avg>2.5"] + 1 / d["Avg<2.5"]; pov = (1 / d["Avg>2.5"]) / s
    t = 1 / d.AvgH + 1 / d.AvgD + 1 / d.AvgA
    p1, pX, p2 = (1 / d.AvgH) / t, (1 / d.AvgD) / t, (1 / d.AvgA) / t
    F = pd.DataFrame({"lov": lg(pov), "l1": lg(p1), "l2": lg(p2)}, index=d.index)
    return F, pov, p1, pX, p2


def load_history(data_dir, code):
    dfs = []
    for f in sorted(glob.glob(os.path.join(data_dir, code + "_*.csv"))):
        d = pd.read_csv(f, encoding="utf-8-sig").copy(); d["season"] = f[-8:-4]
        for c in ["FTHG", "HTHG", "FTAG", "HTAG"] + ODDS:
            if c not in d.columns:
                d[c] = np.nan  # o sezonda bu sutun yoksa maclar egitimden dusulur
        dfs.append(d)
    if not dfs:
        return None
    df = pd.concat(dfs, ignore_index=True)
    df = df[df.FTHG.notna() & df.HTHG.notna()].dropna(subset=ODDS).copy()
    df["date"] = pd.to_datetime(df.Date, dayfirst=True)
    return df.sort_values("date").reset_index(drop=True)


def _sym(a, b):
    return np.where(a > b, "1", np.where(a == b, "X", "2"))


def targets(df):
    htft = pd.Series(_sym(df.HTHG.values, df.HTAG.values) + "/" + _sym(df.FTHG.values, df.FTAG.values), index=df.index)
    ht = pd.Series(_sym(df.HTHG.values, df.HTAG.values), index=df.index)
    ms = pd.Series(_sym(df.FTHG.values, df.FTAG.values), index=df.index)
    kg = ((df.FTHG > 0) & (df.FTAG > 0)).astype(int)
    return htft, ht, ms, kg


class Model:
    def __init__(self, df):
        F, pov, *_ = feats(df); htft, ht, ms, kg = targets(df)
        self.m_htft = LogisticRegression(C=1.0, max_iter=3000).fit(F, htft)
        self.m_ht = LogisticRegression(C=1.0, max_iter=3000).fit(F, ht)
        self.m_kg = LogisticRegression(C=10, max_iter=3000).fit(F, kg)

    def predict(self, fx):
        F, pov, p1, pX, p2 = feats(fx)
        out = []
        ph, pi, pk = self.m_htft.predict_proba(F), self.m_ht.predict_proba(F), self.m_kg.predict_proba(F)[:, 1]
        for i in range(len(fx)):
            out.append({
                "htft": {c: 0.0 for c in COMBOS} | dict(zip(self.m_htft.classes_, ph[i])),
                "ht": dict(zip(self.m_ht.classes_, pi[i])),
                "ms": {"1": float(p1.iloc[i]), "X": float(pX.iloc[i]), "2": float(p2.iloc[i])},
                "ou25": {"ust": float(pov.iloc[i]), "alt": float(1 - pov.iloc[i])},
                "btts": {"var": float(pk[i]), "yok": float(1 - pk[i])},
                "xg": None})
        return out


def backtest(df):
    """Her sezonu, yalnizca oncesindeki sezonlarla egitilmis modelle tahmin eder. Taban: lig sikligi."""
    F, pov, p1, pX, p2 = feats(df); htft, ht, ms, kg = targets(df)
    seasons = sorted(df.season.unique()); a = []; b = []; ma = []; mb = []
    for s in seasons[1:]:
        tr = (df.season < s).values; te = (df.season == s).values
        if tr.sum() < 200 or te.sum() < 30:
            continue
        m = LogisticRegression(C=1.0, max_iter=3000).fit(F[tr], htft[tr]); P = m.predict_proba(F[te])
        idx = [list(m.classes_).index(c) for c in htft[te]]
        a.append(-np.log(np.clip(P[np.arange(te.sum()), idx], 1e-6, 1)))
        base = htft[tr].value_counts(normalize=True).reindex(m.classes_).fillna(1e-3)
        b.append(-np.log(np.clip(base.loc[htft[te]].values, 1e-6, 1)))
        pm = pd.DataFrame({"1": p1, "X": pX, "2": p2})[te]
        ma.append(-np.log(np.clip(pm.values[np.arange(te.sum()), ["1X2".index(c) for c in ms[te]]], 1e-6, 1)))
        bm = ms[tr].value_counts(normalize=True)
        mb.append(-np.log(np.clip(bm.reindex(ms[te]).fillna(1e-3).values, 1e-6, 1)))
    if not a:
        return None
    a, b, ma, mb = map(np.concatenate, (a, b, ma, mb))
    d = b - a; dm = mb - ma
    z = lambda x: x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    return {"n": len(a), "ll_htft": a.mean(), "ll_htft_base": b.mean(), "z_htft": z(d),
            "ll_ms": ma.mean(), "ll_ms_base": mb.mean(), "z_ms": z(dm)}


def badge(bt):
    if not bt or bt["n"] < 300:
        return "veri-az", "Test icin yeterli gecmis mac yok."
    zmin = min(bt["z_htft"], bt["z_ms"])
    if zmin >= 3:
        return "iyi", "Oran tabanli tahmin lig sikligini istatistiksel olarak net geciyor."
    if zmin >= 2:
        return "orta", "Oran tabanli tahmin lig sikligini geciyor ama fark orta duzeyde."
    return "zayif", "Oran tabanli tahmin lig sikligini net gecemiyor."


def upcoming(data_dir, code, days=7, today=None):
    p = os.path.join(data_dir, "fixtures.csv")
    if not os.path.exists(p):
        return pd.DataFrame(), "fixtures.csv yok"
    f = pd.read_csv(p, encoding="utf-8-sig")
    f = f[f.Div == code].copy()
    note = "fixtures.csv'de bu lig icin %d satir" % len(f)
    if f.empty:
        return f, note
    dts = []
    for _, r in f.iterrows():
        d = datetime.strptime(str(r.Date), "%d/%m/%Y")
        h, m = (str(r.Time).split(":") + ["0"])[:2] if ":" in str(r.Time) else ("0", "0")
        dts.append(d.replace(hour=int(h), minute=int(m), tzinfo=UK).astimezone(TR))
    f["dt"] = pd.Series(dts, index=f.index, dtype=object)
    t0 = (today or datetime.now(TR)).date(); t1 = t0 + timedelta(days=days)
    f = f[[t0 <= x.date() <= t1 for x in dts]]
    for c in ODDS:
        if c not in f.columns:
            f[c] = np.nan
    nodds = f[ODDS].isna().any(axis=1).sum()
    f = f.dropna(subset=ODDS)
    if nodds:
        note += "; oranlari eksik %d mac atlandi" % nodds
    return f.sort_values("dt").reset_index(drop=True), note
