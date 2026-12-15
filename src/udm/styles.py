from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class TextStyle:
    """Typography signals that matter for structure reconstruction.

    Only properties that help to recognise hierarchy are kept:
    size, weight, slant, font family and colour (headings are often
    coloured). ``None`` means "unknown" for the given engine.
    """

    font_name: str | None = None
    font_size: float | None = None

    bold: bool | None = None
    italic: bool | None = None

    color: str | None = None  # "#rrggbb"


@dataclass(slots=True)
class StyleRegistry:
    text_styles: dict[str, TextStyle] = field(default_factory=dict[str, TextStyle])

    def register(self, style: TextStyle) -> str:
        """Return the id of ``style``, adding it to the registry if needed."""

        for style_id, existing in self.text_styles.items():
            if existing == style:
                return style_id

        style_id = f"text_style_{len(self.text_styles) + 1}"
        self.text_styles[style_id] = style
        return style_id
