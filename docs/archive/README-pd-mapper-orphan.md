# Orphaned pd-mapper source — recovery snapshot

This directory is a **safety archive**, not a build component. Nothing in the
wayne-openwrt build references it.

## What this is

`modem/registry/mapper/source` in the repo root is an **embedded git repository**
tracked as a gitlink (mode `160000`, pinned `5ecd2fe`) with:

- **No `.gitmodules` mapping** — it is not a real, wired-up submodule.
- **A dead remote** — `origin` points at a scratch path
  (`/opt/data/profiles/shifu/workspaces/wayne-pdmapper-20261120/source`), so there
  is nowhere to push it.
- **Corrupted history** — a parent commit object (`0a43c8b…`) is missing, so
  `git log`/`fsck` fail to traverse. `git diff` still works because the index
  blobs are readable.
- **Uncommitted edits** in the working tree: `pd-mapper.c` (+135/−7) and
  `json.c` (+2/−1), referenced by nothing in the build.

Because the history is broken and the remote is dead, those uncommitted edits
were at real risk of being lost. Per the project rule "commit+push all changes,
never keep work local long," they are preserved here verbatim.

## Contents

- `pd-mapper-orphan-source/` — a full copy of the working-tree files as they
  stood at recovery time (the authoritative, newest `pd-mapper.c` and `json.c`
  plus their siblings).
- `pd-mapper-orphan-uncommitted.patch` — the exact uncommitted diff
  (`git diff` from inside the embedded repo) against its index.

## Why it is not wired into the build

The pd-mapper is a standalone QMI service-registry mapper project (its own
`Makefile`, `Android.bp`, systemd unit template). It was never integrated into
the wayne-openwrt build and no makefile/cmake references it.

## Decision still pending (human)

This archive removes the data-loss risk but does **not** decide the open
question: should this source be (a) imported into the main tree as normal
tracked files, or (b) set up as a real submodule with a live remote? That needs
an owner decision. Until then the gitlink at `modem/registry/mapper/source` is
left untouched.
