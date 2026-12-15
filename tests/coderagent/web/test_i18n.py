"""The language of the pages: the region of the visitor and the choice of the visitor."""

import re

import pytest

pytest.importorskip("fastapi")

from coderagent.config.schema import PURPOSES  # noqa: E402
from coderagent.web.app import TEMPLATES, available_languages  # noqa: E402
from coderagent.web.i18n import COOKIE, STRINGS  # noqa: E402


def test_a_chinese_region_gets_the_chinese_pages(make_client):
    client = make_client()

    answer = client.get("/", headers={"CF-IPCountry": "CN"})

    assert 'lang="zh"' in answer.text
    assert "新会话" in answer.text


def test_a_region_that_is_not_chinese_gets_the_english_pages(make_client):
    client = make_client()

    answer = client.get("/", headers={"CF-IPCountry": "DE"})

    assert 'lang="en"' in answer.text
    assert "New session" in answer.text


def test_the_regions_of_the_chinese_language(make_client):
    client = make_client()

    for country in ("CN", "HK", "MO", "TW"):
        assert 'lang="zh"' in client.get("/", headers={"CF-IPCountry": country}).text


def test_the_visitor_can_ask_for_a_language(make_client):
    client = make_client()

    answer = client.get("/?lang=zh", headers={"CF-IPCountry": "DE"})

    assert 'lang="zh"' in answer.text


def test_the_choice_of_the_visitor_is_remembered(make_client):
    client = make_client()

    answer = client.get("/lang/zh?next=/settings", follow_redirects=False)

    assert answer.status_code == 303
    assert answer.headers["location"] == "/settings"
    assert COOKIE in answer.cookies
    assert 'lang="zh"' in client.get("/settings").text


def test_the_choice_of_the_visitor_wins_over_the_region(make_client):
    client = make_client()

    client.get("/lang/en")
    answer = client.get("/", headers={"CF-IPCountry": "CN"})

    assert 'lang="en"' in answer.text


def test_the_language_on_the_address_wins_over_the_region(make_client):
    client = make_client()

    answer = client.get("/?lang=en", headers={"CF-IPCountry": "CN"})

    assert 'lang="en"' in answer.text


def test_the_language_of_the_browser_is_the_last_thing(make_client):
    client = make_client()

    answer = client.get("/", headers={"accept-language": "zh-CN,zh;q=0.9,en;q=0.8"})

    assert 'lang="zh"' in answer.text


def test_a_browser_that_asks_for_english_gets_english(make_client):
    client = make_client()

    answer = client.get("/", headers={"accept-language": "en-US,en;q=0.9"})

    assert 'lang="en"' in answer.text


def test_a_proxy_that_does_not_know_the_country_says_nothing(make_client):
    client = make_client()

    answer = client.get("/", headers={"CF-IPCountry": "XX", "accept-language": "zh"})

    assert 'lang="zh"' in answer.text


def test_every_language_that_can_be_served_is_in_the_switcher(make_client):
    client = make_client()

    answer = client.get("/")

    for language in available_languages():
        assert f'value="{language.code}"' in answer.text
        assert language.name in answer.text


def test_the_language_of_the_visitor_is_the_one_that_is_marked(make_client):
    client = make_client()

    answer = client.get("/?lang=zh")

    assert '<option value="zh" selected>' in answer.text
    assert '<option value="en">' in answer.text


def test_a_language_that_is_not_offered_is_not_in_the_switcher(make_client):
    client = make_client()

    answer = client.get("/")

    assert 'value="ja"' not in answer.text


def test_a_language_that_is_not_offered_is_ignored(make_client):
    client = make_client()

    answer = client.get("/lang/ja", follow_redirects=False)

    assert answer.status_code == 303
    assert answer.cookies[COOKIE] == "en"


def test_the_browser_asks_for_a_language_that_is_not_offered(make_client):
    client = make_client()

    answer = client.get("/", headers={"accept-language": "fr-FR,fr;q=0.9"})

    assert 'lang="en"' in answer.text


def test_a_language_that_is_offered_has_its_strings():
    for language in available_languages():
        assert language.code in STRINGS


def test_the_pages_are_written_once_for_every_language():
    """The words of a language come from its strings: the pages themselves are not copied."""
    assert not (TEMPLATES / "en").exists()
    assert not (TEMPLATES / "zh").exists()


def test_every_word_of_a_page_is_in_the_strings_of_every_language():
    used = set()
    for template in TEMPLATES.glob("*.html"):
        used.update(re.findall(r"strings\.(\w+)", template.read_text(encoding="utf-8")))

    for language, strings in STRINGS.items():
        assert not used - strings.keys(), f"the {language} pages are missing {sorted(used - strings.keys())}"


def test_every_purpose_says_what_it_is_for():
    """The name of a purpose says nothing: the page tells what the job is."""
    for language, strings in STRINGS.items():
        for purpose in PURPOSES:
            assert f"purpose_{purpose}" in strings, f"the {language} pages do not say what {purpose} is for"


def test_every_language_says_what_the_model_in_effect_is():
    """The main model of the routing is the model in effect: the page says so."""
    for language, strings in STRINGS.items():
        assert "routing_main_note" in strings, f"the {language} pages do not say what the main model is"
        assert "routing_main_ignored" in strings, f"the {language} pages do not say what an old main is"


def test_every_language_says_why_a_mode_did_not_go_through():
    """The visitor has to know why the mode did not change."""
    for language, strings in STRINGS.items():
        assert "write_denied" in strings, f"the {language} pages do not say that the page may not write"
        assert "mode_failed" in strings, f"the {language} pages do not say that the mode did not change"


def test_the_strings_of_a_language_are_handed_to_the_browser(make_client):
    client = make_client()

    answer = client.get("/api/i18n/zh")

    assert answer.json() == {"language": "zh", "strings": STRINGS["zh"]}


def test_a_language_that_is_not_offered_has_no_strings(make_client):
    client = make_client()

    assert client.get("/api/i18n/ja").status_code == 404


def test_the_page_switches_the_language_without_leaving_it(make_client):
    client = make_client()

    answer = client.get("/")

    assert "chooseLanguage(this.value)" in answer.text
    assert "location.href='/lang/'" not in answer.text
