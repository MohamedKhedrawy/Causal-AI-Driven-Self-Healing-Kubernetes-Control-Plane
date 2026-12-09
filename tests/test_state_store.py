import importlib.util
import pathlib
import tempfile
import unittest
spec = importlib.util.spec_from_file_location('state_store', pathlib.Path(__file__).resolve().parents[1]/'research/brain/state_store.py')
store = importlib.util.module_from_spec(spec)
spec.loader.exec_module(store)


class PersistenceTests(unittest.TestCase):
    def test_observations_survive_and_actions_are_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)/'state.json'
            state = {'history':[{'store':.1}], 'edges':[['backend','store']],
                     'decision':{'action':'clear_fault'}, 'fail_streak':3}
            store.save(path, state)
            self.assertEqual(store.load(path), {'history':state['history'],'edges':state['edges']})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_bad_write_keeps_previous_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)/'state.json'
            store.save(path, {'episode':2})
            with self.assertRaises(ValueError):
                store.save(path, {'history':[float('nan')]})
            self.assertEqual(store.load(path), {'episode':2})
            self.assertEqual(len(list(path.parent.iterdir())), 1)

    def test_missing_and_corrupt_checkpoints(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)/'state.json'
            self.assertEqual(store.load(path), {})
            path.write_text('{broken')
            with self.assertRaises(ValueError): store.load(path)
