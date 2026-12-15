import json

import pytest

from src.udm import (
    UnifiedDocument,
    ReconstructionScope,
    PageRegion,
    to_dict,
    to_json,
)

from src.udm.geometry import (
    BoundingBox,
    PageGeometry,
    Point,
    CharacterGeometry,
    GlyphGeometry,
)

from src.udm.styles import (
    Color,
    TextStyle,
    TableStyle,
    CellStyle,
)

from src.udm.physical import (
    PhysicalPage,
    TextFragment,
    TextGeometryDetails,
)

from src.udm.logical import (
    Paragraph,
    Table,
    TableRow,
    TableColumn,
    TableCell,
    Section,
)

from src.udm.metadata import PropertyMetadata


class TestUDM:

    @pytest.fixture
    def document(self) -> UnifiedDocument:
        """Create an independent synthetic test document."""

        document = UnifiedDocument()

        document.physical.styles.text_styles["style_1"] = TextStyle(
            font_name="Arial",
            font_size=12.0,
            bold=True,
        )

        fragment = TextFragment(
            id="physical.page_1.fragment_1",
            text="Document reconstruction",
            bbox=BoundingBox(50.0, 50.0, 250.0, 65.0),
            style_id="style_1",
        )

        page = PhysicalPage(
            id="physical.page_1",
            page_number=1,
            geometry=PageGeometry(595.0, 842.0, 0),
            text_fragments=[fragment],
        )

        document.physical.pages.append(page)

        paragraph = Paragraph(
            id="logical.paragraph_1",
            kind="heading",
            heading_level=1,
            source_references=[fragment.id],
        )

        document.logical.elements[paragraph.id] = paragraph
        document.logical.content_ids.append(paragraph.id)

        document.metadata.properties[paragraph.id] = {
            "kind": PropertyMetadata(
                status="known",
                source="deterministic",
            )
        }

        return document

    # ========================================================
    # GEOMETRY
    # ========================================================

    def test_bounding_box(self) -> None:

        bbox = BoundingBox(50.0, 50.0, 250.0, 65.0)

        assert bbox.width == 200.0
        assert bbox.height == 15.0

    def test_page_geometry(self) -> None:

        geometry = PageGeometry(842.0, 595.0, 90)

        assert geometry.width == 842.0
        assert geometry.height == 595.0
        assert geometry.rotation == 90

    # ========================================================
    # STYLES
    # ========================================================

    def test_color(self) -> None:

        color = Color(1.0, 0.0, 0.0)

        assert color.red == 1.0
        assert color.green == 0.0
        assert color.blue == 0.0
        assert color.opacity == 1.0

    def test_unknown_style_properties(self) -> None:

        style = TextStyle()

        assert style.font_name is None
        assert style.bold is None
        assert style.italic is None

    def test_style_reference(
        self,
        document: UnifiedDocument,
    ) -> None:

        fragment = document.physical.pages[0].text_fragments[0]

        assert fragment.style_id is not None

        style = document.physical.styles.text_styles[fragment.style_id]

        assert style.font_name == "Arial"
        assert style.font_size == 12.0
        assert style.bold is True

    def test_table_style(
        self,
        document: UnifiedDocument,
    ) -> None:

        document.logical.styles.cell_styles["cell_style_1"] = CellStyle(
            vertical_alignment="center"
        )

        document.logical.styles.table_styles["table_style_1"] = TableStyle(
            width=400.0,
            default_cell_style_id="cell_style_1",
        )

        style = document.logical.styles.table_styles["table_style_1"]

        assert style.width == 400.0
        assert style.default_cell_style_id == "cell_style_1"

    # ========================================================
    # PHYSICAL AND LOGICAL LAYERS
    # ========================================================

    def test_physical_layer(
        self,
        document: UnifiedDocument,
    ) -> None:

        assert len(document.physical.pages) == 1

        page = document.physical.pages[0]

        assert page.page_number == 1
        assert len(page.text_fragments) == 1
        assert page.text_fragments[0].text == "Document reconstruction"

    def test_logical_layer(
        self,
        document: UnifiedDocument,
    ) -> None:

        paragraph = document.logical.elements["logical.paragraph_1"]

        assert isinstance(paragraph, Paragraph)
        assert paragraph.kind == "heading"
        assert paragraph.heading_level == 1

        fragment = document.physical.pages[0].text_fragments[0]

        assert paragraph.source_references == [fragment.id]

    def test_section_hierarchy(
        self,
        document: UnifiedDocument,
    ) -> None:

        section = Section(
            id="logical.section_1",
            content_ids=["logical.paragraph_1"],
        )

        document.logical.elements[section.id] = section
        document.logical.content_ids = [section.id]

        assert document.logical.content_ids == [section.id]

        assert section.content_ids[0] in document.logical.elements

    # ========================================================
    # TABLES
    # ========================================================

    def test_table_dimensions(self) -> None:

        table = Table(
            id="logical.table_1",
            rows=[
                TableRow(id="row_0", index=0),
                TableRow(id="row_1", index=1),
            ],
            columns=[
                TableColumn(id="column_0", index=0),
                TableColumn(id="column_1", index=1),
            ],
        )

        assert table.row_count == 2
        assert table.column_count == 2

        table.rows.append(TableRow(id="row_2", index=2))

        assert table.row_count == 3

    def test_merged_cell(self) -> None:

        cell = TableCell(
            id="logical.table_1.cell_1",
            row_index=0,
            column_index=0,
            column_span=2,
        )

        assert cell.row_span == 1
        assert cell.column_span == 2

    def test_cell_content(self) -> None:

        cell = TableCell(
            id="logical.table_1.cell_1",
            row_index=0,
            column_index=0,
            content_ids=[
                "logical.paragraph_1",
                "logical.paragraph_2",
            ],
        )

        assert len(cell.content_ids) == 2

    # ========================================================
    # RECONSTRUCTION METADATA
    # ========================================================

    def test_metadata(
        self,
        document: UnifiedDocument,
    ) -> None:

        metadata = document.metadata.properties["logical.paragraph_1"]["kind"]

        assert metadata.status == "known"
        assert metadata.source == "deterministic"
        assert metadata.confidence is None
        assert metadata.verification_status == "not_verified"

    @pytest.mark.parametrize(
        "status",
        ["known", "unknown", "not_applicable"],
    )
    def test_metadata_status(self, status) -> None:

        metadata = PropertyMetadata(status=status)

        assert metadata.status == status

    # ========================================================
    # RECONSTRUCTION SCOPE
    # ========================================================

    def test_default_scope(self) -> None:

        assert UnifiedDocument().scope.kind == "document"

    def test_page_scope(self) -> None:

        scope = ReconstructionScope(
            kind="pages",
            page_numbers=(1, 3, 5),
        )

        assert scope.page_numbers == (1, 3, 5)

    def test_region_scope(self) -> None:

        region = PageRegion(
            page_number=2,
            bbox=BoundingBox(10.0, 20.0, 100.0, 200.0),
        )

        scope = ReconstructionScope(
            kind="regions",
            regions=(region,),
        )

        assert scope.regions[0].page_number == 2
        assert scope.regions[0].bbox.width == 90.0

    def test_element_scope(self) -> None:

        scope = ReconstructionScope(
            kind="elements",
            element_ids=("logical.table_1",),
        )

        assert scope.element_ids == ("logical.table_1",)

    # ========================================================
    # DEEP RECONSTRUCTION
    # ========================================================

    def test_deep_reconstruction(
        self,
        document: UnifiedDocument,
    ) -> None:

        page = document.physical.pages[0]
        fragment = page.text_fragments[0]

        assert page.text_geometry_details is None

        details = TextGeometryDetails(
            fragment_id=fragment.id,
            characters=(
                CharacterGeometry(
                    text_offset=0,
                    bbox=BoundingBox(50.0, 50.0, 58.0, 65.0),
                    origin=Point(50.0, 62.0),
                ),
            ),
            glyphs=(
                GlyphGeometry(
                    bbox=BoundingBox(50.0, 50.0, 58.0, 65.0),
                    text_start=0,
                    text_end=1,
                ),
            ),
        )

        page.text_geometry_details = {fragment.id: details}

        assert page.text_geometry_details[fragment.id] == details
        assert page.text_fragments[0] is fragment

    # ========================================================
    # SERIALIZATION
    # ========================================================

    def test_dictionary_serialization(
        self,
        document: UnifiedDocument,
    ) -> None:

        result = to_dict(document)

        assert result["__type__"] == "UnifiedDocument"
        assert result["schema_version"] == "1.1"

    def test_json_serialization(
        self,
        document: UnifiedDocument,
    ) -> None:

        result = json.loads(to_json(document))

        assert result["schema_version"] == "1.1"

        paragraph = result["logical"]["elements"]["logical.paragraph_1"]

        assert paragraph["__type__"] == "Paragraph"

        assert paragraph["source_references"] == ["physical.page_1.fragment_1"]

        fragment = result["physical"]["pages"][0]["text_fragments"][0]

        assert fragment["text"] == "Document reconstruction"

    def test_unicode_serialization(
        self,
        document: UnifiedDocument,
    ) -> None:

        fragment = TextFragment(
            id="physical.page_1.fragment_2",
            text="Zażółć gęślą jaźń",
            bbox=BoundingBox(0.0, 0.0, 100.0, 20.0),
        )

        document.physical.pages[0].text_fragments.append(fragment)

        assert fragment.text in to_json(document)

    def test_non_finite_json_values(
        self,
        document: UnifiedDocument,
    ) -> None:

        document.physical.styles.text_styles["invalid"] = TextStyle(
            font_size=float("nan")
        )

        with pytest.raises(ValueError):
            to_json(document)

    # ========================================================
    # COLLECTION INDEPENDENCE
    # ========================================================

    def test_collection_independence(
        self,
        document: UnifiedDocument,
    ) -> None:

        other = UnifiedDocument()

        assert document.physical.pages
        assert document.logical.elements
        assert document.metadata.properties

        assert not other.physical.pages
        assert not other.logical.elements
        assert not other.metadata.properties
        assert not other.physical.styles.text_styles
