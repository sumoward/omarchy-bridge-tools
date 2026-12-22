
"""Duplicate bridge scoring."""
SUITS={"C":20,"D":20,"H":30,"S":30,"NT":None}
def duplicate_score(level,suit,doubled=0,vulnerable=False,tricks=None,result=0):
    """Return score for declaring side. doubled 0/1/2. result = tricks over(+) / under(-) contract; or tricks taken."""
    suit="NT" if suit.upper() in ("N","NT") else suit.upper()
    if not 1<=level<=7: raise ValueError("level 1-7")
    if suit not in SUITS: raise ValueError("suit C D H S NT")
    if doubled not in (0,1,2): raise ValueError("doubled 0,1,2")
    if result is None:
        if tricks is None: raise ValueError("tricks or result required")
        result=tricks-(6+level)
    if result<0:
        under=-result
        if doubled==0:
            return -under*(100 if vulnerable else 50)
        # doubled penalties cumulative
        if vulnerable:
            pen=[200,500,800]
            total=pen[min(under,3)-1]+max(0,under-3)*300
        else:
            pen=[100,300,500,800]
            total=pen[min(under,4)-1]+max(0,under-4)*300
        return -total*(2 if doubled==2 else 1)
    # trick score
    if suit=="NT":
        base=40+30*(level-1)
    else:
        base=SUITS[suit]*level
    mult=[1,2,4][doubled]
    trick=base*mult
    score=trick
    if trick>=100:
        score+=500 if vulnerable else 300
    else:
        score+=50
    if level==6: score+=750 if vulnerable else 500
    if level==7: score+=1500 if vulnerable else 1000
    if doubled==1: score+=50
    if doubled==2: score+=100
    # overtricks
    if result>0:
        if doubled==0:
            per=30 if suit in ("H","S","NT") else 20
            score+=result*per
        elif doubled==1:
            score+=result*(200 if vulnerable else 100)
        else:
            score+=result*(400 if vulnerable else 200)
    return score
IMP_TABLE=[(0,0),(20,1),(50,2),(90,3),(130,4),(170,5),(220,6),(270,7),(320,8),(370,9),(430,10),(500,11),(600,12),(750,13),(900,14),(1100,15),(1300,16),(1500,17),(1750,18),(2000,19),(2250,20),(2500,21),(3000,22),(3500,23),(4000,24)]
def imps(diff):
    sign=1 if diff>=0 else -1; d=abs(diff); val=24
    for lo,v in IMP_TABLE:
        if d>=lo: val=v
    # thresholds are lower bounds approx standard: refine boundaries
    bounds=[0,20,50,90,130,170,220,270,320,370,430,500,600,750,900,1100,1300,1500,1750,2000,2250,2500,3000,3500,4000]
    val=sum(1 for b in bounds[1:] if d>=b)
    return sign*val
def matchpoints(scores):
    """scores list NS scores; return list (mp, percent) top=2*(n-1)"""
    n=len(scores); out=[]
    for s in scores:
        mp=sum(2 if s>o else 1 if s==o else 0 for o in scores if o is not s or True)-1  # subtract self tie
        # above counts self as 1; correct:
        out.append((mp, round(100*mp/(2*(n-1)),1) if n>1 else 100.0))
    return out
