"""Generate the named Phase 2.11 offline viewer and walkthrough inputs."""
import argparse
from contextlib import redirect_stdout
import io
from pathlib import Path
import re
import subprocess

from code2petri.engine import code2petri
from code2petri.viewer import generate_standalone_viewer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--games-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    viewer = generate_standalone_viewer()
    build = re.search(r'Viewer Build: ([0-9a-f]{16})', viewer).group(1)
    (output / ('viewer-' + build + '.html')).write_text(viewer, encoding='utf-8')
    pong = args.games_root.resolve() / 'Pong/game.py'
    dots = args.games_root.resolve() / 'Dots & Boxes/rules.py'
    sources = {
        'completed-source.py': 'def run():\n    value = 1\n    return value\n',
        'incomplete-source.py': 'def run(flag):\n    if flag:\n        return 1\n    raise ValueError()\n',
    }
    for name, source in sources.items():
        (output / name).write_text(source, encoding='utf-8')
    with redirect_stdout(io.StringIO()):
        code2petri(str(pong), str(output / 'pong.c2p'), target_function='(global)',
                   context=[str(pong)], project_title='Pong', no_fold=True)
        for name, inline in [('dots-browser', False), ('dots-inlined', True)]:
            code2petri(str(dots), str(output / (name + '.c2p')), target_function='GameState.apply_move',
                       context=[str(dots)], project_title='Dots & Boxes', inline=inline,
                       inline_depth=20, fold=not inline, no_fold=True)
        for name in ('complete', 'incomplete'):
            source = output / (('completed' if name == 'complete' else 'incomplete') + '-source.py')
            code2petri(str(source), str(output / ('cli-' + name + '.pnml')),
                       target_function='run', fold=True)
    (output / 'external-paged.pnml').write_text(
        '''<?xml version="1.0"?>
<pnml xmlns="http://www.pnml.org/version-2009/grammar/pnml">
  <net id="external" type="http://www.pnml.org/version-2009/grammar/ptnet">
    <name><text>External Net</text></name>
    <page id="first">
      <place id="ready"><name><text>Ready</text></name>
        <initialMarking><text>3</text></initialMarking>
        <graphics><position x="21" y="42"/></graphics>
      </place>
      <referenceTransition id="work-ref" ref="work"/>
      <arc id="input" source="ready" target="work-ref"><inscription><text>2</text></inscription></arc>
    </page>
    <page id="second">
      <transition id="work"><name><text>Work</text></name></transition>
      <place id="done"><name><text>Done</text></name></place>
      <arc id="output" source="work" target="done"/>
    </page>
  </net>
</pnml>
''', encoding='utf-8')
    print(build)


if __name__ == '__main__':
    main()
