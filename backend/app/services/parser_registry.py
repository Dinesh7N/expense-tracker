from app.services.parsers import (
    BaseStatementParser,
    HdfcBankStatementParser,
    HdfcCcStatementParser,
    KotakBankStatementParser,
    SbiBankStatementParser,
)


class ParserRegistry:
    def __init__(self) -> None:
        self._parsers: dict[str, BaseStatementParser] = {}

    def register(self, parser: BaseStatementParser) -> None:
        self._parsers[parser.source_type] = parser

    def get(self, source_type: str) -> BaseStatementParser:
        parser = self._parsers.get(source_type)
        if parser is None:
            raise KeyError(f"Unsupported source type: {source_type}")
        return parser


registry = ParserRegistry()
registry.register(HdfcCcStatementParser())
registry.register(HdfcBankStatementParser())
registry.register(SbiBankStatementParser())
registry.register(KotakBankStatementParser())
