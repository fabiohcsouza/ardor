"""Find: its labels in both languages and the docs of the components that support Ctrl+F."""

from ardor import BlockEditor, Chat, Markdown, label_keys, t
from ardor.l10n import L10n, using

FIND_KEYS = {
    "find.close",
    "find.label",
    "find.next",
    "find.placeholder",
    "find.previous",
    "find.replace",
    "find.replace_all",
    "find.replace_placeholder",
}


def test_find_labels_are_in_the_catalogue_and_translated():
    assert set(label_keys()) >= FIND_KEYS
    with using(L10n.build("en")):
        assert t("find.label") == "Find in document"
        assert t("find.next") == "Next match"
        assert t("find.replace_all") == "Replace all"
    with using(L10n.build("pt")):
        assert t("find.label") == "Buscar no documento"
        assert t("find.next") == "Próxima ocorrência"
        assert t("find.replace_all") == "Substituir tudo"


def test_the_docs_of_the_three_components_tell_about_find():
    for component in (BlockEditor, Markdown, Chat):
        assert "Ctrl+F" in (component.__doc__ or ""), component.__name__
