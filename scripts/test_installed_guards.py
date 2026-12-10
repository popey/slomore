"""Regression guards must still reject bad identity and pacing under python -O."""
import copy
import importlib.util
from pathlib import Path
import unittest
import yaml

spec = importlib.util.spec_from_file_location('installed_test', Path(__file__).with_name('installed-test.py'))
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.recipe = yaml.safe_load(Path('snap/snapcraft.yaml').read_text())

    def test_recipe_identity_is_linked(self):
        version, source = harness.recipe_identity(self.recipe)
        self.assertTrue(source.startswith(version.rsplit('-g', 1)[1]))
        for field in ('version', 'source', 'build-version', 'duplicate-build-version'):
            with self.subTest(field=field):
                recipe = copy.deepcopy(self.recipe)
                part = recipe['parts']['slomore']
                if field == 'version':
                    recipe['version'] = '0.1.0'
                elif field == 'source':
                    part['source-commit'] = '0' * 40
                elif field == 'build-version':
                    part['build-environment'][0]['SLOMORE_BUILD_VERSION'] = '0.0.0'
                else:
                    part['build-environment'].append(copy.deepcopy(part['build-environment'][0]))
                with self.assertRaises(RuntimeError):
                    harness.recipe_identity(recipe)

    def test_all_metadata_fields_are_checked(self):
        meta = {key: self.recipe[key] for key in ('name', 'version', 'base', 'confinement', 'grade')}
        harness.verify_metadata(meta, self.recipe)
        for field in meta:
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                harness.verify_metadata(dict(meta, **{field: 'wrong'}), self.recipe)

    def test_missing_resumed_delay_is_rejected(self):
        lines = 'owned\n' * 7
        harness.verify_resumed_pacing(lines, lines, 0.2, 1.2)
        with self.assertRaises(RuntimeError):
            harness.verify_resumed_pacing(lines, lines, 0.01, 1.2)
        with self.assertRaises(RuntimeError):
            harness.verify_resumed_pacing(lines, lines, 1.4, 1.2)
        with self.assertRaises(RuntimeError):
            harness.verify_resumed_pacing('lost input\n', lines, 0.2, 1.2)


if __name__ == '__main__':
    unittest.main()
