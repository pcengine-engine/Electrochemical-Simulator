"""Reauthorize a generalized CV request immediately before running the solver."""
import json
from pathlib import Path
import sys
import time

from .api import bound_authorization, encode, MAX_RESULT_BYTES
from .execution import execute


def main():
    payload = json.load(sys.stdin)
    authorization = bound_authorization(payload)
    started = time.process_time()
    result = execute(json.loads(authorization["configuration_json"]))
    wrapper = encode({"authorization": authorization, "result": result,
                      "cpu_seconds": time.process_time() - started})
    if len(wrapper.encode()) > MAX_RESULT_BYTES:
        raise ValueError("generalized result exceeds file limit")
    Path(sys.argv[1]).write_text(wrapper, encoding="utf-8")


if __name__ == "__main__":
    main()
