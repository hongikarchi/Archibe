"""The unique and CHECK rules of the social tables refuse wrong rows in the database."""
import pytest

from apps.recommendation.models import Project
from apps.social.models import ArchitectFollow, Reaction, UserFollow
from tests.database import refused_by

pytestmark = pytest.mark.django_db


def test_one_follow_per_architect(user_a, user_b):
    ArchitectFollow.objects.create(follower=user_a[1], architect_id='arch_000001')
    ArchitectFollow.objects.create(follower=user_b[1], architect_id='arch_000001')
    ArchitectFollow.objects.create(follower=user_a[1], architect_id='arch_000002')
    with refused_by('unique', 'follower_id', 'architect_id'):
        ArchitectFollow.objects.create(follower=user_a[1], architect_id='arch_000001')


def test_one_follow_per_direction(user_a, user_b):
    UserFollow.objects.create(follower=user_a[1], following=user_b[1])
    UserFollow.objects.create(follower=user_b[1], following=user_a[1])
    with refused_by('unique', 'follower_id', 'following_id'):
        UserFollow.objects.create(follower=user_a[1], following=user_b[1])


def test_nobody_follows_themselves(user_a):
    with refused_by('check', 'user_follow_not_self'):
        UserFollow.objects.create(follower=user_a[1], following=user_a[1])


def test_one_reaction_per_board(user_a, user_b):
    board = Project.objects.create(user=user_a[1], name='board')
    Reaction.objects.create(user=user_a[1], project=board)
    Reaction.objects.create(user=user_b[1], project=board)
    with refused_by('unique', 'user_id', 'project_id'):
        Reaction.objects.create(user=user_a[1], project=board)
    board.refresh_from_db()
    assert board.reaction_count == 2
