"""Exploratory probability-level rare outcome classifiers, never used live."""
import sys,json,zipfile
import numpy as np,pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score,log_loss
from pathlib import Path

def run(path):
    d=pd.read_csv(zipfile.ZipFile(path).open('predictions.csv')); out=[]
    for market,labels in [('1X2',{1:'X'}),('HTFT',{1:'1/X',7:'2/X',2:'1/2',6:'2/1'})]:
        z=d[d.market==market]; keys=['league','date','home','away','season','actual']; w=z.pivot(index=keys,columns='model',values='probabilities').reset_index(); p=np.stack(w.Integrated.map(json.loads)); x=np.concatenate([np.log(np.maximum(np.stack(w[c].map(json.loads)),1e-12)) for c in ['Integrated','Reference','Refit base','Selected classifier']],axis=1); days=sorted(w.loc[w.season==2526,'date'].unique()); cut=days[len(days)//2]; fit=(w.season==2526)&(w.date<cut); tune=(w.season==2526)&(w.date>=cut); test=w.season==2627
        for j,label in labels.items():
            y=(w.actual==j).astype(int).to_numpy(); m=LogisticRegression(C=.1,max_iter=500).fit(x[fit],y[fit]); q=m.predict_proba(x)[:,1]; chosen='Binary logistic' if log_loss(y[tune],q[tune])<log_loss(y[tune],p[tune,j]) else 'Raw';
            for name,v in [('Raw',p[:,j]),('Binary logistic',q)]:
                yy=y[test]; vv=v[test]; top=np.argsort(-vv,kind='stable')[:len(yy)//10];out.append(dict(market=market,outcome=label,model=name,selected_on_tune=chosen,n=len(yy),positives=int(yy.sum()),log_loss=log_loss(yy,vv),average_precision=average_precision_score(yy,vv),top_n=len(top),top_hits=int(yy[top].sum()),cut=cut))
    pd.DataFrame(out).to_csv('rc1-rare-research.csv',index=False)
if __name__=='__main__':run(sys.argv[1])
