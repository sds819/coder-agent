"""The look of the pages: the visitor picks one of the three and it is kept."""

THEMES = ("glass", "light", "dark")


def test_the_pages_come_in_the_glass_look(make_client):
    client = make_client()

    assert 'data-theme="glass"' in client.get("/").text


def test_the_look_the_visitor_asked_for_is_the_one_that_comes(make_client):
    client = make_client()

    client.cookies.set("coder_theme", "dark")

    assert 'data-theme="dark"' in client.get("/").text
    assert 'data-theme="dark"' in client.get("/settings").text


def test_a_look_that_does_not_exist_falls_back_to_the_glass(make_client):
    client = make_client()

    client.cookies.set("coder_theme", "neon")

    assert 'data-theme="glass"' in client.get("/").text


def test_the_box_offers_the_three_looks(make_client):
    client = make_client()

    page = client.get("/").text

    assert all(f'value="{theme}"' in page for theme in THEMES)
    assert "chooseTheme" in page


def test_the_look_that_is_asked_for_is_the_one_that_is_marked(make_client):
    client = make_client()

    client.cookies.set("coder_theme", "light")

    assert '<option value="light" selected>Day</option>' in client.get("/").text
    assert '<option value="glass" selected>Glass</option>' in make_client().get("/").text
