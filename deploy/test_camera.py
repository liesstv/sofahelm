import time
import unittest
from camera_reader import View,publish


class RingTest(unittest.TestCase):
    def test_only_new_rings_and_expiry(self):
        v=View("bell")
        now=int(time.time()*1000)
        v.observe(now-40000)
        v.observe(now-35000)
        self.assertFalse(v.active())
        v.show("driveway")
        seq=v.sequence
        v.observe(now)
        self.assertEqual(v.active(),"bell")
        self.assertTrue(v.ringing)
        self.assertAlmostEqual(v.until-time.monotonic(),25,delta=.2)
        publish(v,seq,b"\xff\xd8old")
        self.assertFalse(v.frame)
        v.until=time.monotonic()-1
        self.assertFalse(v.active())
        v.observe(now)
        self.assertFalse(v.active())

    def test_overview_returns_after_ring(self):
        from camera_reader import ALL,mosaic
        v=View("bell")
        v.show(ALL)
        expiry=v.until
        publish(v,v.sequence,b"\xff\xd8broken","bell")
        self.assertTrue(mosaic(["bell","a","b","c","d"],v.tiles).startswith(b"\xff\xd8"))
        v.show("bell",True)
        self.assertFalse(v.tiles)
        v.until=0
        self.assertEqual(v.active(),ALL)
        self.assertEqual(v.until,expiry)
        v.show("bell",True)
        v.show("")
        self.assertFalse(v.active())


if __name__=="__main__":
    unittest.main()
