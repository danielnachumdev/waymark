"""Console entry: ``waymark-mcp`` (stdio)."""

from waymark_mcp.config import Settings
from waymark_mcp.server import WaymarkMcpServer


def main() -> None:
    WaymarkMcpServer(Settings.from_env()).run()


if __name__ == "__main__":
    main()
