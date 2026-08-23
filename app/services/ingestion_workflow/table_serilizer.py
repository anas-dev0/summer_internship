from docling_core.transforms.chunker.hierarchical_chunker import ChunkingSerializerProvider, ChunkingDocSerializer
from docling_core.transforms.serializer.base import BaseTableSerializer, SerializationResult
from docling_core.transforms.serializer.common import create_ser_result
from docling_core.types.doc.document import TableItem


class DedupedTableSerializer(BaseTableSerializer):
    """Render each logical table cell once, ignoring colspan/rowspan repeats."""

    def serialize(self, *, item: TableItem, doc, **kwargs) -> SerializationResult:
        rows = {}
        for cell in item.data.table_cells:
            rows.setdefault(cell.start_row_offset_idx, {})[cell.start_col_offset_idx] = cell.text

        lines = []
        for row_idx in sorted(rows):
            row_cells = [v for _, v in sorted(rows[row_idx].items())]
            if len(row_cells) <= 2:
                lines.append(": ".join(row_cells))
            else:
                lines.append(" | ".join(row_cells))

        text = "\n".join(lines)
        return create_ser_result(text=text, span_source=item)


class DedupedTableSerializerProvider(ChunkingSerializerProvider):
    def get_serializer(self, doc):
        return ChunkingDocSerializer(doc=doc, table_serializer=DedupedTableSerializer())