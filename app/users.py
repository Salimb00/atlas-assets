"""Provision a non-demo account: python -m app.users <username> --role admin."""
import argparse
import getpass
import os
import sqlite3
from pathlib import Path
from .auth import Accounts

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("--role",choices=["admin","viewer"],required=True)
    parser.add_argument("--name",required=True)
    args = parser.parse_args()
    password = getpass.getpass("Password (min 12 characters): ")
    if password != getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    accounts = Accounts(Path(os.environ.get("ATLAS_DB",str(Path(__file__).resolve().parents[1]/"data"/("atlas-demo.sqlite3" if os.environ.get("ATLAS_DEMO")=="1" else "atlas.sqlite3")))))
    accounts.repo.initialize(seed=False)
    accounts.initialize(demo=os.environ.get("ATLAS_DEMO")=="1")
    try:
        accounts.add_user(args.username,args.name,args.role,password)
    except (ValueError,sqlite3.IntegrityError) as exc:
        parser.error(str(exc))
    print("Account created.")

if __name__=="__main__":
    main()
