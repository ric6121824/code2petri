"""Opt-in rendered checks: CODE2PETRI_BROWSER_TESTS=1 python -m unittest tests.test_phase_211_browser."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from code2petri.engine import code2petri
from code2petri.viewer import generate_standalone_viewer


@unittest.skipUnless(os.environ.get('CODE2PETRI_BROWSER_TESTS') == '1', 'requires headless Chrome')
class StandaloneViewerBrowserTests(unittest.TestCase):
    def test_open_replacement_pnml_and_provenance(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix='code2petri-browser-') as tmp:
            directory = Path(tmp)
            viewer = generate_standalone_viewer().replace(
                '      rememberSavedSession();\n    })();',
                '      rememberSavedSession();\n      window.__testCy = cy;\n    })();')
            (directory / 'viewer.html').write_text(viewer)
            for source_name, export in [('example.py', 'example'), ('game.py', 'pong'),
                                        ('rules.py', 'dots-inlined'), ('rules.py', 'dots-browser')]:
                source = directory / source_name
                source.write_text('def run():\n    value = 1\n    return value\n')
                code2petri(str(source), str(directory / (export + '.c2p')), target_function='run')
            code2petri(str(directory / 'example.py'), str(directory / 'cli-complete.pnml'),
                       target_function='run', fold=True)
            code2petri(str(directory / 'example.py'), str(directory / 'cli-plain.pnml'),
                       target_function='run', no_fold=True)
            code2petri(str(directory / 'example.py'), str(directory / 'completed-analysis.c2p'),
                       target_function='run', fold=True)
            incomplete_source = directory / 'incomplete.py'
            incomplete_source.write_text('def run(flag):\n    if flag:\n        return 1\n    raise ValueError()\n')
            code2petri(str(incomplete_source), str(directory / 'incomplete.pnml'),
                       target_function='run', fold=True)
            exception_source = directory / 'exception.py'
            exception_source.write_text('def run():\n    try:\n        risky()\n    except ValueError:\n        pass\n')
            code2petri(str(exception_source), str(directory / 'exception.pnml'),
                       target_function='run', no_fold=True)
            nested = root / '.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json'
            (directory / 'nested.json').write_text(nested.read_text())
            fixture = root / '.scratch/code2petri/exports/browser-checks/round08-repacked-20261214/dots-browser.html'
            (directory / 'historical.html').write_text(
                fixture.read_text() + '<script>window.__attackRan = true;</script><img src="https://example.invalid/attacker">')
            (directory / 'invalid.c2p').write_text(json.dumps({'format': 'code2petri-analysis', 'version': 99}))
            pnml = '''<?xml version="1.0"?>
<pnml xmlns="http://www.pnml.org/version-2009/grammar/pnml"><net id="n" type="http://www.pnml.org/version-2009/grammar/ptnet"><name><text>External Net</text></name>
<page id="one"><place id="p"><name><text>Ready</text></name><initialMarking><text>3</text></initialMarking><graphics><position x="21" y="42"/></graphics></place><referenceTransition id="rt" ref="t"/><arc id="a" source="p" target="rt"><inscription><text>2</text></inscription></arc></page>
<page id="two"><transition id="t"><name><text>Work</text></name><toolspecific tool="code2petri"><property name="tau" value="3"/></toolspecific></transition><place id="q"/><arc id="b" source="t" target="q"/></page></net></pnml>'''
            (directory / 'external.pnml').write_text(pnml)
            (directory / 'fold.pnml').write_text('''<pnml xmlns="http://www.pnml.org/version-2009/grammar/pnml"><net id="n" type="http://www.pnml.org/version-2009/grammar/ptnet"><page id="one"><place id="p0"/><transition id="t0"/><place id="p1"/><transition id="t1"/><place id="p2"/><arc id="a0" source="p0" target="t0"/><arc id="a1" source="t0" target="p1"/><arc id="a2" source="p1" target="t1"/><arc id="a3" source="t1" target="p2"/></page></net></pnml>''')
            invalid = {
                'bad-xml': '<pnml><net>',
                'bad-no-page': '<pnml><net id="n" type="http://www.pnml.org/version-2009/grammar/ptnet"/></pnml>',
                'bad-marking': pnml.replace('<text>3</text>', '<text>-1</text>'),
                'bad-bipartite': pnml.replace('target="rt"', 'target="q"'),
                'bad-arc-attribute': pnml.replace('<arc id="a"', '<arc type="inhibitor" id="a"'),
                'bad-namespace': pnml.replace('http://www.pnml.org/version-2009/grammar/pnml', 'urn:other'),
                'bad-position': pnml.replace('x="21"', 'x=""'),
                'bad-score-mismatch': pnml.replace('</net>', '<toolspecific tool="code2petri"><property name="reduction_outcome" value="completed_structured"/><property name="final_sm_available" value="true"/><property name="accumulated_reduction_weight" value="2"/><property name="final_sm" value="3"/></toolspecific></net>'),
                'bad-weight': pnml.replace('<text>2</text>', '<text>0</text>'),
                'bad-reference': pnml.replace('ref="t"', 'ref="missing"'),
                'bad-type': pnml.replace('/ptnet', '/symmetricnet'),
                'multiple-nets': pnml.replace('</pnml>', '<net id="n2" type="http://www.pnml.org/version-2009/grammar/ptnet"><page id="extra"/></net></pnml>'),
                'bad-arc': pnml.replace('<inscription>', '<type value="inhibitor"/><inscription>', 1),
                'duplicate': pnml.replace('id="q"', 'id="p"'),
                'cycle': pnml.replace('ref="t"', 'ref="rt"'),
                'missing-endpoint': pnml.replace('target="q"', 'target="missing"'),
                'bad-tool-semantics': pnml.replace('<property name="tau" value="3"/>', '<property name="duration" value="3"/>'),
                'bad-score': pnml.replace('</net>', '<toolspecific tool="code2petri"><property name="reduction_outcome" value="completed_structured"/><property name="final_sm_available" value="true"/><property name="accumulated_reduction_weight" value="2"/><property name="final_sm" value="NaN"/></toolspecific></net>'),
            }
            for name, value in invalid.items():
                (directory / (name + '.pnml')).write_text(value)
            result = subprocess.run(['node', str(root / 'tests/browser/phase_2_11.cjs'), str(directory)],
                                    cwd=root, text=True, capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + '\n' + result.stderr)
