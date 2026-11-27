#!/usr/bin/env python3
# Deliberately bad CLI used by tests/test_cli_design.py.
import argparse
import os
import shutil
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument("target")
parser.add_argument("--config", type=argparse.FileType("r"))
args = parser.parse_args()

if not os.path.exists(args.target):
    print("Error: target does not exist")
    exit(1)

answer = input("Delete everything? ")
if answer == "y":
    shutil.rmtree(args.target)
    subprocess.run("echo deleted " + args.target, shell=True)
    os._exit(0)

sys.exit(300)
