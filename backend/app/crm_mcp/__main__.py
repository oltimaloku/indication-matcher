"""`python -m app.crm_mcp`: serve the mock CRM's tools over stdio."""

from app.crm_mcp.server import mcp

if __name__ == "__main__":
    mcp.run()
