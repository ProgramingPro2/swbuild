"""Lossless DOM and vehicle XML round trips. Fixtures are authored, not game files."""

from pathlib import Path

from swbuild.core.load import load_xml
from swbuild.core.model import Component, NodeType, Paint, assumed_rotation, new_vehicle
from swbuild.core.orient import (
    DOWN,
    NORTH,
    UP,
    Orientation,
    RawMatrix,
    determinant,
    parse_r,
    resolve_orientation,
)
from swbuild.core.save import to_document, to_xml
from swbuild.core.xmlio import emit, parse

FIXTURES = Path(__file__).parent / "fixtures"

_R_STRINGS = {
    "NORTH_EAST": "0,-1,0,1,0,0,0,0,1",
    "NORTH_WEST": "0,1,0,-1,0,0,0,0,1",
    "NORTH_UP": "1,0,0,0,1,0,0,0,1",
    "NORTH_DOWN": "-1,0,0,0,-1,0,0,0,1",
    "SOUTH_EAST": "0,1,0,1,0,0,0,0,-1",
    "SOUTH_WEST": "0,-1,0,-1,0,0,0,0,-1",
    "SOUTH_UP": "-1,0,0,0,1,0,0,0,-1",
    "SOUTH_DOWN": "1,0,0,0,-1,0,0,0,-1",
    "EAST_NORTH": "0,1,0,0,0,1,1,0,0",
    "EAST_SOUTH": "0,-1,0,0,0,-1,1,0,0",
    "EAST_UP": "0,0,-1,0,1,0,1,0,0",
    "EAST_DOWN": "0,0,1,0,-1,0,1,0,0",
    "WEST_NORTH": "0,-1,0,0,0,1,-1,0,0",
    "WEST_SOUTH": "0,1,0,0,0,-1,-1,0,0",
    "WEST_UP": "0,0,1,0,1,0,-1,0,0",
    "WEST_DOWN": "0,0,-1,0,-1,0,-1,0,0",
    "UP_NORTH": "-1,0,0,0,0,1,0,1,0",
    "UP_SOUTH": "1,0,0,0,0,-1,0,1,0",
    "UP_EAST": "0,0,1,1,0,0,0,1,0",
    "UP_WEST": "0,0,-1,-1,0,0,0,1,0",
    "DOWN_NORTH": "1,0,0,0,0,1,0,-1,0",
    "DOWN_SOUTH": "-1,0,0,0,0,-1,0,-1,0",
    "DOWN_EAST": "0,0,-1,1,0,0,0,-1,0",
    "DOWN_WEST": "0,0,1,-1,0,0,0,-1,0",
}


def _round_trip_file(name: str) -> str:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    assert emit(parse(text)) == text
    vehicle = load_xml(text)
    assert to_xml(vehicle) == text
    return text


def test_dom_digit_names_newlines_repeats_quotes_and_entities() -> None:
    text = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<a 00=\"1\" value=\"1\" value=\"2\" "
        "s=\"l1\n\tl2 &amp; &quot;q&quot;\" note='say \"hi\"'>\n"
        "\t<b/>\n"
        "</a>\n"
    )
    document = parse(text)
    assert emit(document) == text
    assert document.root.attr("00") == "1"
    assert document.root.attr("s") == "l1\n\tl2 & \"q\""
    assert [attr.raw for attr in document.root.attrs if attr.name == "value"] == ["1", "2"]
    quote = next(attr.quote for attr in document.root.attrs if attr.name == "note")
    assert quote == "'"
    assert "&#" not in text
    assert "&amp;" in emit(document)


def test_dom_sc_containing_x_and_omitted_defaults() -> None:
    text = _round_trip_file("one_block.xml")
    vehicle = load_xml(text)
    component = vehicle.bodies[0].components[0]
    assert component.definition_id == "01_block"
    assert component.origin == (0, 0, 0)
    assert component.rotation_explicit is False
    assert component.mirror == 0
    assert component.paint.surfaces == (None, None, None, None, None, None)
    assert "d=" not in text.split("<c>")[1].split("</c>")[0]
    assert "r=" not in text


def test_one_block_model() -> None:
    _round_trip_file("one_block.xml")


def test_wedge_all_24_rotations() -> None:
    text = _round_trip_file("wedge_rotations.xml")
    vehicle = load_xml(text)
    components = vehicle.bodies[0].components
    assert len(components) == 24
    seen = [component.rotation for component in components]
    assert seen == list(Orientation)
    for component in components:
        assert component.rotation_explicit is True
        assert isinstance(component.rotation, Orientation)
        assert component.definition_id == "02_wedge"


def test_link_of_each_type() -> None:
    text = _round_trip_file("links.xml")
    vehicle = load_xml(text)
    assert len(vehicle.links) == 9
    assert vehicle.links[0].type is NodeType.BOOL
    assert vehicle.links[0].type_explicit is False
    assert vehicle.links[0].a == (0, 0, 0)
    assert vehicle.links[0].b == (1, 0, 0)
    for index, link in enumerate(vehicle.links):
        assert link.type is NodeType(index)
        if index == 0:
            assert link.type_explicit is False
        else:
            assert link.type_explicit is True


def test_unknown_child_and_chip_stay_raw() -> None:
    text = _round_trip_file("unknown_child.xml")
    vehicle = load_xml(text)
    component = vehicle.bodies[0].components[0]
    assert component.microcontroller is not None
    assert component.microcontroller.tag == "microprocessor_definition"
    names = [prop.name for prop in component.props if prop.element is not None]
    assert names == ["mystery"]
    assert vehicle.extra[0].tag == "workshop_extra"
    assert "microprocessor_definition" in text
    assert "function onTick()" in text


def test_body_transform_digit_attributes() -> None:
    _round_trip_file("body_transform.xml")
    vehicle = load_xml((FIXTURES / "body_transform.xml").read_text(encoding="utf-8"))
    transform = vehicle.bodies[0].transforms[1]
    assert transform.tag == "local_transform"
    assert ("00", "1") in transform.attributes
    assert ("13", "4") in transform.attributes
    assert vehicle.bodies[0].components[0].origin == (0, -2, 0)


def test_quirks_repeated_quotes_entities_newline_and_short_hex() -> None:
    text = _round_trip_file("quirks.xml")
    vehicle = load_xml(text)
    component = vehicle.bodies[0].components[0]
    assert component.c_attrs == [("value", "1"), ("value", "2")]
    assert component.paint.surfaces[0] == "00000C"
    assert component.paint.surfaces[1] is None
    assert component.origin == (0, 1, 0)
    assert component.rotation_explicit is False
    note = next(prop.value for prop in component.props if prop.name == "note")
    assert note == "a&b"
    assert "&amp;" in text


def test_dirty_save_keeps_short_hex_and_raw_quirks() -> None:
    quirks = (FIXTURES / "quirks.xml").read_text(encoding="utf-8")
    vehicle = load_xml(quirks)
    vehicle.mark_dirty()
    saved = to_xml(vehicle)
    assert 'sc="6,C,' in saved
    assert 'value="1"' in saved and 'value="2"' in saved
    assert "line1\n" in saved
    assert 'r="' not in saved
    body = load_xml((FIXTURES / "body_transform.xml").read_text(encoding="utf-8"))
    body.mark_dirty()
    transformed = to_xml(body)
    assert '00="1"' in transformed
    assert '13="4"' in transformed


def test_omitted_r_is_not_rewritten_and_assumed_rotation_is_identity() -> None:
    text = (FIXTURES / "one_block.xml").read_text(encoding="utf-8")
    vehicle = load_xml(text)
    component = vehicle.bodies[0].components[0]
    assert assumed_rotation(component) is Orientation.NORTH_UP
    assert to_xml(vehicle) == text
    assert 'r="' not in to_xml(vehicle)


def test_orientation_table_r_strings_and_determinant() -> None:
    assert len(list(Orientation)) == 24
    for name, expected in _R_STRINGS.items():
        orientation = Orientation[name]
        assert orientation.r_attr() == expected
        assert determinant(orientation) == 1
        assert parse_r(expected) is orientation


def test_facing_defaults() -> None:
    assert resolve_orientation(NORTH) is Orientation.NORTH_UP
    assert resolve_orientation(UP) is Orientation.UP_NORTH
    assert resolve_orientation(DOWN) is Orientation.DOWN_NORTH
    assert resolve_orientation(NORTH, UP) is Orientation.NORTH_UP
    assert resolve_orientation((0, 0, -1), (0, 1, 0)) is Orientation.SOUTH_UP


def test_raw_matrix_round_trip_on_a_new_vehicle() -> None:
    vehicle = new_vehicle("stretch")
    component = Component(
        definition_id="02_wedge",
        origin=(1, 0, 0),
        rotation=RawMatrix((2, 0, 0, 0, 1, 0, 0, 0, 1)),
        rotation_explicit=True,
        paint=Paint(surfaces=("C2C3C7",) * 5),
    )
    vehicle.bodies[0].components.append(component)
    text = to_xml(vehicle)
    assert 'r="2,0,0,0,1,0,0,0,1"' in text
    loaded = load_xml(text)
    again = loaded.bodies[0].components[0]
    assert again.rotation == RawMatrix((2, 0, 0, 0, 1, 0, 0, 0, 1))
    assert to_xml(loaded) == text


def test_created_vehicle_omits_r_when_not_explicit_and_bumps_bodies_id() -> None:
    vehicle = new_vehicle("raft")
    vehicle.bodies[0].unique_id = 4
    vehicle.bodies[0].components.append(
        Component(
            definition_id="01_block",
            origin=(0, 0, 0),
            rotation=Orientation.NORTH_UP,
            rotation_explicit=False,
        )
    )
    text = to_xml(vehicle)
    assert "r=" not in text
    assert "<c>" in text
    assert 'bodies_id="4"' in text
    loaded = load_xml(text)
    assert loaded.bodies[0].components[0].rotation_explicit is False
    assert assumed_rotation(loaded.bodies[0].components[0]) is Orientation.NORTH_UP
    assert to_xml(loaded) == text
    assert emit(to_document(vehicle)) == text


def test_readme_says_fixtures_are_authored() -> None:
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    assert "authored" in readme.lower()
    assert "not copies" in readme.lower()
