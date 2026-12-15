"""Create the self-contained offline viewer: python -m code2petri.viewer OUTPUT.html."""
import argparse
from pathlib import Path

from code2petri.viewer import generate_standalone_viewer


def main():
    parser = argparse.ArgumentParser(description='Build the offline Code2Petri viewer')
    parser.add_argument('output', help='HTML file to create')
    args = parser.parse_args()
    Path(args.output).write_text(generate_standalone_viewer(), encoding='utf-8')


if __name__ == '__main__':
    main()
