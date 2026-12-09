import importlib.util
import pathlib
import random
import unittest
spec = importlib.util.spec_from_file_location('inference', pathlib.Path(__file__).resolve().parents[1]/'research/brain/inference.py')
i = importlib.util.module_from_spec(spec)
spec.loader.exec_module(i)

class CausalTests(unittest.TestCase):
    def test_conditional_independence_chain(self):
        r = random.Random(28)
        x = [r.gauss(0,1) for _ in range(1500)]
        y = [2*a+r.gauss(0,1) for a in x]
        z = [2*a+r.gauss(0,1) for a in y]
        graph = i.discover(dict(x=x,y=y,z=z))
        self.assertEqual(graph['undirected'], [['x','y'],['y','z']])
        self.assertEqual(graph['directed'], [])
    def test_collider_orientation(self):
        r = random.Random(9)
        x = [r.gauss(0,1) for _ in range(2000)]
        z = [r.gauss(0,1) for _ in x]
        y = [a+b+r.gauss(0,.4) for a,b in zip(x,z)]
        self.assertEqual(i.discover(dict(x=x,y=y,z=z))['directed'], [['x','y'],['z','y']])
    def test_ambiguous_and_insufficient(self):
        self.assertEqual(i.discover({'x':[1.]*40,'y':[1.]*40})['directed'], [])
        with self.assertRaises(ValueError): i.discover({'x':[1,2],'y':[3]})
    def test_deepest_failing_dependency(self):
        self.assertEqual(i.root_candidates(['gateway','backend','store'], [('gateway','backend'),('backend','store')]), ['store'])
        self.assertEqual(i.root_candidates(['gateway'], [('gateway','store')]), ['gateway'])
