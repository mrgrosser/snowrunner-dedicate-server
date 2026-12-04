"""Compare two copied SnowRunner social histories and print counts without account data."""
import argparse
import json
from pathlib import Path
import re
from uuid import UUID


def history(path):
    data = json.loads(path.read_bytes().rstrip(b'\0'))
    rows = data['UserSocialData']['RecentPlayers']
    if not isinstance(rows, list):
        raise ValueError('Expected a list of recent players')
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('backendId'), str):
            raise ValueError('Missing backend identifier')
        identity = UUID(row['backendId'])
        platform = row.get('platform')
        stamp = row.get('dateTime')
        if (not identity.int or type(platform) is not int or not isinstance(stamp, str)
                or not re.fullmatch(r'0x[0-9a-fA-F]{1,16}', stamp)):
            raise ValueError('Unrecognized social history record')
        key = (identity, platform)
        if key in result:
            raise ValueError('Ambiguous duplicate recent player')
        result[key] = int(stamp, 16)
    return result


def compare(before, after):
    old, new = history(before), history(after)
    common = old.keys() & new.keys()
    return {
        'before': len(old), 'after': len(new),
        'added': len(new.keys() - old.keys()), 'removed': len(old.keys() - new.keys()),
        'timestamp_advanced': sum(old[k] < new[k] for k in common),
        'timestamp_unchanged': sum(old[k] == new[k] for k in common),
        'timestamp_receded': sum(old[k] > new[k] for k in common),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.before, args.after)
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        parser.exit(2, 'Unable to compare the supplied social history copies.\n')
    print(json.dumps(result))
