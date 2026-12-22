import sys, unittest
sys.path.insert(0,"src")
from omarchy_bridge_tools.scoring import duplicate_score as s, imps, matchpoints
class T(unittest.TestCase):
 def test_known(self):
  cases=[((3,'NT'),{},400),((3,'NT'),{'vulnerable':True},600),((4,'S'),{'vulnerable':True,'result':1},650),
  ((2,'H'),{'doubled':1},470),((6,'S'),{'vulnerable':True},1430),((7,'NT'),{'vulnerable':True},2220),
  ((1,'NT'),{'doubled':2,'vulnerable':True,'result':1},1160),((4,'S'),{'doubled':1,'result':-3},-500),
  ((4,'S'),{'doubled':1,'vulnerable':True,'result':-2},-500),((1,'C'),{'result':2},110),
  ((2,'D'),{'result':1},110),((5,'C'),{'vulnerable':True},600),((4,'H'),{'result':-1,'vulnerable':True},-100),
  ((1,'NT'),{'doubled':1,'result':1},280),((6,'NT'),{},990)]
  for a,k,exp in cases: self.assertEqual(s(*a,**k),exp,(a,k))
 def test_imps_mp(self):
  self.assertEqual(imps(430),10);self.assertEqual(imps(-90),-3);self.assertEqual(imps(0),0)
  self.assertEqual(matchpoints([420,420,170,-50]),[(5,83.3),(5,83.3),(2,33.3),(0,0.0)])
if __name__=="__main__":unittest.main()
