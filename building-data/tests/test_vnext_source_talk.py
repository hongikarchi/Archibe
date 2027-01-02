import pytest

from tools.vnext_source_talk import usable_description, without_source_talk

HOUSE = "Two-story brick house on a hillside above the lake."


@pytest.mark.parametrize(("text", "left"), [
    # a whole sentence, and the sentence that guesses from it
    (f"{HOUSE} The source gives no further detail on massing, materials or setting.", HOUSE),
    (f"{HOUSE} Specific materials, layout and setting are not described.", HOUSE),
    (f"{HOUSE} The source provides only photo credits. Visual attributes are low-confidence placeholders.", HOUSE),
    # a clause or a tail
    ("A temporary installation reacts to sound; the source gives no details on form.",
     "A temporary installation reacts to sound."),
    ("The program suggests open playing fields, though the source provides no details on materials.",
     "The program suggests open playing fields."),
    ("Terminal on an island, with the source giving little detail on massing.", "Terminal on an island."),
    ("Renovated row house with a new stair, with no further detail on finishes.", "Renovated row house with a new stair."),
    # what the source says about the building stays
    ("The source identifies it as a shopping destination but gives no details about its massing.", "A shopping destination."),
    ("The source emphasizes quiet rooms and daylight, without specifying materials.", "Quiet rooms and daylight."),
    ("Promotional description of 3D design services for villas.", "3D design services for villas.")])
def test_only_the_talk_about_the_source_goes(text, left):
    assert without_source_talk(text) == left


@pytest.mark.parametrize("text", [
    "The sole light source is a cut-out entry ramp; concealed sources glow in the lobby.",
    "An open-source shelter with no visible columns and little decoration.",
    "Coffee bar around a counter that appears to float and has no front or back.",
    "The pavilion serves as bakery or meeting space, or remains undefined.",
    "It contains only three small rooms and a garage. Information center, bar and shop share the ground floor.",
    "A slash between two names creates placeholders for images. The facade responds to text messages."])
def test_sentences_about_the_building_stay_as_they_are(text):
    assert without_source_talk(text) == text


def test_a_description_with_nothing_left_is_not_usable():
    assert usable_description("The source gives no information on massing or materials.") is None
    assert usable_description("Private residential house. The source provides only credits.") is None
    assert usable_description("Council building with a ㄷ-shaped plan.") == "Council building with a U-shaped plan."
