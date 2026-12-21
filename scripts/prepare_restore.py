"""Create an ownership-neutral working copy of a plain pg_dump backup."""

import argparse
import re
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.destination.resolve():
        parser.error('The destination must be different from the original backup.')
    if args.destination.exists():
        parser.error('Destination already exists. Choose a new working copy.')
    with args.source.open(encoding='utf-8') as source:
        probe = source.read(200)
        if 'PostgreSQL database dump' not in probe:
            parser.error('Expected a plain PostgreSQL database dump.')
        source.seek(0)
        inside_copy = False
        with args.destination.open('x', encoding='utf-8', newline='\n') as destination:
            for line in source:
                if inside_copy:
                    destination.write(line)
                    if line.rstrip('\r\n') == r'\.':
                        inside_copy = False
                    continue
                if re.match(r'^COPY .* FROM stdin;\s*$', line):
                    inside_copy = True
                if re.match(r'^(ALTER .* OWNER TO |GRANT |REVOKE |ALTER DEFAULT PRIVILEGES )', line):
                    continue
                if re.match(r'^(CREATE DATABASE|DROP DATABASE|CREATE ROLE|ALTER ROLE|\\connect)\b', line):
                    raise ValueError('Dump contains a database or role operation requiring manual review.')
                destination.write(line)
    print('Created staging restore working copy; original backup preserved.')


if __name__ == '__main__':
    main()
