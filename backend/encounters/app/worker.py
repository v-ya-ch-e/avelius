import sys
import time

from .db import check_database


def main():
    check_database()
    if "--check" in sys.argv:
        return
    while True:
        check_database()
        time.sleep(1)


if __name__ == "__main__":
    main()
