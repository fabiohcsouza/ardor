"""The generated pages: one for each component, the reference and the copies of the hand-written ones."""

import getpass
import multiprocessing
import re
import textwrap
import tomllib
from pathlib import Path

import pytest
from site_child import build_into

import ardor
from ardor.showcase.components.demo import code_of
from ardor.showcase.registry import DOCS, ordered
from tools.site import build, docs, pages, preview, reference
from tools.site.record import demos_of, showcase

SLUGS = ["switch", "color-picker"]  # a live page and one with pictures


def no_pictures(shown, out: Path) -> None:
    """The browser is slow: the native test takes the pictures."""


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    showcase()
    out = tmp_path_factory.mktemp("site") / "components"
    build.write_components(out, SLUGS, shoot=no_pictures)
    return out


def test_every_component_has_an_entry_in_the_index_and_the_navigation():
    showcase()
    components = [pages.Component(doc, "What it is.", (), {}, ()) for doc in ordered()]
    index, summary = pages.index_md(components), pages.summary_md(components)
    assert len(components) == len(DOCS)
    for doc in DOCS.values():
        assert f"[{doc.name}]({doc.slug}.md)" in index
        assert f"[{doc.name}]({doc.slug}.md)" in summary


def test_a_page_has_the_demos_with_their_own_code(site: Path):
    for slug in SLUGS:
        text = (site / f"{slug}.md").read_text(encoding="utf-8")
        for demo in demos_of(DOCS[slug].view, showcase().state)["demos"]:
            assert f"## {demo.title}\n" in text
            assert textwrap.indent(code_of(demo), "    ") in text
        assert "## Properties" in text


def test_every_address_of_a_preview_is_a_file_beside_the_page(site: Path):
    text = (site / "switch.md").read_text(encoding="utf-8")  # Zensical moves `src` as it moves a Markdown link
    sources = {address.partition("?")[0] for address in re.findall(r'src="([^"]+)"', text)}
    assert sources == {"previews/frame.html", "previews/embed.js"}
    assert all((site / source).is_file() for source in sources)


def test_live_demos_get_a_frame_and_the_rest_a_picture_with_the_command(site: Path):
    live, still = ((site / f"{slug}.md").read_text(encoding="utf-8") for slug in SLUGS)
    assert "frame.html?inputs.switch_basic" in live
    assert live.count("embed.js") == 1
    assert (site / "previews" / "demos" / "inputs.switch_basic.js").is_file()
    assert "pictures/choice.color_basic-light.png#only-light" in still
    assert "pictures/choice.color_basic-dark.png#only-dark" in still
    assert "`uvx --from pyardor demo --page color-picker`" in still


def test_the_frame_has_the_renderer_without_the_server_part(site: Path):
    renderer = (site / "previews" / "renderer.js").read_text(encoding="utf-8")
    assert "UI.receive" in renderer
    assert "/api/event" not in renderer


def test_a_table_escapes_a_pipe_only_outside_code():
    assert pages.cell("a | b,\n`str | None`") == "a \\| b, `str | None`"


def test_every_public_name_is_documented_on_one_page():
    showcase()
    assert {name: found for name in ardor.__all__ if len(found := reference.pages_of(name)) != 1} == {}


def test_the_reference_shows_every_name_of_its_subjects(tmp_path: Path):
    showcase()
    reference.write(tmp_path)
    for key, subject in reference.SUBJECTS.items():
        text = (tmp_path / f"{key}.md").read_text(encoding="utf-8")
        assert all(f"::: {subject.module}.{name}\n" in text for name in subject.names)
    index = (tmp_path / "index.md").read_text(encoding="utf-8")
    assert all(f"[`{name}`]" in index for name in ardor.__all__)


def test_covered_names_show_on_the_page_of_their_owner():
    parts = pages.covered("Card")
    assert parts == ["CardAction", "CardFooter"]


def test_the_navigation_names_only_pages_that_exist():
    named = [page for page in docs.listed(docs.config_nav()) if page.endswith(".md")]
    assert [page for page in named if not (docs.ROOT / "docs" / page).is_file()] == []
    assert {"log.md", "design.md"}.isdisjoint(named)


def test_a_picture_outside_docs_comes_into_the_site():
    pictures: set[str] = set()
    text = docs.page_text("![a](../../assets/images/admin.png) [b](../index.md)", "examples/admin.md", pictures)
    assert text == "![a](../assets/images/admin.png) [b](../index.md)"
    assert pictures == {"assets/images/admin.png"}


def test_a_picture_of_the_home_comes_into_the_site():
    pictures: set[str] = set()
    text = docs.page_text("- { light: ../assets/images/a.png, alt: A }", "index.md", pictures)
    assert (text, pictures) == ("- { light: assets/images/a.png, alt: A }", {"assets/images/a.png"})


def test_the_changelog_links_to_the_page_of_the_site(tmp_path: Path):
    docs.write(tmp_path, ["changelog.md"])
    assert "](docs/" not in (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")


def test_the_diagrams_are_drawn_by_the_mermaid_of_the_package(tmp_path: Path):
    docs.write(tmp_path, [])
    script = tomllib.loads(docs.CONFIG.read_text(encoding="utf-8"))["project"]["extra"]["folio"]["mermaid"]
    assert (tmp_path / "pages" / script).is_file()


def test_popups_get_a_taller_frame():
    demos = demos_of(DOCS["select"].view, showcase().state)["demos"]
    shown = build.read_component(DOCS["select"]).shown[0]
    assert shown.demo == demos[0]
    assert preview.ROOM in preview.embed(shown, first=True)


def test_two_builds_are_equal_and_say_nothing_of_this_computer(tmp_path: Path):
    trees = []
    for name in ("one", "two"):
        slugs = ["switch", "calendar", "relative-time"]
        process = multiprocessing.get_context("spawn").Process(target=build_into, args=(str(tmp_path / name), slugs))
        process.start()
        process.join(timeout=120)
        assert process.exitcode == 0
        files = sorted(p for p in (tmp_path / name).rglob("*") if p.is_file())
        trees.append({p.relative_to(tmp_path / name): p.read_bytes() for p in files})
    assert trees[0] == trees[1]
    assert "`datetime`" in trees[0][Path("relative-time.md")].decode()  # not the name of the class that fixes it
    private = [str(Path.home()).encode(), str(docs.ROOT).encode(), getpass.getuser().encode()]
    assert [path for path, data in trees[0].items() if any(word in data for word in private)] == []
