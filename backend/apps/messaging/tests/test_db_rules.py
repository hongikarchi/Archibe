"""The unique and CHECK rules of the messaging tables refuse wrong rows in the database."""
import pytest

from apps.messaging.models import Block, Conversation
from tests.database import refused_by

pytestmark = pytest.mark.django_db


@pytest.fixture
def pair(alice, bob):
    """The two profiles, lower id first."""
    return sorted((alice[1], bob[1]), key=lambda profile: profile.pk)


def test_one_conversation_per_pair(pair):
    low, high = pair
    Conversation.objects.create(user_a=low, user_b=high)
    with refused_by('unique', 'user_a_id', 'user_b_id'):
        Conversation.objects.create(user_a=low, user_b=high)


def test_conversation_pair_is_stored_lower_id_first(pair):
    low, high = pair
    with refused_by('check', 'conversation_pair_normalized'):
        Conversation.objects.create(user_a=high, user_b=low)


def test_no_conversation_with_oneself(pair):
    with refused_by('check', 'conversation_pair_normalized'):
        Conversation.objects.create(user_a=pair[0], user_b=pair[0])


def test_one_block_per_direction(pair):
    low, high = pair
    Block.objects.create(blocker=low, blocked=high)
    Block.objects.create(blocker=high, blocked=low)  # the other direction is its own row
    with refused_by('unique', 'blocker_id', 'blocked_id'):
        Block.objects.create(blocker=low, blocked=high)


def test_nobody_blocks_themselves(pair):
    with refused_by('check', 'block_not_self'):
        Block.objects.create(blocker=pair[0], blocked=pair[0])
