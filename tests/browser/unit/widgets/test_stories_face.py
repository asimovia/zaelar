"""Mount the Stories face through the shells' reporter in Chromium."""
from tests.browser.unit.widgets.state_card import card_page, mount, posts, push  # noqa: F401
from widgets.stories import writing


def _view(book=None, chapter=None):
    return dict(books=[book] if book else [], book=book or {}, profiles=writing.PROFILES,
                progress=writing.progress(book) if book else {}, chapter_id=chapter,
                options=dict(voices=[], effects=["rain"], music=[]), job={}, track={},
                playing=False, seq=0, _rev=dict(epoch="test", rev=1))


def _capture(page):
    page.evaluate("""() => {
        window.calls = [];
        window.__ctx.action = async (op,args) => { calls.push([op,args]);
            return {ok:true, book_id: args.book_id || "b-new", chapter_id: args.chapter_id || "c-new"}; };
    }""")


def test_selecting_a_template_supplies_a_duration_but_respects_the_override(card_page):
    page = card_page
    mount(page, "stories", _view(), "desktop:stories")
    _capture(page)
    form = page.locator("aside form").first
    form.locator("input").first.fill("Crossing")
    form.locator("select").select_option("memoir")
    duration = form.locator("input[type=number]")
    assert duration.input_value() == str(writing.PROFILES["memoir"]["minutes"])
    duration.fill("120")
    form.locator("textarea").fill("Moving abroad")
    form.locator("button[type=submit]").click()
    assert page.evaluate("calls") == [["create", dict(title="Crossing", profile="memoir", lang="es",
                                                     minutes=120, brief="Moving abroad")],
                                      ["open_book", dict(book_id="b-new", chapter_id="c-new")]]   # saving never opens: his hand does


def test_chapter_identity_text_and_hand_edit_survive_the_small_screen(card_page):
    page = card_page
    book = writing.create("Crossing", "memoir", outline=["Home", "Away"])
    chapter = writing.update(book, chapter=2, notes="Private note", question="Who was there?",
                             lines=[dict(text="The train <left>.", speaker="Guest", effect="rain")])
    view = _view(book, chapter["id"])
    mount(page, "stories", view, "mobile:stories")
    _capture(page)
    page.locator("#w").evaluate("el => el.style.width = '320px'")
    article = page.locator("article")
    assert article.locator("h3").inner_text() == "Away"
    assert "Who was there?" in article.inner_text() and "The train <left>." in article.inner_text()
    assert "Private note" not in article.inner_text()
    assert page.locator("#w").evaluate("el => el.scrollWidth <= el.clientWidth")
    report = posts(page)[0]
    assert report["patch"] == dict(book_id=book["id"], chapter_id=chapter["id"], playing=False)
    assert report["full"] and report["ack"] == view["_rev"]
    editor = page.locator("aside details").nth(1)
    editor.locator("summary").click()
    editor.locator("textarea").last.fill("Left at dawn.")
    push(page, dict(view, _rev=dict(epoch="test", rev=2)))
    editor.locator("button[type=submit]").click()
    assert page.evaluate("calls") == [["write_chapter", dict(book_id=book["id"], chapter_id=chapter["id"],
        title="Away", replace=True, lines=[dict(text="Left at dawn.", speaker="Guest", effect="rain")])],
        ["open_book", dict(book_id=book["id"], chapter_id=chapter["id"])]]
    push(page, dict(view, chapter_id=book["chapters"][0]["id"], _rev=dict(epoch="test", rev=3)))
    assert article.locator("h3").inner_text() == "Home"
    assert posts(page)[-1]["patch"]["chapter_id"] == book["chapters"][0]["id"]


def test_an_unplayable_file_never_claims_to_be_sounding(card_page):
    page = card_page
    book = writing.create("Echo")
    chapter = writing.update(book, title="Cave", lines=[{"text": "Listen."}])
    view = _view(book, chapter["id"])
    view.update(track={"src": "data:audio/wav;base64,AAAA"}, playing=True)
    mount(page, "stories", view, "desktop:stories")
    page.locator("[role=alert] button").wait_for(timeout=3000)
    assert page.locator("a[download]").get_attribute("href") == view["track"]["src"]
    assert posts(page)[0]["patch"]["playing"] is False
    push(page, dict(view, playing=False, _rev=dict(epoch="test", rev=2)))
    assert not page.locator("[role=alert] button").count()
