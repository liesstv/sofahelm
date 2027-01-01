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

if __name__=="__main__":
    unittest.main()
