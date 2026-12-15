"""Opt-in offline browser check with CODE2PETRI_BROWSER_TESTS=1 and CODE2PETRI_GAMES_ROOT."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from code2petri.engine import code2petri
from code2petri.viewer import generate_standalone_viewer


@unittest.skipUnless(os.environ.get('CODE2PETRI_BROWSER_TESTS') == '1' and os.environ.get('CODE2PETRI_GAMES_ROOT'),
                     'requires Chrome and CODE2PETRI_GAMES_ROOT')
class AnalysisOpenBrowserTests(unittest.TestCase):
    def test_one_viewer_opens_walkthrough_analyses(self):
        root = Path(__file__).resolve().parents[1]
        games = Path(os.environ['CODE2PETRI_GAMES_ROOT'])
        with tempfile.TemporaryDirectory(prefix='code2petri-ticket80-') as tmp:
            directory = Path(tmp)
            viewer = generate_standalone_viewer().replace(
                '    })();\n  </script>\n</body>',
                '      window.__testCy = cy;\n    })();\n  </script>\n</body>')
            (directory / 'viewer.html').write_text(viewer)
            sample = directory / 'sample.py'
            sample.write_text('def run():\n    value = 1\n    return value\n')
            code2petri(str(sample), str(directory / 'playback.c2p'), target_function='run')
            pong = str(games / 'Pong/game.py')
            dots = str(games / 'Dots & Boxes/rules.py')
            code2petri(pong, str(directory / 'pong.c2p'), target_function='(global)',
                       context=[pong], project_title='Pong', no_fold=True)
            code2petri(dots, str(directory / 'dots-browser.c2p'), target_function='GameState.apply_move',
                       context=[dots], project_title='Dots & Boxes', fold=True, no_fold=True)
            code2petri(dots, str(directory / 'dots-inlined.c2p'), target_function='GameState.apply_move',
                       context=[dots], project_title='Dots & Boxes', inline=True, inline_depth=20, no_fold=True)
            result = subprocess.run(['node', str(root / 'tests/browser/ticket80.cjs'), str(directory)],
                                    cwd=root, capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + '\n' + result.stderr)
