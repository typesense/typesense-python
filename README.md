# Typesense Python Client

Python client for the Typesense API: https://github.com/typesense/typesense

[Typesense](https://typesense.org) is an open source search engine for developers and AI agents. It combines typo-tolerant keyword search with vector, semantic, hybrid, and geo search through one REST API. The quickest way to get a server is [Typesense Cloud](https://cloud.typesense.org), which runs it as a managed cluster. The server is open source, so you can also self-host it.

## Documentation

- [Typesense API reference](https://typesense.org/docs/latest/api/): every endpoint, with Python examples.
- [Build a search application](https://typesense.org/docs/guide/building-a-search-application.html): a walk-through from creating a collection to the first search.
- [llms.txt](https://typesense.org/docs/llms.txt): an index of the documentation for LLMs and coding agents. [llms-full.txt](https://typesense.org/docs/llms-full.txt) has the whole documentation in one file.
- Markdown with only Python samples: on docs pages that have code samples, replace `.html` with `.python.md`, for example [search.python.md](https://typesense.org/docs/latest/api/search.python.md).

## Installation

```
$ pip install typesense
```

You can also add `typesense` to your project's `requirements.txt`.

## Get a Typesense server

To use this client you need a Typesense host and an API key.

- **Typesense Cloud:** a managed cluster, with no servers to run or upgrade. [Create a cluster](https://cloud.typesense.org), then generate API keys from the cluster's page. Your nodes look like `xxx.a1.typesense.net`, on port `443` over `https`. A new account can start with a free-tier cluster.
- **Self-hosted:** run the open source server on your own infrastructure. With Docker:

  ```shell
  docker run -p 127.0.0.1:8108:8108 -v "$(pwd)/typesense-data:/data" typesense/typesense:30.2 \
    --data-dir /data --api-key=xyz --enable-cors
  ```

  Your node is then `localhost`, on port `8108` over `http`. See the [installation guide](https://typesense.org/docs/guide/install-typesense.html) for packages and binaries.

Both run the same server and API, so this client works the same with either. Keep the admin API key on your server. If you hand a key to a browser or a mobile app, make it a search-only key.

## Usage

You can find some examples [here](https://github.com/typesense/typesense-python/blob/master/examples/collection_operations.py).

## Async usage

Use `AsyncClient` when working in an async runtime:

```python
import asyncio
import typesense


async def main() -> None:
    async with typesense.AsyncClient({
        "api_key": "YOUR_API_KEY",
        # For a local server: "host": "localhost", "port": "8108", "protocol": "http"
        "nodes": [{"host": "xxx.a1.typesense.net", "port": "443", "protocol": "https"}],
        "connection_timeout_seconds": 2,
    }) as client:
        print(await client.collections.retrieve())


if __name__ == "__main__":
    asyncio.run(main())
```

See `examples/async_collection_operations.py` for a fuller async walkthrough. Note that if you pass a caller-supplied `http_client`, `AsyncClient` (and `Client`) leaves it open when exiting the context manager or calling `aclose()`/`close()`, so you are responsible for closing it.

## Streaming document exports

`documents.export()` loads the whole export into memory. `documents.export_stream()` reads it as it arrives:

```python
with client.collections["books"].documents.export_stream({"batch_size": 500}) as stream:
    for line in stream:  # str, without the line feed
        document = json.loads(line)

with client.collections["books"].documents.export_stream() as stream, open("books.jsonl", "wb") as file:
    for chunk in stream.iter_bytes():  # decoded bytes
        file.write(chunk)
```

With `AsyncClient`, await the call and use `async with` and `async for`, with `stream.aiter_bytes()` for the bytes:

```python
async with await client.collections["books"].documents.export_stream() as stream:
    async for line in stream:
        document = json.loads(line)
```

A stream can be read once, either as lines or as bytes. Keep these in mind:

- **Always close the stream**, ideally with a context manager. With `max_concurrent_requests` set, a stream that is abandoned before its end permanently uses up one of the open export places below. With the sync client, closing a stream from another thread does not interrupt a read in progress there: that read raises once `stream_read_timeout_seconds` runs out.
- **A failed export has to be restarted.** Nodes are only retried until the response headers arrive. After that, errors such as `httpx.RemoteProtocolError` or `httpx.ReadTimeout` are raised as they are, and exports cannot resume from where they stopped.
- **Keep reading.** If your code stops reading for about 60 seconds, the server drops the connection. `stream_read_timeout_seconds` (default 60) separately limits how long the client waits for the server's next chunk.
- **Lines are raw.** They are not parsed, and the server could write an error message into the body after a successful status, so a line is not guaranteed to be a document.
- **Exports are uncompressed by default.** The server compresses on the thread that handles all other requests, which delays them, especially with a large `batch_size`. Pass `compress=True` if bandwidth matters more. An `Accept-Encoding` in `additional_headers` is always respected.

With `max_concurrent_requests`, an export only takes a slot while it opens, so requests made while reading an export do not wait for it. To keep connections free for those requests, at most `max_connections - max_concurrent_requests` exports can be open at once. Further exports wait for one to close, with no timeout, so an export opened inside another needs a second free place or it waits forever. If `max_concurrent_requests` is not below `max_connections`, no connection can be kept free, so exports are not limited. The limit does not apply to an `http_client` you pass in, because its pool size is unknown.

If your application cancels many requests, prefer [httpx2](#using-httpx2), which fixes a connection pool leak that cancellation can trigger in httpx.

## Using httpx2

The client sends requests with [httpx](https://www.python-httpx.org/) by default. You can pass an [httpx2](https://github.com/pydantic/httpx2) client instead. httpx2 is Pydantic's maintained continuation of httpx, and it fixes a connection pool leak in httpcore ([encode/httpcore#1093](https://github.com/encode/httpcore/issues/1093)) that can leave an `AsyncClient` failing every request with `PoolTimeout` under load.

```
$ pip install "typesense[httpx2]"
```

```python
import httpx2
import typesense

http_client = httpx2.AsyncClient(
    timeout=httpx2.Timeout(2.0),
    limits=httpx2.Limits(max_connections=100, max_keepalive_connections=20),
)
client = typesense.AsyncClient(
    {
        "api_key": "YOUR_API_KEY",
        "nodes": [{"host": "localhost", "port": "8108", "protocol": "http"}],
    },
    http_client=http_client,
)
```

`typesense.Client` takes an `httpx2.Client` the same way. The connection pool settings in the config (`pool_timeout_seconds`, `max_connections`, `max_keepalive_connections`) only apply to the default client, so set them on your own client instead. The Typesense client does not close a client you pass in.

## Compatibility

| Typesense Server | typesense-python |
|------------------|------------------|
| \>= v30.0        | \>= v2.0.0       |
| \>= v28.0        | \>= v1.0.0       |
| \>= v26.0        | \>= v0.20.0      |
| \>= v0.25.0      | \>= v0.16.0      |
| \>= v0.23.0      | \>= v0.14.0      |
| \>= v0.21.0      | \>= v0.13.0      |
| \>= v0.20.0      | \>= v0.11.0      |
| \>= v0.19.0      | \>= v0.10.0      |
| \>= v0.17.0      | \>= v0.9.0       |
| \>= v0.16.0      | \>= v0.8.0       |
| \>= v0.15.0      | \>= v0.7.0       |

## Using Typesense with AI coding agents

Coding agents write better Typesense code when they read the current docs instead of relying on training data.

- Add this to your project's `AGENTS.md` (or `CLAUDE.md`, `.cursor/rules`, or your agent's equivalent):

  ```markdown
  This project uses Typesense through the typesense Python client (https://github.com/typesense/typesense-python).
  - Docs index for agents: https://typesense.org/docs/llms.txt
  - Python examples: on Typesense docs pages that have code samples, replace .html with .python.md, e.g. https://typesense.org/docs/latest/api/search.python.md
  - Use a search-only API key in any client-side code; keep the admin key on the server.
  ```

- If you use Typesense Cloud, connect your agent to the [Typesense Cloud MCP server](https://typesense.org/docs/guide/typesense-cloud/mcp-server.html) so it can create clusters and collections, import and search data, and manage API keys, within the permissions you grant when you connect it. In Claude Code, add the server:

  ```shell
  claude mcp add --transport http typesense-cloud https://cloud.typesense.org/mcp/v1
  ```

  Then open a new Claude Code session, run `/mcp`, select `typesense-cloud`, and choose Authenticate. The guide covers Codex, Cursor, VS Code, ChatGPT, and other MCP clients.

## Contributing

> [!NOTE]
> Development happens in async-only code; sync code is generated automatically via `utils/run-unasync.py`.

Bug reports and pull requests are welcome on GitHub at [https://github.com/typesense/typesense-python](https://github.com/typesense/typesense-python).
If you change any part of the client's source code, run `uv run utils/run-unasync.py` before opening a PR to keep the generated sync files in sync.

## License

`typesense-python` is distributed under the Apache 2 license.
