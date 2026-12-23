#!/usr/bin/env python3
"""Entry point for the make.fun grader: copy PREDICTED.json to /output.

Stdlib only, runs offline. PREDICTED.json sits at the repo root next to
this file (written by bind.py / the operator after the bind order).
"""
import os
import shutil
import sys


def copy_predicted(src_dir, out_dir="/output"):
    src = os.path.join(src_dir, "PREDICTED.json")
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, "PREDICTED.json")
    shutil.copyfile(src, dest)
    return dest


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    dest = copy_predicted(here, os.environ.get("OUTPUT_DIR", "/output"))
    print(f"wrote {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
