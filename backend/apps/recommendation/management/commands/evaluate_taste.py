"""
Management command: evaluate_taste (ALGO-ACCURACY-1, #367)

Offline scoring of "did we capture the user's taste?". Read-only: no ORM writes,
no sessions created, no migrations.

  replay    real taste_v2 sessions: from the first k swipes, where do the later
            likes rank against random publishable buildings, and are later likes
            ranked above later dislikes (AUC)? Compared with a random ranker.
  simulate  virtual users with a hidden taste run the real card selector and
            convergence rules: how many swipes until the ranking matches the
            taste, and is "taste found" honest when it fires?

Progress goes to stderr; the report (tables, or JSON with --json) to stdout.

Usage:
    python manage.py evaluate_taste --mode replay
    python manage.py evaluate_taste --mode replay --exclude-user 3 --max-per-user 5
    python manage.py evaluate_taste --mode simulate --personas 50 --seed 0 --json
"""
import json
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.recommendation.evaluation import replay, simulate


def _since(value):
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise CommandError(f'--since must be an ISO date or datetime, got {value!r}')
    return moment if timezone.is_aware(moment) else timezone.make_aware(moment)


def _prefixes(value):
    try:
        out = sorted({int(p) for p in value.split(',') if p.strip()})
    except ValueError:
        out = []
    if not out or out[0] < 1:
        raise CommandError(f'--prefixes must be positive integers separated by commas, got {value!r}')
    return out


def _fmt(value):
    return '-' if value is None else f'{value:.3f}'


def _ci(summary):
    ci = summary['ci95']
    return '-' if ci is None else f'{ci[0]:.3f}..{ci[1]:.3f}'


class Command(BaseCommand):
    help = 'Offline taste-evaluation harness (read-only): replay real sessions or simulate users.'

    def add_arguments(self, parser):
        parser.add_argument('--mode', required=True, choices=('replay', 'simulate'))
        parser.add_argument('--json', action='store_true', help='print the full result as JSON')
        parser.add_argument('--seed', type=int, default=0, help='same seed and data -> same output (default 0)')
        parser.add_argument('--negatives', type=int, default=3000,
                            help='random publishable buildings to rank against (default 3000)')

        group = parser.add_argument_group('replay')
        group.add_argument('--min-likes', type=int, default=5, help='likes a session needs (default 5)')
        group.add_argument('--prefixes', default='3,5,8,10,15', help='swipes seen before scoring')
        group.add_argument('--since', help='only sessions created at or after this ISO date')
        group.add_argument('--exclude-user', type=int, action='append', default=[],
                           help='UserProfile id to leave out (repeatable)')
        group.add_argument('--max-per-user', type=int, help='oldest N sessions per user')

        group = parser.add_argument_group('simulate')
        group.add_argument('--personas', type=int, default=50,
                           help='personas per persona type: single, dual, noisy (default 50)')
        group.add_argument('--max-swipes', type=int, default=30)
        group.add_argument('--like-rate', type=float, default=0.66,
                           help='share of its tag pool a persona likes (default 0.66)')
        group.add_argument('--capture-precision', type=float, default=0.7,
                           help='precision@10 that counts as taste captured (default 0.7)')
        group.add_argument('--capture-window', type=int, default=3,
                           help='consecutive swipes the precision must hold (default 3)')
        group.add_argument('--tags', choices=('both', 'with', 'without'), default='both')

    def handle(self, *args, **options):
        for name in ('negatives', 'personas', 'max_swipes', 'min_likes', 'capture_window', 'max_per_user'):
            if options[name] is not None and options[name] < 1:
                raise CommandError(f'--{name.replace("_", "-")} must be at least 1')
        if options['seed'] < 0:
            raise CommandError('--seed must be 0 or more')
        if not 0 < options['capture_precision'] <= 1:
            raise CommandError('--capture-precision must be above 0 and at most 1')
        if not 0 < options['like_rate'] < 1:
            raise CommandError('--like-rate must be between 0 and 1')

        if options['mode'] == 'simulate' and options['negatives'] < 2:
            raise CommandError('--negatives must be at least 2 for simulate')

        def progress(message):
            self.stderr.write(message, style_func=lambda text: text)

        if options['mode'] == 'replay':
            result = replay.run_replay(
                _prefixes(options['prefixes']), options['negatives'], seed=options['seed'],
                min_likes=options['min_likes'],
                since=_since(options['since']) if options['since'] else None,
                exclude_users=options['exclude_user'], max_per_user=options['max_per_user'],
                progress=progress)
        else:
            try:
                result = simulate.run_simulation(
                    personas=options['personas'], max_swipes=options['max_swipes'],
                    like_rate=options['like_rate'], capture_precision=options['capture_precision'],
                    capture_window=options['capture_window'],
                    tags=options['tags'], n_negatives=options['negatives'], seed=options['seed'],
                    progress=progress)
            except ValueError as error:
                raise CommandError(str(error)) from error

        if options['json']:
            self.stdout.write(json.dumps(result, indent=2, sort_keys=True))
        elif options['mode'] == 'replay':
            self._print_replay(result)
        else:
            self._print_simulate(result)

    def _print_replay(self, result):
        out = self.stdout.write
        out(f'Replay: {result["n_sessions"]} sessions, {result["params"]["negatives"]} negatives, '
            f'seed {result["params"]["seed"]}')
        per_user = sorted(result['sessions_per_user'].items(), key=lambda item: (-item[1], item[0]))
        out('Sessions per user: ' + (', '.join(f'{user}: {n}' for user, n in per_user) or '-'))
        out('Values are session means. percentile_rank: 0 = best, 0.5 = random.')
        out(f'{"k":>3} {"sessions":>8} {"targets":>7} {"ranker":<13} {"pct_rank":>8} {"95% CI":>13} '
            f'{"hit@10":>6} {"hit@50":>6} {"AUC":>6} {"AUC n":>5}')
        for k, row in result['prefixes'].items():
            for ranker, values in row['rankers'].items():
                out(f'{k:>3} {row["n_sessions"]:>8} {row["n_targets"]:>7} {ranker:<13} '
                    f'{_fmt(values["percentile_rank"]["mean"]):>8} {_ci(values["percentile_rank"]):>13} '
                    f'{_fmt(values["hit_at_10"]["mean"]):>6} {_fmt(values["hit_at_50"]["mean"]):>6} '
                    f'{_fmt(values["auc"]["mean"]):>6} {values["auc"]["n"]:>5}')
        self._print_caveats(result)

    def _print_simulate(self, result):
        out = self.stdout.write
        params = result['params']
        out(f'Simulate: {params["personas_per_type"]} personas per type, up to {params["max_swipes"]} swipes, '
            f'capture = precision@10 >= {params["capture_precision"]} for {params["capture_window"]} swipes '
            f'in a row, seed {params["seed"]}')
        out(f'personas_without_matching_tags: {result["personas_without_matching_tags"]} (left out of tags=with)')
        out(f'{"persona":<8} {"tags":<8} {"ranker":<8} {"n":>3} {"base":>5} {"median":>6} {"by10":>5} {"by15":>5} '
            f'{"never":>5} {"conv":>5} {"conv@":>5} {"honest":>6} {"empty":>5}')
        for kind, cells in result['results'].items():
            for variant, cell in cells.items():
                label = 'without (tagged personas only)' if variant == 'without_tagged_only' else variant
                for ranker, values in cell['rankers'].items():
                    never = values['swipes_to_capture_distribution'].get('never', 0)
                    median = values['swipes_to_capture']['median']
                    conv_at = cell['converged_at']['median']
                    out(f'{kind:<8} {label:<8} {ranker:<8} {cell["n"]:>3} {_fmt(cell["base_like_rate"]):>5} '
                        f'{"-" if median is None else median:>6} {_fmt(values["captured_by_10"]):>5} '
                        f'{_fmt(values["captured_by_15"]):>5} {never:>5} {_fmt(cell["converged_share"]):>5} '
                        f'{"-" if conv_at is None else conv_at:>5} {_fmt(values["honest_share"]):>6} '
                        f'{cell["pool_exhausted"]:>5}')
        out('base = precision of a random ranking; median = first swipe of the capture run (captured runs only);')
        out('conv / conv@ = share converged / median swipe; honest = precision held at convergence; '
            'empty = pool ran out.')
        self._print_caveats(result)

    def _print_caveats(self, result):
        self.stdout.write('Caveats:')
        for line in result['caveats']:
            self.stdout.write(f'  - {line}')
