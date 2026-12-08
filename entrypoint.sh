#!/usr/bin/env bash
# SCx61 Week 2 — container entrypoint.
#
# Runs as root (the container's default user) on every container
# start, BEFORE sshd takes over as PID 1. Its only job: make sure the
# bind-mounted /home/student/work directory is owned by `student`,
# regardless of what UID the host-side directory happened to have on
# whatever machine this container is running on.
#
# Why this exists: a bind mount's ownership comes from the HOST side,
# not from anything set in the Dockerfile at build time. On a Linux
# host where the ./work directory on disk is owned by root (or any
# UID other than student's, 1000), `student` would get "Permission
# denied" trying to write test images, hostfiles, or script output —
# exactly the failure mpirun's shared-working-directory requirement
# depends on not happening. See testing/test_log.md, "Shared work
# directory permission test", for the real failure this was found
# against and the fix verified afterward.
#
# This re-runs on every start (cheap — one `chown -R` on one small
# directory) so it self-heals even if the host-side ownership changes
# between runs (e.g., a different user pulls the repo).
#
# REVISION R5 (Brain audit): the chown is made NON-FATAL. Some Docker
# Desktop file-sharing backends (notably certain Windows/WSL2 and macOS
# configurations, and any setup where the host directory is mounted
# read-only) can refuse a chown on a bind mount entirely. The original
# version of this script used `set -euo pipefail` with no guard around
# the chown, so a refused chown would kill the entrypoint before sshd
# ever started — all three nodes would fail to come up, with no cluster
# at all. Tested directly: mounting the work directory `:ro` makes the
# chown fail as expected, and with the guard below the container still
# starts sshd successfully (see testing/test_log.md, "REVISION R5").
# Windows/macOS bind-mount permission behavior itself remains UNTESTED
# in this environment — see lab/README.md's environment table.

set -euo pipefail

if [ -d /home/student/work ]; then
    chown -R student:student /home/student/work \
        || echo "WARN: could not chown /home/student/work (continuing — the mount may be read-only or the backend may not support chown on bind mounts)"
fi

exec "$@"
