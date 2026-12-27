from pathlib import Path
import tempfile
import unittest
import numpy as np
import soundfile as sf
from engine import measure, excerpt
from ear import report


class TestEngine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)/'<mix>.wav'
        self.x = .3*np.sin(2*np.pi*80*np.arange(480000)/48000)

    def test_center(self):
        sf.write(self.p,self.x,48000)
        t = measure(self.p)
        self.assertEqual(t['side_percent'],0)
        self.assertGreater(t['bands']['20–120 Hz'],99)
        self.assertIn('&lt;mix&gt;',report(dict(tracks=[t])))
        self.assertEqual(excerpt(self.p,0).shape,(441000,2))

    def test_polarity(self):
        sf.write(self.p,np.column_stack([self.x,-self.x]),48000)
        t = measure(self.p)
        self.assertEqual((t['correlation'],t['side_percent']),(-1,100))

    def test_level_step(self):
        self.x[:240000] *= .1
        sf.write(self.p,self.x,48000,subtype='FLOAT')
        self.assertEqual(measure(self.p)['changes'][0]['second'],5)

    def test_silence(self):
        sf.write(self.p,self.x*0,48000)
        self.assertRaises(ValueError,measure,self.p)
        self.assertRaises(ValueError,excerpt,self.p,0)
