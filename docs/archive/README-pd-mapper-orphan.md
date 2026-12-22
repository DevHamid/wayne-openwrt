# Orphaned pd-mapper source — recovery snapshot

This directory is a **safety archive**, not a build component. Nothing in the
wayne-openwrt build references it.

## What this is

At recovery time, `modem/registry/mapper/source` in the repo root was an
**embedded git repository** tracked as a gitlink (mode `160000`, pinned
`5ecd2fe`) with:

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

## Decision: import as plain tracked source

The owner chose to import the archived working tree into
`modem/registry/mapper/source/` as normal tracked files, not a submodule. The
orphan gitlink and embedded `.git` metadata have been removed. All 13 source
files are copied verbatim from this snapshot, including the recovered
`pd-mapper.c` and `json.c` edits. This import does not wire the source into the
build.

The snapshot and exact uncommitted patch are retained as historical recovery
records: they preserve the original recovered bytes and explain the edits
relative to the orphan repository's index without depending on its broken
history. Future source changes belong in `modem/registry/mapper/source/`; this
archive is not a second development copy.
