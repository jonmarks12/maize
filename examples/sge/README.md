# MAIZE on SGE (Son of Grid Engine)

Dummy workflow for checking that MAIZE can dispatch work to an SGE cluster through
PSI/J's `sge` executor. The graph is `Numbers -> Square -> Return`. `Square` runs one
command per number with `run_multi`, and each command reports its host, slot count and
SGE job ID.

## Setup (once)

```bash
pip install -e /path/to/maize requests
pip install -e /path/to/psij-python   # the branch with the sge executor; install AFTER maize
```

MAIZE pins its own psij-python commit, so psij-python must be installed second.

## Each session

```bash
export PSIJ_SGE_PE=smp            # parallel environment for multi-core jobs (qconf -spl)
export TMPDIR=$HOME/maize_tmp     # must be on a shared filesystem, exported before python starts
mkdir -p $TMPDIR $HOME/maize_scratch
```

Edit `scratch` in `maize_sge.toml` to point to a shared directory you own.

## Runs

```bash
# 1. everything on the current machine
python sge_test_workflow.py --mode local

# 2. each command submitted as its own SGE job
python sge_test_workflow.py --mode cluster --config maize_sge.toml

# 3. multi-core jobs: each job should report 4 slots
python sge_test_workflow.py --mode cluster --config maize_sge.toml --cores 4

# 4. a failing job: should end with a ProcessError for x=3 and exit status 1
python sge_test_workflow.py --mode cluster --config maize_sge.toml --fail-on 3
```

Each successful run ends with `OK: ... commands completed`. In cluster mode the `host`
column shows compute nodes and the `job` column shows SGE job IDs.
