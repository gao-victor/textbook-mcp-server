# Textbook MCP Server

An MCP (Model Context Protocol) server that gives AI tutors structured access to educational textbooks. Upload a PDF and the server processes every page — extracting text, rendering page images, and indexing content for semantic search — then exposes everything through a standard MCP interface. Visit the deployed url here: https://textbook-mcp-897418855592.us-central1.run.app/mcp/. Note: access to all endpoints will require a Bearer token.

## Features

- **Semantic search** — uses OpenAI embeddings + Pinecone to find relevant passages by meaning, not just keywords
- **Structured navigation** — browse by chapter/subchapter or fetch any page range directly; retrieve table of contents first
- **Vision-ready** — every page object includes text and an image URL so multimodal models can inspect diagrams
- **Stateless & scalable** — designed for Cloud Run horizontal scaling; no session state

## MCP Tools

| Tool | Description |
|------|-------------|
| `list_textbooks` | List all available textbooks and their metadata |
| `get_table_of_contents(textbook_id)` | Get the full chapter/subchapter structure with page ranges |
| `get_pages_by_subchapter(textbook_id, chapter_number, subchapter_number)` | Fetch all pages for a subchapter |
| `get_pages_directly(textbook_id, page_start, page_end)` | Fetch a specific page range (max 10 pages) |
| `find_content(textbook_id, query, top_k)` | Semantic search for passages matching a question or topic |

## REST API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /api/textbooks` | GET | List all textbooks |
| `GET /mcp` | — | MCP HTTP endpoint |
| `GET /health` | GET | Health check |
| `GET /` | GET | Upload frontend UI |

## Quick Start

### Local (without Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Set required env vars (see .env section below)
cp .env.example .env   # or create .env manually

uvicorn main:app --host 0.0.0.0 --port 8080
```

### Docker Compose

```bash
MCP_API_KEY=your-secret docker compose up --build
```

The server is available at `http://localhost:8080`.

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `MCP_API_KEY` | No | Bearer token for auth. If unset, auth is disabled. |
| `DATABASE_URL` | No | SQLAlchemy async URL. Defaults to `sqlite+aiosqlite:///./textbooks.db` |
| `PINECONE_API_KEY` | Yes | Pinecone API key |
| `PINECONE_INDEX_NAME` | No | Pinecone index name. Defaults to `textbook-storage` |
| `OPENAI_API_KEY` | Yes | OpenAI API key (used for `text-embedding-3-small`) |
| `GCS_BUCKET` | No | Google Cloud Storage bucket name. If unset, images are stored locally under `uploads/` |
| `BASE_URL` | No | Public URL of this server. Defaults to `http://localhost:8080` |
| `CLOUD_RUN_HOST` | No | Cloud Run hostname (enables DNS rebinding protection) |
| `LOCAL_STORAGE_PATH` | No | Local path for uploaded images. Defaults to `./uploads` |

## Uploading a Textbook

Send a multipart POST to `/api/upload` with:
- `pdf_file`: the PDF
- `metadata`: a JSON string with the table of contents

```json
{
  "name": "Calculus: Early Transcendentals",
  "author": "James Stewart",
  "description": "Standard undergraduate calculus textbook.",
  "pageCount": 500,
  "pdfStartPage": 1,
  "chapters": [
    {
      "chapterNumber": 1,
      "name": "Limits and Derivatives",
      "subChapters": [
        {
          "subchapterNumber": 1,
          "name": "The Tangent and Velocity Problems",
          "pageStartNumber": 1,
          "pageEndNumber": 8
        }
      ]
    }
  ]
}
```

## Connecting an MCP Client

Point your MCP client at `http://localhost:8080/mcp`. If `MCP_API_KEY` is set, pass it as a Bearer token.

Example Claude Desktop config (`~/.claude/claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "textbooks": {
      "type": "http",
      "url": "http://localhost:8080/mcp",
      "headers": {
        "Authorization": "Bearer your-secret"
      }
    }
  }
}
```

## Architecture

```
FastAPI app (main.py)
├── POST /api/upload     → pdf_processor.py  → SQLite + Pinecone
├── GET  /mcp            → mcp_server.py      → SQLite + Pinecone
└── GET  /uploads/*      → local filesystem (dev) or GCS (prod)

Storage
├── SQLite (via SQLAlchemy async) — textbook metadata, chapters, pages
└── Pinecone — 1024-dim embeddings per text chunk, namespaced by textbook_id
```

## Deployment (Cloud Run)

```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/textbook-mcp
gcloud run deploy textbook-mcp \
  --image gcr.io/PROJECT_ID/textbook-mcp \
  --set-env-vars "MCP_API_KEY=...,PINECONE_API_KEY=...,OPENAI_API_KEY=...,GCS_BUCKET=...,CLOUD_RUN_HOST=..." \
  --allow-unauthenticated \
  --port 8080
```
