def test_sample_family_has_a_nut_allergy(families):
    family = families["south_veg_nut_allergy"]
    assert len(family["members"]) == 4
    assert any("nuts" in m["allergies"] for m in family["members"])
    assert family["diet"] == "vegetarian"
    assert family["region"] == "south_indian"
