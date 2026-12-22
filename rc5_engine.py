"""Independent RC5 models. The final markets share the same score distribution."""
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import gammaln, xlogy, softmax
from scipy.stats import poisson, nbinom
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.preprocessing import StandardScaler

SIGN = ("1","X","2")
HT = [a+"/"+b for a in SIGN for b in SIGN]
LINES = ("8.5","9.5","10.5")
GOALS = ("1.5","2.5","3.5")
EPS = 1e-12
S = np.arange(15)
I,J = S[:,None],S[None,:]
OUT = np.where(I>J,0,np.where(I==J,1,2))
LOW = I+J<=1


def loss(p,y):
    return -np.log(np.maximum(EPS,p[np.arange(len(y)),y])).mean()


def binary(p):
    return np.column_stack([1-p,p])


def norm(p,axis=-1):
    return p/p.sum(axis=axis,keepdims=True)


def outcomes(h,a):
    return np.where(h>a,0,np.where(h==a,1,2))


def glm(x,y):
    return PoissonRegressor(alpha=.24,max_iter=250,tol=1e-6).fit(x,y)


def logit(x,y):
    return LogisticRegression(C=.005,max_iter=350,tol=1e-6).fit(x,y)


def rates(model,x):
    return np.clip(model.predict(x),.08,3.8)


def pmf(mu):
    v = mu[:,None]
    return norm(np.exp(xlogy(S,v)-v-gammaln(S+1)))


def independent(h,a):
    return pmf(h)[:,:,None]*pmf(a)[:,None,:]


def dc(base,h,a,rho):
    p = base.copy()
    p[:,0,0] *= 1-h*a*rho
    p[:,0,1] *= 1+h*rho
    p[:,1,0] *= 1+a*rho
    p[:,1,1] *= 1-rho
    if np.any(p<0):
        raise ValueError("Invalid DC factor")
    return norm(p,(1,2))


def learn_rho(h,a,home,away):
    term = np.select([(home==0)&(away==0),(home==0)&(away==1),
                      (home==1)&(away==0),(home==1)&(away==1)],[-h*a,h,a,-1],default=0)
    return float(minimize_scalar(lambda r:-np.log1p(term*r).mean(),bounds=(-.20,.06),method="bounded").x)


def ft(grid):
    return np.column_stack([grid[:,OUT==k].sum(axis=1) for k in range(3)])


def tilt(p,mask,target,weight):
    old = p[:,mask].sum(axis=1)
    q = old*(1-weight)+weight*np.clip(target,EPS,1-EPS)
    return p*np.where(mask,(q/old)[:,None,None],((1-q)/(1-old))[:,None,None])


def extend(x,state):
    return np.column_stack([x,state==0,state==2])


def joint(first,second):
    """Integrate over HT goal differences, conditioning second half on 1/X/2."""
    # For each possible HT margin d, map 2H goal difference to FT result.
    out = np.zeros((len(first),3,3))
    for delta in range(-14,15):
        k = 0 if delta>0 else 2 if delta<0 else 1
        mass = first[:,I-J==delta].sum(axis=1)
        diff = I-J+delta
        for a,mask in enumerate((diff>0,diff==0,diff<0)):
            out[:,k,a] += mass*second[k][:,mask].sum(axis=1)
    return out


def reconcile(j,probs):
    return (norm(np.maximum(j,1e-18),1)*probs[:,None,:]).reshape(-1,9)


def corner_over(mean,alpha):
    mu = mean[:,None]
    line = np.array([8,9,10])
    r = 1/np.maximum(alpha[:,None],1e-6)
    return np.where(alpha[:,None]<1e-6,poisson.sf(line,mu),nbinom.sf(line,r,r/(r+mu)))


def validate(q):
    for name,v in q.items():
        if not np.isfinite(v).all() or np.any(v<0) or not np.allclose(v.sum(1),1,atol=1e-8,rtol=0):
            raise ValueError(name)
    if not np.allclose(q["HTFT"].reshape(-1,3,3).sum(1),q["1X2"],atol=1e-8,rtol=0):
        raise ValueError("HTFT inconsistent")
    for family,lines in (("OU ",GOALS),("CORNER ",LINES)):
        if any(np.any(q[family+a][:,1]+EPS<q[family+b][:,1]) for a,b in zip(lines,lines[1:])):
            raise ValueError("Threshold order")
    if np.any(q["BTTS"][:,1]>q["OU 1.5"][:,1]+EPS):
        raise ValueError("Impossible BTTS")


def markets(p,j,co):
    q = {"1X2":ft(p),"HTFT":j,"BTTS":binary(p[:,(I>0)&(J>0)].sum(1))}
    for line in GOALS:
        q["OU "+line] = binary(p[:,I+J>float(line)].sum(1))
    for i,line in enumerate(LINES):
        q["CORNER "+line] = binary(co[:,i])
    validate(q)
    return q


def actual(y):
    h,a,b,c,u,v = y.T
    m = outcomes(h,a)
    return {"1X2":m,"HTFT":3*outcomes(b,c)+m,"BTTS":((h>0)&(a>0)).astype(int),
            **{"OU "+k:(h+a>float(k)).astype(int) for k in GOALS},
            **{"CORNER "+k:(u+v>float(k)).astype(int) for k in LINES}}


class Engine:
    def fit(self,x,y):
        self.scaler = StandardScaler().fit(x)
        x = self.scaler.transform(x)
        h,a,b,c,u,v = y.T
        state = outcomes(b,c)
        self.full = [glm(x,z) for z in (h,a)]
        self.first = [glm(x,z) for z in (b,c)]
        self.second = [glm(extend(x,state),z) for z in (h-b,a-c)]
        self.draw = logit(x,(h==a).astype(int))
        self.low = logit(x,(h+a<=1).astype(int))
        self.nine = logit(x,3*state+outcomes(h,a))
        if list(self.nine.classes_)!=list(range(9)):
            raise ValueError("Missing HTFT classes")
        self.corners = glm(x,u+v)
        self.rho = learn_rho(*(rates(m,x) for m in self.full),h,a)
        return self

    def raw(self,x,disp):
        x = self.scaler.transform(x)
        h,a = (rates(m,x) for m in self.full)
        base = independent(h,a)
        adjusted = dc(base,h,a,self.rho)
        first = independent(*(rates(m,x) for m in self.first))
        second = [independent(*(rates(m,extend(x,np.full(len(x),s))) for m in self.second)) for s in range(3)]
        j = joint(first,second)
        # Independent-increments reference with a fixed 45% first-half share.
        rem = independent(.55*h,.55*a)
        j0 = joint(independent(.45*h,.45*a),[rem]*3)
        mu = np.clip(self.corners.predict(x),2,20)
        return dict(base=base,dc=adjusted,low=self.low.predict_proba(x)[:,1],
                    draw=self.draw.predict_proba(x)[:,1],conditional=j,simple=j0,
                    nine=self.nine.predict_proba(x).reshape(-1,3,3),
                    corner0=corner_over(mu,np.zeros_like(disp)),corner=corner_over(mu,disp))

    @staticmethod
    def goal_grid(r,wlow,wdraw):
        p = tilt(r["dc"],LOW,r["low"],wlow)
        return tilt(p,OUT==1,r["draw"],wdraw)

    @staticmethod
    def htft(r,probs,w,temp):
        v = (1-w)*r["conditional"]+w*r["nine"]
        return reconcile(softmax(np.log(np.maximum(v,EPS))/temp,axis=1),probs)

    def tune(self,r,y):
        actuals = actual(y)
        h,a,b,c,u,v = y.T
        weights = (0.,.25,.5,.75,1.)
        def score(i,j):
            p = self.goal_grid(r,i,j)
            return (loss(ft(p),actuals["1X2"])+loss(binary(p[:,LOW].sum(1)),(h+a<=1).astype(int))
                    +loss(binary(p[:,OUT==1].sum(1)),(h==a).astype(int)))
        _,wl,wd = min((score(i,j),i,j) for i in weights for j in weights)
        probs = ft(self.goal_grid(r,wl,wd))
        _,wh,t = min((loss(self.htft(r,probs,i,t),actuals["HTFT"]),i,t)
                     for i in weights for t in (.85,1.,1.15,1.3))
        def cost(w):
            co = (1-w)*r["corner0"]+w*r["corner"]
            return sum(loss(binary(co[:,i]),actuals["CORNER "+k]) for i,k in enumerate(LINES))
        self.params = dict(rho=self.rho,low=wl,draw=wd,nine=wh,temperature=t,variance=min(weights,key=cost))
        return self.params

    def predict(self,r):
        w = self.params
        p = self.goal_grid(r,w["low"],w["draw"])
        co = r["corner0"]*(1-w["variance"])+r["corner"]*w["variance"]
        return markets(p,self.htft(r,ft(p),w["nine"],w["temperature"]),co)


def variants(engine,r):
    base = r["base"]
    anchor = markets(base,reconcile(r["simple"],ft(base)),r["corner0"])
    full = engine.predict(r)
    def extra(q):
        return dict(q,draw=binary(q["1X2"][:,1]),low=q["OU 1.5"][:,::-1])
    return {"Poisson":extra(anchor),"RC5":extra(full),
            "Dixon-Coles":{"1X2":ft(r["dc"]),"draw":binary(ft(r["dc"])[:,1]),
                          "low":binary(r["dc"][:,LOW].sum(1))},
            "Logistic":{"draw":binary(r["draw"]),"low":binary(r["low"])},
            "Conditional":{"HTFT":r["conditional"].reshape(-1,9)},
            "Nine":{"HTFT":r["nine"].reshape(-1,9)},
            "Team NB":{"CORNER "+k:binary(r["corner"][:,i]) for i,k in enumerate(LINES)}}
