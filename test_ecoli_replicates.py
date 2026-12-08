import unittest
import numpy as np
from ecoli_replicates import dispersion, simulate, floor

class ReplicateTests(unittest.TestCase):
    def test_dispersion_recovers_simulated_overdispersion(self):
        rng=np.random.default_rng(0);rate=rng.uniform(1,40,20000)
        poisson=rng.poisson(np.repeat(rate[:,None],3,axis=1)).astype(float)
        self.assertLess(dispersion(poisson),.02)
        mixed=rng.poisson(rng.gamma(1/.3,np.repeat(rate[:,None],3,axis=1)*.3)).astype(float)
        self.assertAlmostEqual(dispersion(mixed),.3,delta=.05)
    def test_larger_volume_lowers_the_floor(self):
        f=floor(simulate(np.array([2.,2.]),np.array([1.,3.]),0.,np.random.default_rng(1)))
        self.assertLess(f['MAE'][1],f['MAE'][0])

if __name__=='__main__':unittest.main()
