"""Dummy MAIZE workflow for testing batch submission through the PSI/J SGE executor.

The graph is ``Numbers -> Square -> Return``. ``Square`` runs one shell command per number
using ``run_multi``; each command prints the number, its square, the host it ran on, the
number of SGE slots it was given and its SGE job ID. The result is handed back to this
script by the ``Return`` node and checked.

Modes
-----
local
    ``Square`` runs its commands on the current machine (no batch system involved).
cluster
    ``Square`` gets ``batch_options``, so ``run_multi`` submits every command as a separate
    SGE job through PSI/J, waits for them all and collects their output.

Examples
--------
    python sge_test_workflow.py --mode local
    python sge_test_workflow.py --mode cluster --config maize_sge.toml --cores 2
    python sge_test_workflow.py --mode cluster --config maize_sge.toml --fail-on 3

"""

import argparse
import os
from pathlib import Path
import sys

from maize.core.interface import Input, Output, Parameter
from maize.core.node import Node
from maize.utilities.execution import JobResourceConfig


class Numbers(Node):
    """Sends the numbers 1..n as a single list."""

    n: Parameter[int] = Parameter(default=5)
    out: Output[list[int]] = Output()

    def run(self) -> None:
        self.out.send(list(range(1, self.n.value + 1)))


class Square(Node):
    """Squares each number in a separate command, reporting where each command ran."""

    fail_on: Parameter[int] = Parameter(default=0)
    """If non-zero, the command for this number exits with status 3 (to test failures)."""

    inp: Input[list[int]] = Input()
    out: Output[list[str]] = Output()

    def run(self) -> None:
        numbers = self.inp.receive()
        commands: list[str | list[str]] = []
        for x in numbers:
            script = f'echo "{x} $(({x} * {x})) $(hostname) ${{NSLOTS:-1}} ${{JOB_ID:-local}}"'
            if x == self.fail_on.value:
                script += "; exit 3"
            commands.append(["bash", "-c", script])

        results = self.run_multi(commands, n_jobs=len(commands))
        lines = [res.stdout.decode().strip() for res in results]
        self.out.send(sorted(lines, key=lambda line: int(line.split()[0])))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mode", choices=["local", "cluster"], default="local")
    parser.add_argument("--config", type=Path, help="MAIZE config file (sets MAIZE_CONFIG)")
    parser.add_argument("-n", type=int, default=5, help="Number of commands / jobs")
    parser.add_argument("--cores", type=int, default=1, help="Cores per job (cluster mode)")
    parser.add_argument("--queue", help="SGE queue, overriding the config (cluster mode)")
    parser.add_argument("--walltime", default="00:10:00", help="Job walltime (cluster mode)")
    parser.add_argument("--fail-on", type=int, default=0, help="Make the job for this number fail")
    args = parser.parse_args()

    # MAIZE reads its configuration when the workflow is created
    if args.config is not None:
        os.environ["MAIZE_CONFIG"] = str(args.config.absolute())

    # imported here so that MAIZE_CONFIG is set before any configuration is loaded
    from maize.core.workflow import Workflow
    from maize.steps.io import Return

    flow = Workflow(name=f"sge-test-{args.mode}", level="info")
    numbers = flow.add(Numbers, parameters=dict(n=args.n))
    square = flow.add(Square, parameters=dict(fail_on=args.fail_on))
    ret = flow.add(Return[list[str]], name="ret")
    flow.connect(numbers.out, square.inp)
    flow.connect(square.out, ret.inp)

    if args.mode == "cluster":
        square.batch_options.set(
            JobResourceConfig(
                processes=1,
                cores_per_process=args.cores,
                walltime=args.walltime,
                queue=args.queue,
            )
        )

    flow.check()
    flow.execute()

    lines = ret.get()
    if not lines:
        print("FAIL: no result was returned from the workflow")
        return 1

    print(f"\n{'x':>3} {'x^2':>5}  {'host':<30} {'slots':>5}  job")
    for line in lines:
        x, sq, host, slots, job = line.split()
        print(f"{x:>3} {sq:>5}  {host:<30} {slots:>5}  {job}")

    problems = []
    for line in lines:
        x, sq, host, slots, job = line.split()
        if int(sq) != int(x) ** 2:
            problems.append(f"wrong square for {x}: {sq}")
        if args.mode == "cluster":
            if job == "local":
                problems.append(f"command for {x} did not run as an SGE job")
            if int(slots) != args.cores:
                problems.append(f"job for {x} got {slots} slots, expected {args.cores}")
    if len(lines) != args.n:
        problems.append(f"expected {args.n} results, got {len(lines)}")

    for problem in problems:
        print("FAIL:", problem)
    if not problems:
        print(f"\nOK: {len(lines)} commands completed ({args.mode} mode)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
