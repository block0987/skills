#!/usr/bin/env python3
"""Run a noninteractive POSIX command with time and output bounds."""
import argparse
from contextlib import nullcontext
import math
import os
import selectors
import signal
import subprocess
import sys
import time


def stop_group(child, grace):
    """Signal only the command's new session group; detached children are outside it."""
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    end = time.monotonic() + grace
    while time.monotonic() < end:
        child.poll()
        try:
            os.killpg(child.pid, 0)
        except ProcessLookupError:
            return
        time.sleep(min(0.04, max(0, end - time.monotonic())))
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def supervise(child, args, log):
    tail = bytearray()
    count = 0
    start = last = time.monotonic()
    reason = "exit"
    with selectors.DefaultSelector() as poll:
        poll.register(child.stdout, selectors.EVENT_READ)
        while poll.get_map() or child.poll() is None:
            now = time.monotonic()
            left = args.timeout - (now - start)
            silence = args.idle - (now - last) if args.idle else math.inf
            if min(left, silence) <= 0:
                reason = "timeout" if left <= silence else "idle"
                stop_group(child, args.grace)
                break
            for key, _ in poll.select(min(left, silence, 0.1)):
                data = os.read(key.fd, 65536)
                if not data:
                    poll.unregister(child.stdout)
                    continue
                if log:
                    log.write(data)
                count += len(data)
                last = time.monotonic()
                tail.extend(data)
                if len(tail) > args.tail:
                    del tail[:len(tail) - args.tail]
    try:
        status = child.wait(timeout=2)
    except subprocess.TimeoutExpired:
        child.kill()
        status = child.wait(timeout=2)
    elapsed = time.monotonic() - start
    code = 124 if reason != "exit" else (status if status >= 0 else 128 - status)
    if args.failure_only and code == 0:
        tail.clear()
    meta = (f"result={reason} exit={code} elapsed={elapsed:.2f}s "
            f"read-bytes={count} tail-bytes={len(tail)}\n")
    text = tail.decode("utf-8", "replace")
    text = "".join(c if c in "\t\n" or c.isprintable() else " " for c in text)
    sys.stdout.buffer.write((meta + text).encode("utf-8"))
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeout", type=float, required=True, help="wall time in seconds")
    p.add_argument("--idle", type=float, default=0.0, help="seconds without output, 0 disables")
    p.add_argument("--grace", type=float, default=0.5, help="seconds from TERM to KILL")
    p.add_argument("--tail", type=int, default=3000, help="bytes of combined output")
    p.add_argument("command", nargs=argparse.REMAINDER)
    p.add_argument("--failure-only", action="store_true", help="discard the tail on success")
    p.add_argument("--save", help="new file for combined raw output, including successful runs")
    args = p.parse_args()
    if os.name != "posix":
        p.error("requires a POSIX VM")
    if args.command[:1] != ["--"] or len(args.command) < 2:
        p.error("pass -- followed by a command")
    for value in (args.timeout, args.idle, args.grace):
        if not math.isfinite(value) or value < 0:
            p.error("timeouts must be finite and nonnegative")
    if not args.timeout or not 0 <= args.tail <= 16777216:
        p.error("use a positive timeout and a tail of 0 to 16777216 bytes")
    with open(args.save, "xb") if args.save else nullcontext() as log:
        return launch(args, log)


def launch(args, log):
    child = subprocess.Popen(args.command[1:], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, bufsize=0)
    try:
        try:
            return supervise(child, args, log)
        except subprocess.TimeoutExpired:
            raise ValueError("command did not terminate after the timeout") from None
    except BaseException:
        if child.poll() is None:
            stop_group(child, args.grace)
            child.wait(timeout=2)
        raise
    finally:
        child.stdout.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        sys.exit(f"error: {str(exc)[:400]}")
