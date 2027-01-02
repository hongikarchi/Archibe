# Run sheet: ArchiTinder on AWS

One command per step, in `deploy/`: from Git Bash on Windows, from Terminal on a Mac ([section 5](#5-from-a-mac)). Every command may be given again: it goes on where the last one stopped.
A line that begins with `STOPPED` says what to do; what each file does is at the top of the file. Releases are in
[docs/runbooks/deploy.md](../docs/runbooks/deploy.md). This file is for building the AWS side from nothing, and for single commands.
Why it is built this way: [docs/research/2026-12-aws-move](../docs/research/2026-12-aws-move/).

"min" is waiting time: AWS's own figure where one is linked, otherwise an estimate that only a real account can confirm.

## 1. The new side, with empty databases

Needs: `aws login --profile archi` as the IAM user (a session lasts at most 12 hours; a command that finds it over says so and can be
given again), npm, and Docker Desktop for a commit that GitHub does not build (section 6). The API and the site are built from `origin/main`, or from a commit named on the command line.

| # | Command | Good when it ends with | min |
|---|---|---|---|
| 1 | `./archi.sh check` | `Nothing stands in the way`. Otherwise the lines marked `FIX`: [section 4](#4-what-a-new-account-may-refuse) | 1 |
| 2 | `./archi.sh up all` | the site's address and `complete` for all four stacks | 30 to 45 |

- Step 2 first asks for the e-mail address of the spending alarm and the amount in US dollars a month. Both go to AWS only.
  Without a keyboard: `./archi.sh up all <<<$'ADDRESS\nAMOUNT'`.
- It makes the network, then the database (10 to 15 min) beside the server, the image upload and CloudFront
  ([VPC origin: up to 15 min](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-vpc-origins.html)),
  then both databases with their logins and no tables, the API and the site.
- `archi/railway-env` may be missing. The API then starts with a random `DJANGO_SECRET_KEY` and names what is missing, and the site is
  built without Google sign-in. Until section 2 the site opens, but nothing that needs data works: there are no tables.
- `up all` is `up network`, `up data`, `up server`, `up web`, `server databases`, `deploy-api`, `deploy-site`. Each can be given alone.

**Undo:** `./archi.sh down web`, `down server`, `down data`, `down network`, in this order. Each asks for a typed sentence.
CloudFront takes the longest (up to 30 min). If `down network` is refused because of a group or an address that is still in use, wait
15 minutes for CloudFront to let go and give it again.

`down web` and a new `up web` give another address: the Google console must follow.

## 2. Settings, tables and data

The user first makes the secret `archi/railway-env` in the AWS console (tab "Plaintext", one `NAME=value` a line; the name is older than
the move to AWS) and enters the site's address in the Google console (Authorized JavaScript origins).
[settings.py](server/settings.py) lists the names, and sets those that belong to AWS itself.

| # | Command | Good when it ends with | min |
|---|---|---|---|
| 3 | `./archi.sh server secrets` | `everything that is needed is there`, and the optional names that are not. From here on the API does not start while a needed value is missing | 1 |
| 4 | `./archi.sh server migrate apply` | type `migrate`; `OK` for each. This makes the tables of `user_data` | 4 |
| 5 | `./archi.sh deploy-api` | `healthy`, and nothing listed as missing | 3 |
| 6 | `./archi.sh deploy-site` | `now shows releases/...`, without a `NOTE` about Google sign-in | 3 |
| 7 | the loaders of [building-data](../building-data/AGENTS.md), as `make_db_loader` | they fill `archi_data` | |
| 8 | `./archi.sh protect` | `protected`. **Before anyone else uses the site**: from here on `down` needs a longer sentence, and the database cannot be deleted by accident | 1 |

Then try the site: sign-in, search, swipe, report, photo upload.

Bringing people's data from another server has no command here. The scripts that did it once, with their comparison of every row, are in
the git history: `backend/aws-move/` and `deploy/` of commit `ce992ca`.

## 3. Later

| When | Command |
|---|---|
| A release: migrations, API, site | [docs/runbooks/deploy.md](../docs/runbooks/deploy.md) |
| The API does not start after `deploy-api` | nothing: the previous one runs again by itself |
| It is healthy but wrong | `./archi.sh deploy-api back` |
| The last site again | `./archi.sh deploy-site back` |
| A changed secret | `./archi.sh deploy-api`: settings are read when the container is made |
| What is going on | `./archi.sh status`, `./archi.sh server log` |
| The server hangs | EC2 console > `archi` > Reboot. API and Redis start by themselves |
| No long-lived key | `archi/app-bucket-key` belongs to a login that may use the two photo buckets only. Let the API use the server's own role instead, then delete that login and the secret |

What runs on the server is the last **commit** on this PC, not the files as they are.

## 4. What a new account may refuse

`check` asks these first, in this order.

| What | How `check` sees it | What to do |
|---|---|---|
| [CloudFront wants the account verified](https://repost.aws/knowledge-center/cloudfront-distribution-errors) | makes a real, switched-off distribution | the Support case it prints, at once: people report 2 to 6 days. Everything except `up web` works meanwhile |
| [CloudFront waits less than 120 s for the API](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/cloudfront-limits.html) | the same distribution asks for 120 s | raise the quota "Response timeout per origin", in us-east-1 |
| [The free plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) refuses services and sizes | reads the plan | upgrade the plan |
| [The simple kind of sign-up](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html): fixed region, fewer services | the account belongs to someone else's organization, or IAM is refused | a new account from "Sign up for AWS (advanced)" |
| Services answer only [after activation](https://repost.aws/knowledge-center/create-and-activate-aws-account), up to 24 hours | one question to each | wait for the mail |
| [vCPU quota](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-resource-limits.html), "Running On-Demand Standard instances": 2 needed | reads the quota | the command it prints |
| [PostgreSQL 17.12](https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-versions.html) on db.t4g.small | asks whether it can be ordered | the command it prints lists what can |
| [VPC origin](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-vpc-origins.html) to a server with a public address | **cannot be seen before `up web`** | the fallback below |

**Fallback, a server without a public address:** `./archi.sh down web`, `./archi.sh down server`, `./archi.sh up network nat`, then
`./archi.sh up all`. The NAT gateway costs extra every month. The databases stay; the server and the site's address are new.

## 5. From a Mac

`archi.sh` needs nothing from Homebrew. These have to be there: git (`xcode-select --install`), Node.js 22 with npm,
and a current AWS CLI 2, one that knows `aws login`. `raw_upload.py`, which no release needs, also wants [uv](https://docs.astral.sh/uv/).

Once per Mac, and the second line again when a session is over:

```bash
aws configure set region ap-northeast-2 --profile archi
aws login --profile archi                       # as the IAM user archi-admin, in the browser
mkdir -p ~/.archi-aws
aws sts get-caller-identity --profile archi --query Account --output text | sed 's/$/ ap-northeast-2/' >~/.archi-aws/account
./archi.sh status
```

`~/.archi-aws/account` holds the account number and the region. `archi.sh` refuses every other account, so make the file only while signed
in to ours, and never commit it. `./archi.sh check` makes it too, but **`check` is not read-only**: when it has no trial noted in
`~/.archi-aws/probe`, it makes a switched-off CloudFront distribution, which the next `check` deletes.

Docker is not needed there: GitHub builds the image (section 6).

## 6. Who builds the API's image

`archi.sh` asks for the image of one commit. If AWS has it, nothing is built. Otherwise GitHub builds it when the commit is on a branch
there and holds [api-image.yml](../.github/workflows/api-image.yml): `archi.sh` sets the tag `image-<first 12 of the commit>`, waits for
the image, and takes the tag away again. Any other commit is built here, with Docker: one older than that file, or one that is not on GitHub.

GitHub only brings images. Putting one on the server stays with `archi.sh` and the AWS sign-in of whoever runs it.

Set up once, by an admin of the repository:

| What | How | Why |
|---|---|---|
| the role in AWS | `./archi.sh up builder` | GitHub gets in without a stored key, and only to this one image store |
| the environment `api-image` | Settings, Environments: only tags `image-*`; secret `AWS_ROLE_ARN` = the output `RoleArn` of the stack `archi-builder` | no other branch or workflow run gets the role |
| the tag rule `image-*` | Settings, Rules: only repository admins create, change or delete such tags | nobody else can start it |

If the repository is renamed or moved, GitHub signs it under another name: change `Subject` in [builder.yaml](builder.yaml).
