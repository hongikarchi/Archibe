# Runbook — release develop → main (production)

**Audience**: the operator, and any agent asked to assist. This file is the only place that describes a release; other
documents link here. How the AWS side is built, and every other `archi.sh` command: [`deploy/RUN.md`](../../deploy/RUN.md).

Production runs on AWS in Seoul. **A merge to `main` changes nothing live**: a release is the merge plus the commands of section 3.

A release needs a deploy keyword from the user (`AGENTS.md` § Working and publishing). Agents never start one on their own.

## 1. Before

| Check | How | Must be |
|---|---|---|
| develop's CI | `gh run list --branch develop --limit 3` | the latest run succeeded |
| open pull requests into develop | `gh pr list --base develop --state open` | empty, or left out on purpose |
| new migrations | `git fetch origin && git diff origin/main origin/develop --name-only -- 'backend/**/migrations/*.py'` | each one read, and its order chosen (section 4) |
| new settings | `git diff origin/main origin/develop -- backend/config/settings.py` | each new name is in the secret `archi/railway-env`, or left out on purpose |
| new libraries | `git diff origin/main origin/develop -- backend/requirements.txt` | if it changed, `backend/requirements.aws.lock` was renewed; its first lines say how |
| memory fix of the tag refresh (first release only) | [2026-12-first-aws-release.md](../research/2026-12-first-aws-release.md) §4 | `git grep -c 'gc.collect()' origin/develop -- backend/apps/recommendation/taste_start/matching.py` finds 1 |
| this PC | `aws login --profile archi` is done, the checkout is a clean and current `develop` | `./archi.sh status` answers |

## 2. Merge

```bash
gh pr create --base main --head develop --title "Release: $(date +%F) — <summary>" \
  --body "Included PRs: #... Migrations: <list or none>. Risk: <notes>."
gh pr checks <N> --watch && gh pr merge <N> --squash --admin
```

Then `develop` takes up `main`'s history: **section 5**. Without it the next release conflicts in dozens of files.

## 3. Release

In `deploy/`, from Git Bash or [a Mac](../../deploy/RUN.md#5-from-a-mac). Everything is built from `origin/main`; each command prints the commit it uses and may be repeated.
Times were measured on 2027-01-02.

| # | Command | Good when | min | Live site |
|---|---|---|---|---|
| 1 | `./archi.sh deploy-api push` | it ends without `STOPPED` | 2; GitHub builds it | unchanged |
| 2 | `./archi.sh server migrate plan` | it lists exactly the migrations of section 1. **Anything else: stop** | 1 | unchanged |
| 3 | `./archi.sh server migrate apply` | type `migrate`; ends with `OK` for each | 4, most of it the snapshot | may stand still for a moment while the snapshot starts |
| 4 | `./archi.sh deploy-api` | `healthy: <commit>` | 1 | API off while the new one starts, about 6 seconds |
| 5 | `./archi.sh deploy-site`, right after 4 | `now shows releases/...` and no `NOTE` | 1 | new for everyone who reloads |
| 6 | the checks below | all as expected | 5 | |

Between 4 and 5 the old site talks to the new API, and calls that the new API no longer has fail. Do not pause there.

```bash
S=https://archi.archibe.app
curl -s -o /dev/null -w '%{http_code}\n' $S/api/v1/meta/roles/   # 200
curl -s -o /dev/null -w '%{http_code}\n' $S/api/v1/discovery/    # 401
./archi.sh server log                                            # no errors
```

By hand: sign in, search, swipe to a result, report, photo upload.

## 4. Migrations: before or after the API

The API never migrates by itself, and its login may not change tables. `server migrate` uses the login that owns them. It gives up
after 5 seconds of waiting for a busy table; that migration is then undone, and the same command goes on from there.

| The migration | Order |
|---|---|
| only adds: table, nullable column, index | migrate, then the API (steps 3, 4) |
| removes or renames a column or table that the old code uses | the API first: step 4, then step 3 |
| does both | split it into two releases |
| `RunPython`, `RunSQL`, a new constraint, NOT NULL | read it and rehearse it on made-up data (`backend/aws-image/compose.yml`, with `SEED_TAG` for the old tables; `REHEARSAL` is an export of commit `341fa35`, which still has the scripts that make the data) |

The review of the seven that wait for the first release on AWS: [2026-12-first-aws-release.md](../research/2026-12-first-aws-release.md).

## 5. develop after the merge

`main` demands linear history, so a release is a squash: `main` gets the files and not the commits behind them. `develop` therefore
joins that one commit into its own history (user, 2027-01-02). No file changes, nobody's clone breaks, and `develop` is never
force-reset: that would drop the history of `building-data/` (#526).

On a new branch off `origin/develop`:

```bash
git merge -s ours origin/main -m "chore(release): join main's release commit into develop's history"
git diff --quiet origin/develop HEAD && echo unchanged     # must say: unchanged
```

`-s ours` is right only while `main` holds nothing that `develop` lacks. After a repair made on `main` itself, use a plain `git merge origin/main`.

The pull request into `develop` needs a **merge commit**; a squash would throw the join away. The repository allows only squashes, so switch it on for that one merge:

```bash
gh api -X PATCH repos/hongikarchi/Archibe -F allow_merge_commit=true
gh pr merge <N> --admin --merge
gh api -X PATCH repos/hongikarchi/Archibe -F allow_merge_commit=false
```

## 6. Way back

| What is wrong | Command |
|---|---|
| The new API does not start | nothing: `deploy-api` puts the previous one back by itself |
| It runs but is wrong | `./archi.sh deploy-api back` and `./archi.sh deploy-site back`, together |
| `back` is not the version you want, because `deploy-api` ran twice | `./archi.sh deploy-api COMMIT` |
| The database | leave the new tables: added ones do not disturb the old code. The snapshot of step 3 is the last resort. It becomes a **second** database server and lacks everything written since, so that is a decision of the user and has no command here |

Afterwards `main` gets a revert through a pull request; otherwise the next release brings the fault back.

## 7. Settings and single commands

- Settings live in the secret `archi/railway-env`, which the user edits in the AWS console. They take effect with
  `./archi.sh deploy-api`; what the site needs of them, with `deploy-site`. `deploy/server/settings.py` lists the names and sets
  those that belong to AWS itself.
- A management command: AWS console > EC2 > `archi` > Connect > Session Manager, then
  `sudo docker exec api python manage.py grant_admin EMAIL`. Admin access also needs a linked Google account and the address in `ADMIN_EMAILS`.

## 8. After

1. Issues close through the pull requests' `Closes #N`.
2. If the release changed the speed of search or swiping: `tools/perf/prod_bench.py --warmup 1 --stream` against the new address.
   It writes guest rows, so it needs the user's yes.

## 9. Weekly: purge personal data

Once a week, in the server session of section 7:

```bash
sudo docker exec api python manage.py purge_personal_data --dry-run   # counts only
sudo docker exec api python manage.py purge_personal_data
```

It removes the photos of deleted accounts that could not be removed at the time, and user reports older than three years
(`REPORT_RETENTION_DAYS`). Good when it ends with `0 failed`. Otherwise the lines under it name the reason; the rows stay
for the next run, so repeat once the reason is gone.

The privacy policy also promises that a backup made before an update is gone after 30 days. RDS never removes those
(`archi-before-*`, made in step 3 of section 3) by itself. List the old ones, then delete each by name; this cannot be undone:

```bash
aws rds describe-db-snapshots --snapshot-type manual --query "DBSnapshots[?starts_with(DBSnapshotIdentifier,'archi-before-')].[SnapshotCreateTime,DBSnapshotIdentifier]" --output text | sort
aws rds delete-db-snapshot --db-snapshot-identifier NAME
```

The same limit holds for any other copy of the database, such as the final copies made when the previous hosting closes.

## Why these rules exist

- INFRA-DB-1, 2026-05-25: the API's login has no right to change tables.
- 2026-07-04, #259: new code ran on old tables. Hence section 4.
- 2026-09-29, #339: NOT NULL without a default gave a minute of errors. Hence "adds first".
- 2026-12-26: Railway and Vercel were replaced by AWS; until then a merge to `main` was the release.
