#!/usr/bin/env python3
"""Which folder ate the disk. Run: python3 space.py --help"""

import sys

from diskreport.cli import main

if __name__ == "__main__":
    sys.exit(main())
