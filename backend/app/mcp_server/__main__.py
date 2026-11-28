"""`python -m app.mcp_server`: serve the matcher's tools over stdio."""

from app.mcp_server.server import mcp

if __name__ == "__main__":
    mcp.run()
